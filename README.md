# Pocket Gardens · Project 097

Amber and Jade take turns claiming empty plots on a 4×4 board. The first player to own all four plots of any contiguous 2×2 square wins. A full board without a winner is a draw.

The game runs locally. Each player has an independent WebSocket connection to an authoritative server on an ephemeral IPv4 loopback port. Both players can use one keyboard. All accounts and game data are synthetic and temporary.

## Install

Use Python 3.12 on macOS or Linux. Terminal play needs an interactive POSIX terminal.

~~~sh
git clone https://github.com/davidkairu1999/097-multi-user-online-game-server.git
cd 097-multi-user-online-game-server
python3.12 -m venv .venv
mkdir -p .scratch/build-temp .cache/pip evidence
export TMPDIR="$PWD/.scratch/build-temp"
export PIP_CACHE_DIR="$PWD/.cache/pip"
.venv/bin/python -m pip install --require-hashes -r requirements-dev.txt
.venv/bin/python -m pip install --no-build-isolation --no-deps -e .
.venv/bin/python -m pip check
~~~

## Play a match

~~~sh
.venv/bin/gridmatch play
~~~

Pass the keyboard each turn. Amber goes first. Enter an empty cell number and press Return. Claimed plots display A or J.

~~~text
 0  1  2  3
 4  5  6  7
 8  9 10 11
12 13 14 15
~~~

For a reproducible Amber win, a draw and the disconnect/recovery demonstration, run the following commands.

~~~sh
.venv/bin/gridmatch match 0 3 1 6 4 9 5
.venv/bin/gridmatch match 0 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15
.venv/bin/gridmatch demo
.venv/bin/python -I scripts/demo.py
~~~

The scripted match also alternates two real clients. It prints the last board snapshot before leaving. The demo races two moves against one revision, rejects malformed or conflicting commands, disconnects and reconnects Jade, and finishes the match. The script saves a public receipt in `evidence/runtime.json`. No account, external gaming service or persistent session is required.

## Shutdown and cleanup

Enter `q` at a turn prompt to leave. The shared terminal session is limited to 80 seconds or 48 prompts. Each command automatically closes the clients, retires the room and closes the owned listener. Ctrl-C cancels the command. No background service needs a separate stop command.

To remove generated files after preserving any receipts you want, run this only from the checkout root.

~~~sh
rm -rf -- .venv .scratch .cache/pip .coverage .pytest_cache .ruff_cache build dist evidence
~~~

## Read further

- [Architecture and protocol](docs/architecture.md)
- [Verification and packaging](docs/verification.md)
- [Captured demonstration](docs/demo.txt)
- [Learning guide](docs/learning-guide.md)
- [Project report](docs/project-report.md)

AI-assisted implementation. Personal study, walkthrough and independent practice remain pending.
