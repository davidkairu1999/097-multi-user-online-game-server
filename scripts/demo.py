"""Publish only the demonstration's public receipt, never raw network frames."""

import asyncio
import json
import os
import tempfile
from pathlib import Path

from gridmatch.demo import demonstrate


def main():
    root = Path(__file__).resolve().parents[1]
    output = Path(os.environ.get("PROJECT100_EVIDENCE_DIR", root / "evidence")).absolute()
    if output.resolve() != output:
        raise ValueError("redirected evidence directory")
    output.mkdir(exist_ok=True)
    report = asyncio.run(demonstrate())
    body = json.dumps(report, indent=2)
    with tempfile.NamedTemporaryFile(mode="w", dir=output, delete=False) as stream:
        stream.write(body + "\n")
    Path(stream.name).replace(output / "runtime.json")
    print(body)
    return int(report["status"] != "PASS")


if __name__ == "__main__":
    raise SystemExit(main())
