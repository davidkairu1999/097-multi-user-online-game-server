# Verification

Complete the [installation](../README.md) on Python 3.12. Use the same terminal in the checkout root.

~~~sh
.venv/bin/ruff check gridmatch tests scripts
.venv/bin/ruff format --check gridmatch tests scripts
.venv/bin/pytest --cov=gridmatch --cov-branch --cov-report=term-missing --cov-report=json:evidence/coverage.json --junitxml=evidence/tests.xml
.venv/bin/python -m pip check
.venv/bin/python -m pip_audit -r requirements-dev.txt --require-hashes --disable-pip --format json --output evidence/tooling-audit.json
.venv/bin/python -I scripts/demo.py
.venv/bin/python -m build --no-isolation
.venv/bin/python scripts/verify_wheel.py
~~~

Use a clean build output directory. The verifier expects exactly one source archive and wheel. It installs the wheel and hash-locked runtime requirements into a temporary environment and executes the real demonstration outside the repository. Dependency installation and advisory lookup require network access. All game traffic stays on loopback.

## Test scope

- State tests exercise every winning location, row boundaries, both winners, limits, inactive states, expiry, unauthorized requests and action replay.
- Network tests use live WebSockets, conflicting simultaneous commands, separate rooms, duplicate JSON keys, invalid origins, oversized input, admission limits, stale credentials, simultaneous resume attempts and teardown.
- A performance smoke test plays four concurrent 16-move draws through eight sockets and checks both clients after each move. Its ten-second guard detects hangs on a tiny synthetic workload. It is not a throughput guarantee.
- A CLI test supplies scripted keyboard values to the shared-terminal loop. A separate POSIX pseudo-terminal exercises the interactive prompt and quit command. A stalled output fixture tests queue overflow independently of the real WebSocket tests.

## Reading the receipt

The demo checks two distinct connections, one accepted opening move, five rejected command types, pause and recovery, a win, rejection after the win and explicit leave. The exact race error can vary with packet arrival. The final board and revision cannot. Per-turn elapsed times include both clients receiving the broadcast.

Compare the saved JSON with the installed run. Timings and process IDs can vary. Check that the listener stopped, no handlers or rooms remain and both clients discarded their sessions. No raw admission messages are recorded. Preserve these files before optional cleanup.

## Recorded authoring verification — 2026-12-28 (America/New_York)

The full quality runner passed Ruff lint and format, pytest, dependency consistency, hash-locked dependency audit, source/wheel builds, and a clean installed-wheel real runtime demonstration.

- Tests: 33 collected, 0 failures, 0 errors, 0 skipped.
- Statements: 479/508 (94.29%).
- Branches: 138/154 (89.61%).
- Combined coverage: 93.20%.
- Dependency audit: 44 distributions, 0 known findings at audit time.
- Direct actual runtime: PASS; 8 named scenario checks, reported separately from pytest cases.
- Clean installed wheel: real network/process demonstration passed from outside the source tree; temporary environment removed.
- Scoped cleanup: every recorded direct and installed-runtime cleanup condition passed.

Measurements: [quality.json](quality.json), [direct runtime](runtime.json), [installed runtime](installed-runtime.json), and [captured demonstration](demo.txt). The two runtime executions are repeated verification, not distinct feature or test-case counts. Their timings are measurements of a tiny synthetic demonstration, not throughput or scalability benchmarks.

This authoring evidence is distinct from Linux GitHub Actions. The batch release checkpoint records the matching published SHA and successful CI run. Source fingerprints cover program, tests, runtime scripts and dependency/CI configuration; report sealing happens afterward. The authoring archive hash describes the archive built during that gate, before these measured reports were sealed. CI builds the published documentation too. Dependency audit coverage does not constitute a complete native-library or infrastructure security assessment. Personal documentation review, code walkthrough and independent practice remain pending.
