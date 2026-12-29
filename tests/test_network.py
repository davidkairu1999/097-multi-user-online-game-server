"""Real loopback sockets. Private admission data never appears in test output."""

import asyncio
import json
import sys
import time

import pytest
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed, InvalidStatus

from gridmatch.__main__ import main
from gridmatch.client import Client, Match
from gridmatch.server import QUIET, Lobby, host


def test_demo_racing_moves_reconnect_and_win(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["gridmatch", "demo"])
    status = main()
    out = capsys.readouterr()
    assert "ticket" not in out.out and not out.err
    proof = json.loads(out.out)
    assert status == 0, proof
    assert len(proof["checks"]) == 8 and all(proof["checks"].values())
    assert proof["connections"]["accepted"] == 3
    assert proof["final"]["winner"] == "Amber"
    assert proof["ended"]["revision"] == 12
    assert all(proof["cleanup"].values())


def test_full_board_draw_and_equal_state_after_each_broadcast():
    async def scenario():
        lobby = Lobby()
        async with host(lobby) as (port, server), Match(port) as game:
            for cell in range(16):
                state = await game.play(cell)
                assert state["revision"] == cell + 3
                assert state["board"].count(".") == 15 - cell
                assert "ticket" not in state
            assert state["status"] == "draw" and state["winner"] is None
            with pytest.raises(ValueError, match="over"):
                await game.play(2)
            await game.leave()
            assert not lobby.rooms
        assert not server.is_serving() and lobby.active == 0

    asyncio.run(scenario())


async def refuse(client, ticket, player="Amber"):
    client.ticket = ticket
    client.player = player
    try:
        with pytest.raises(ValueError, match="refused"):
            await client.open()
    finally:
        await client.close()


def test_channel_binding_token_rotation_and_explicit_room_teardown():
    async def scenario():
        lobby = Lobby()
        async with host(lobby) as (port, _), Match(port) as game, Match(port, "bay") as second:
            p, q = game.clients
            old = p.ticket
            assert old != q.ticket and old != second.amber.ticket
            await refuse(Client(port, "garden"), old)
            await refuse(Client(port, "unknown"), old)
            with pytest.raises(ValueError, match="refused"):
                await Client(port, "garden").open()
            await p.close()
            await q.receive("state")
            await refuse(Client(port, "garden"), second.amber.ticket)
            await p.open()
            await q.receive("state")
            assert old != p.ticket
            await p.close()
            await q.receive("state")
            await refuse(Client(port, "garden"), old)
            await p.open()
            await q.receive("state")
            await game.play(5)
            await p.move(3, room="bay")
            assert (await p.receive("error"))["code"] == "cross_room"
            assert second.shared()["board"] == "." * 16
            await second.play(12)
            current = p.ticket
            await game.leave()
            await refuse(Client(port, "garden"), current)
            assert list(lobby.rooms) == ["bay"]
            await second.leave()

    asyncio.run(scenario())


def test_invalid_frames_unknown_fields_and_oversized_payload():
    async def scenario():
        async with host(Lobby()) as (port, _), Match(port) as match:
            a, b = match.clients
            for raw in [
                b"binary",
                "not-json",
                '{"room":"garden","op":"leave","op":"join"}',
                '{"room":"garden","op":"move","cell":1,"player":"Jade"}',
            ]:
                await a.socket.send(raw)
                assert await a.receive() == {"event": "error", "code": "invalid"}
            await a.send(op="join")
            assert (await a.receive())["code"] == "already_joined"
            await a.send(op="leave", room="other")
            assert (await a.receive())["code"] == "cross_room"
            await b.move(0)
            assert (await b.receive())["code"] == "turn"
            await match.play(0)
            await b.move(0)
            assert (await b.receive())["code"] == "occupied"
            await b.socket.send("x" * 1025)
            with pytest.raises(ConnectionClosed):
                await b.receive()
            assert (await a.receive("state"))["status"] == "paused"

    asyncio.run(scenario())


def test_reject_browser_origins_wrong_path_and_unauthenticated_moves():
    async def scenario():
        async with host(Lobby()) as (port, _):
            prefix = f"ws://127.0.0.1:{port}"
            with pytest.raises(InvalidStatus):
                async with connect(
                    prefix + "/game", origin="http://127.0.0.1", proxy=None, logger=QUIET
                ):
                    pytest.fail("browser Origin rejected")
            async with connect(prefix + "/other", proxy=None, logger=QUIET) as ws:
                with pytest.raises(ConnectionClosed):
                    await ws.recv()
            async with connect(prefix + "/game", proxy=None, logger=QUIET) as ws:
                await ws.send(json.dumps({"op": "leave", "room": "garden"}))
                assert json.loads(await ws.recv())["code"] == "join_first"

    asyncio.run(scenario())


