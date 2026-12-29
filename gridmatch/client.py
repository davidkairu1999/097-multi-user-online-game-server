"""Two independent clients can share a terminal while using distinct real connections."""

import asyncio
import json

from pydantic import SecretStr
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed

from .server import QUIET


class Client:
    def __init__(self, port, room):
        self.port = port
        self.room = room
        self.socket = None
        self.player = None
        self.ticket = None
        self.state = None

    async def open(self):
        if type(self.port) is not int or not 0 < self.port <= 65535 or self.socket is not None:
            raise ValueError("invalid connection")
        self.socket = await connect(
            f"ws://127.0.0.1:{self.port}/game",
            proxy=None,
            compression=None,
            logger=QUIET,
            max_size=1024,
            max_queue=8,
            open_timeout=2,
            close_timeout=1,
        )
        try:
            if self.ticket is None:
                await self.send(op="join")
            else:
                await self.send(
                    op="resume", player=self.player, ticket=self.ticket.get_secret_value()
                )
            hello = await self._read()
            if hello.get("event") != "welcome":
                raise ValueError("admission refused")
            self.player = hello["player"]
            self.ticket = SecretStr(hello["ticket"])
            return await self.receive("state")
        except BaseException:
            await self.close()
            raise

    async def send(self, **fields):
        async with asyncio.timeout(2):
            await self.socket.send(json.dumps({"room": self.room, **fields}))

    async def move(self, cell, **changes):
        move = {
            "op": "move",
            "revision": self.state["revision"],
            "action": self.state["revision"],
            "cell": cell,
        }
        await self.send(**(move | changes))

    async def _read(self):
        async with asyncio.timeout(3):
            return json.loads(await self.socket.recv())

    async def receive(self, expected=None):
        event = await self._read()
        kind = event.get("event")
        if kind not in {"state", "error", "ended"} or (expected is not None and kind != expected):
            raise RuntimeError("unexpected public event")
        if kind == "state":
            if event["room"] != self.room or (
                self.state is not None and event["revision"] <= self.state["revision"]
            ):
                raise RuntimeError("invalid snapshot order")
            self.state = event
        if kind == "ended":
            self.ticket = None
        return event

    async def close(self):
        if self.socket is not None:
            try:
                await self.socket.close()
            except ConnectionClosed:
                pass
            self.socket = None


class Match:
    def __init__(self, port, room="garden"):
        self.amber = Client(port, room)
        self.jade = Client(port, room)
        self.clients = (self.amber, self.jade)

    async def __aenter__(self):
        try:
            await self.amber.open()
            await self.jade.open()
            await self.amber.receive("state")
            self.shared()
            return self
        except BaseException:
            await self.close()
            raise

    async def __aexit__(self, *_):
        await self.close()

    async def close(self):
        await asyncio.gather(*(p.close() for p in self.clients))
        for player in self.clients:
            player.ticket = None

    def shared(self):
        if self.amber.state != self.jade.state:
            raise RuntimeError("clients disagree")
        return self.amber.state

    async def play(self, cell):
        state = self.shared()
        if state["status"] != "active":
            raise ValueError("game is over")
        player, other = self.clients if state["turn"] == "Amber" else self.clients[::-1]
        await player.move(cell)
        result = await player.receive()
        if result["event"] != "state":
            raise ValueError("illegal cell")
        await other.receive("state")
        return self.shared()

    async def leave(self):
        await self.amber.send(op="leave")
        first, second = await asyncio.gather(*(p.receive("ended") for p in self.clients))
        if first != second:
            raise RuntimeError("end mismatch")
        return first
