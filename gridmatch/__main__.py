"""Run a two-player terminal match, scripted play or the measured demonstration."""

import argparse
import asyncio
import json
import sys

from .client import Match
from .demo import demonstrate
from .server import Lobby, host


def board(cells):
    shown = [f"{i:2}" if mark == "." else f" {mark}" for i, mark in enumerate(cells)]
    return "\n".join(" ".join(shown[n : n + 4]) for n in range(0, 16, 4))


async def read_cell():
    loop = asyncio.get_running_loop()
    result = loop.create_future()

    def ready():
        loop.remove_reader(0)
        if not result.done():
            result.set_result(sys.stdin.readline(32).strip())

    loop.add_reader(0, ready)
    try:
        return await result
    finally:
        loop.remove_reader(0)


async def local(script):
    async with asyncio.timeout(80), host(Lobby()) as (port, _), Match(port) as game:
        state = game.shared()
        if script is not None:
            for cell in script:
                state = await game.play(cell)
        else:
            for _ in range(48):
                print(board(state["board"]))
                if state["status"] != "active":
                    break
                print(f"{state['turn']} choose an empty cell (0-15), q to quit", flush=True)
                value = await read_cell()
                if value in ("q", ""):
                    break
                if value not in {str(i) for i in range(16)} or state["board"][int(value)] != ".":
                    print("Choose an empty numbered cell.")
                    continue
                state = await game.play(int(value))
        await game.leave()
        return state


def main():
    parser = argparse.ArgumentParser(description="Pocket Gardens | first 2×2 square wins")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("demo", help="race, reconnect and complete a real match")
    commands.add_parser("play", help="two players share one terminal for up to 80 seconds")
    moves = commands.add_parser("match", help="script alternating cells through two live clients")
    moves.add_argument("cells", type=int, nargs="+")
    args = parser.parse_args()
    try:
        if args.command == "demo":
            result = asyncio.run(demonstrate())
        elif args.command == "play":
            if not sys.stdin.isatty():
                parser.error("play requires an interactive terminal")
            result = asyncio.run(local(None))
        else:
            if len(args.cells) > 16:
                parser.error("maximum 16 moves")
            result = asyncio.run(local(args.cells))
    except (TimeoutError, ValueError):
        parser.error("invalid move or match time expired")
    print(json.dumps(result, indent=2))
    return int(result["status"] == "FAIL")


if __name__ == "__main__":
    raise SystemExit(main())