def test_room_expiry_emits_bounded_end_and_invalidates_session():
    async def scenario():
        lobby = Lobby(room_seconds=0.4)
        async with host(lobby) as (port, _):
            client = Client(port, "garden")
            try:
                await client.open()
                old = client.ticket
                assert (await client.receive("ended"))["reason"] == "expired"
                assert not lobby.rooms
                await refuse(Client(port, "garden"), old)
            finally:
                await client.close()

    asyncio.run(scenario())


def test_connection_deadline_bounds_idle_client():
    async def scenario():
        lobby = Lobby(connection_seconds=0.25)
        async with host(lobby) as (port, _):
            async with connect(f"ws://127.0.0.1:{port}/game", proxy=None, logger=QUIET) as ws:
                async with asyncio.timeout(3):
                    with pytest.raises(ConnectionClosed):
                        await ws.recv()
        assert not lobby.rooms and lobby.active == 0

    asyncio.run(scenario())


def test_parallel_independent_rooms_bounded_roundtrip_smoke():
    async def scenario():
        lobby = Lobby()
        async with host(lobby) as (port, _):

            async def play_draw(name):
                async with Match(port, name) as game:
                    for i in range(16):
                        state = await game.play(i)
                    assert state["status"] == "draw" and state["revision"] == 18
                    await game.leave()

            started = time.monotonic()
            async with asyncio.timeout(10):
                await asyncio.gather(
                    *(play_draw(name) for name in ("east", "west", "north", "south"))
                )
            assert 0 < time.monotonic() - started < 10
            assert not lobby.rooms
        assert lobby.accepted == 8 and lobby.active == 0

    asyncio.run(scenario())


def test_connection_ceiling_and_message_budget():
    async def scenario():
        from contextlib import AsyncExitStack

        lobby = Lobby()
        async with host(lobby) as (port, _), AsyncExitStack() as stack:
            path = f"ws://127.0.0.1:{port}/game"
            # Authenticate one socket, then hold the remaining admission slots.
            a = Client(port, "garden")
            await a.open()
            stack.push_async_callback(a.close)
            for _ in range(23):
                await stack.enter_async_context(connect(path, proxy=None, logger=QUIET))
            async with connect(path, proxy=None, logger=QUIET) as extra:
                with pytest.raises(ConnectionClosed):
                    await extra.recv()
            assert lobby.high_water == 24
            for _ in range(63):
                await a.send(op="join")
                assert (await a.receive("error"))["code"] == "already_joined"
            with pytest.raises(ConnectionClosed):
                await a.receive()
        assert lobby.active == 0 and not lobby.rooms

    asyncio.run(scenario())


def test_both_eligible_reconnect_attempts_cannot_claim_one_seat():
    async def scenario():
        async with host(Lobby()) as (port, _), Match(port) as match:
            seat = match.jade
            await seat.close()
            await match.amber.receive("state")
            other = Client(port, "garden")
            other.ticket, other.player = seat.ticket, seat.player
            try:
                results = await asyncio.gather(seat.open(), other.open(), return_exceptions=True)
                assert sum(isinstance(item, ValueError) for item in results) == 1
                authoritative = await match.amber.receive("state")
                assert authoritative["revision"] == 4 and authoritative["status"] == "active"
                assert sum(item == authoritative for item in results) == 1
            finally:
                await other.close()

    asyncio.run(scenario())


def test_bounded_sender_disconnects_a_stalled_sink():
    """Only this backpressure fixture simulates a socket whose send never completes."""
    from gridmatch.server import Peer

    class Blocked:
        def __init__(self):
            self.started = asyncio.Event()
            self.closed = False

        async def send(self, _):
            self.started.set()
            await asyncio.Event().wait()

        async def close(self):
            self.closed = True

    async def scenario():
        blocked = Blocked()
        peer = Peer(blocked)
        peer.emit({"event": "state"})
        await asyncio.wait_for(blocked.started.wait(), 1)
        for n in range(17):
            peer.emit({"revision": n})
        await asyncio.gather(peer.writer, return_exceptions=True)
        assert peer.closing and peer.events.qsize() == 16 and blocked.closed

    asyncio.run(scenario())
