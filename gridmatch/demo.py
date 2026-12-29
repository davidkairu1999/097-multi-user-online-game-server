"""Measured real WebSocket match. Only explicitly public fields enter evidence."""

import asyncio
import os
import platform
import time

from .client import Match
from .server import Lobby, host


async def scenario(match, report):
    checks = report["checks"]
    a, b = match.clients
    initial = match.shared()
    report["joined"] = initial
    checks["independent_connections"] = (
        a.socket.local_address != b.socket.local_address
        and initial["online"] == ["Amber", "Jade"]
        and a.ticket != b.ticket
    )
    # Both clients submit against the same snapshot, independent of packet order.
    await asyncio.gather(a.move(0, action=1), b.move(3, action=1))
    await a.receive("state")
    events = [await b.receive(), await b.receive()]
    loser = [e["code"] for e in events if e["event"] == "error"]
    current = match.shared()
    report["race"] = {"accepted": current, "rejected": loser}
    checks["serialized_race"] = (
        current["board"] == "A" + "." * 15
        and current["revision"] == initial["revision"] + 1
        and loser in (["turn"], ["stale"])
    )

    errors = []
    for change in (
        {"cell": 0, "revision": 2, "action": 1},
        {"cell": 2, "revision": 2, "action": 1},
        {"cell": 3, "revision": 2},
        {"cell": 1, "room": "orchard"},
        {"cell": 16},
    ):
        await a.move(**change)
        errors.append((await a.receive("error"))["code"])
    report["rejections"] = errors
    checks["rejected_without_mutation"] = errors == [
        "duplicate",
        "conflict",
        "stale",
        "cross_room",
        "invalid",
    ]
    previous = b.ticket
    await b.close()
    paused = report["paused"] = await a.receive("state")
    await a.move(5)
    denied = await a.receive("error")
    checks["disconnect_pauses"] = (
        paused["revision"] == current["revision"] + 1
        and paused["board"] == current["board"]
        and paused["status"] == "paused"
        and denied["code"] == "inactive"
    )
    await b.open()
    await a.receive("state")
    resumed = report["resumed"] = match.shared()
    checks["reconnect_snapshot"] = (
        previous != b.ticket
        and resumed["revision"] == paused["revision"] + 1
        and resumed["board"] == current["board"]
        and resumed["turn"] == "Jade"
    )
    timeline = report["turns"] = []
    for place in (3, 1, 6, 4, 9, 5):
        start = time.monotonic()
        state = await match.play(place)
        timeline.append(
            {
                "cell": place,
                "revision": state["revision"],
                "board": state["board"],
                "observed_ms": round((time.monotonic() - start) * 1000, 3),
            }
        )
    final = report["final"] = match.shared()
    checks["both_observed_win"] = (
        final["winner"] == "Amber"
        and final["status"] == "won"
        and final["turn"] is None
        and final["board"] == "AA.JAAJ..J......"
        and [r["revision"] for r in timeline] == list(range(6, 12))
    )
    await b.move(2)
    checks["no_post_game_moves"] = (await b.receive("error"))["code"] == "inactive"
    ended = report["ended"] = await match.leave()
    checks["both_observed_leave"] = ended["reason"] == "leave" and ended["revision"] == 12


async def demonstrate():
    began = time.monotonic()
    lobby = Lobby()
    report = {
        "status": "FAIL",
        "python": platform.python_version(),
        "platform": platform.platform(),
        "runtime_kind": "asyncio loopback WebSocket server and two distinct WebSocket clients",
        "process_id": os.getpid(),
        "checks": {},
    }
    match = server = None
    try:
        async with asyncio.timeout(25), host(lobby) as (port, server), Match(port) as match:
            await scenario(match, report)
    except Exception as exc:
        report["error_type"] = type(exc).__name__
    report["connections"] = {"accepted": lobby.accepted, "peak": lobby.high_water}
    report["cleanup"] = {
        "listener_stopped": server is not None and not server.is_serving(),
        "no_active_handlers": lobby.active == 0,
        "all_rooms_removed": not lobby.rooms,
        "clients_closed_and_discarded": match is not None
        and all(c.socket is None and c.ticket is None for c in match.clients),
    }
    report["observed_seconds"] = round(time.monotonic() - began, 4)
    if (
        "error_type" not in report
        and report["checks"]
        and all(report["checks"].values())
        and all(report["cleanup"].values())
    ):
        report["status"] = "PASS"
    return report
