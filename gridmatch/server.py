"""Loopback-only server. Each room serializes transitions and ordered event enqueue."""

import asyncio
import contextlib
import json
import logging
from dataclasses import dataclass, field

from websockets.asyncio.server import serve
from websockets.exceptions import ConnectionClosed

from .game import Denied, Game, Join, Leave, Move, Resume, parse

# Suppress wire logging even if the embedding process enables root debug logging.
QUIET = logging.Logger("gridmatch.transport", level=logging.CRITICAL)
QUIET.addHandler(logging.NullHandler())


class Peer:
    def __init__(self, socket):
        self.socket = socket
        self.events = asyncio.Queue(maxsize=16)
        self.closing = False
        self.writer = asyncio.create_task(self.send_loop())

    def emit(self, event):
        if self.closing:
            return
        try:
            self.events.put_nowait(event)
        except asyncio.QueueFull:
            self.writer.cancel()
            self.closing = True
        if event is None:
            self.closing = True

    async def send_loop(self):
        try:
            while (item := await self.events.get()) is not None:
                async with asyncio.timeout(1):
                    await self.socket.send(json.dumps(item))
        except (ConnectionClosed, TimeoutError):
            pass
        finally:
            await self.socket.close()


@dataclass
class Table:
    game: Game
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    def broadcast(self):
        state = self.game.snapshot()
        for seat in self.game.seats.values():
            if seat.peer is not None:
                seat.peer.emit(state)


class Lobby:
    def __init__(self, *, room_seconds=120, connection_seconds=90):
        if not (0 < room_seconds <= 120 and 0 < connection_seconds <= 90):
            raise ValueError("invalid lifetime")
        self.room_seconds = room_seconds
        self.connection_seconds = connection_seconds
        self.rooms: dict[str, Table] = {}
        self.active = 0
        self.accepted = 0
        self.high_water = 0

    def select(self, cmd, now):
        if not isinstance(cmd, (Join, Resume)):
            raise Denied("join_first")
        if cmd.room not in self.rooms:
            if isinstance(cmd, Resume):
                raise Denied("unauthorized")
            if len(self.rooms) >= 8:
                raise Denied("room_capacity")
            self.rooms[cmd.room] = Table(Game(cmd.room, now + self.room_seconds))
        return self.rooms[cmd.room]

    def end(self, table, reason):
        game = table.game
        if game.closed:
            return
        peers = [s.peer for s in game.seats.values() if s.peer is not None]
        game.retire()
        del self.rooms[game.name]
        for peer in peers:
            peer.emit(
                {"event": "ended", "reason": reason, "revision": game.revision, "room": game.name}
            )
            peer.emit(None)

    async def dispatch(self, peer, table, cmd):
        loop = asyncio.get_running_loop()
        if table is None:
            table = self.select(cmd, loop.time())
            async with table.lock:
                player, secret = table.game.attach(cmd, peer, loop.time())
                peer.emit({"event": "welcome", "player": player, "ticket": secret})
                table.broadcast()
                return table
        async with table.lock:
            game = table.game
            game.verify_room(cmd, loop.time())
            if isinstance(cmd, Move):
                game.move(cmd, peer, loop.time())
                table.broadcast()
            elif isinstance(cmd, Leave):
                self.end(table, "leave")
            else:
                raise Denied("already_joined")
            return table

    async def handle(self, socket):
        if self.active >= 24 or socket.request.path != "/game":
            await socket.close(code=1008)
            return
        self.active += 1
        self.accepted += 1
        self.high_water = max(self.high_water, self.active)
        table = None
        peer = Peer(socket)
        try:
            async with asyncio.timeout(self.connection_seconds):
                for _ in range(64):
                    if peer.closing:
                        break
                    raw = await asyncio.wait_for(socket.recv(), 5 if table is None else None)
                    try:
                        table = await self.dispatch(peer, table, parse(raw))
                    except Denied as exc:
                        peer.emit({"event": "error", "code": str(exc)})
                        if table is None:
                            break
        except (ConnectionClosed, TimeoutError):
            pass
        finally:
            try:
                if table is not None:
                    async with table.lock:
                        if table.game.disconnect(peer):
                            table.broadcast()
                peer.emit(None)
                await asyncio.gather(peer.writer, return_exceptions=True)
            finally:
                self.active -= 1

    async def expire(self):
        while True:
            await asyncio.sleep(0.05)
            for table in list(self.rooms.values()):
                async with table.lock:
                    if asyncio.get_running_loop().time() >= table.game.deadline:
                        self.end(table, "expired")


@contextlib.asynccontextmanager
async def host(lobby):
    async with serve(
        lobby.handle,
        "127.0.0.1",
        0,
        origins=[None],
        compression=None,
        open_timeout=2,
        close_timeout=1,
        max_size=1024,
        max_queue=8,
        write_limit=4096,
        ping_interval=10,
        ping_timeout=5,
        backlog=24,
        logger=QUIET,
    ) as server:
        port = server.sockets[0].getsockname()[1]
        reaper = asyncio.create_task(lobby.expire())
        try:
            yield port, server
        finally:
            reaper.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await reaper
            for table in list(lobby.rooms.values()):
                async with table.lock:
                    lobby.end(table, "shutdown")
