# SPDX-License-Identifier: AGPL-3.0-only
"""What the saved samples add up to, worked out in a process of its own:

    python -m mirrordash_core.features.measure.report <file> [<the version before's file>]

prints one JSON object. Python keeps part of the memory a big read took, more the bigger the file: read inside
the core once an hour, the growing file made the core itself grow 4 MB a day (Pi 3, 2027-01-02, MEASUREMENTS.md).
A process that ends gives it all back.

Stdlib and analysis.py only, so that it starts fast."""

import json
import sys
from pathlib import Path

from mirrordash_core.features.measure import analysis


def read(path: Path) -> list[dict]:
    """The file's lines; one that doesn't read (a power cut) is skipped. No file: nothing yet."""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return []
    lines = []
    for line in text.splitlines():
        try:
            value = json.loads(line)
        except ValueError:
            continue
        if isinstance(value, dict) and ("told" in value or ("t" in value and "units" in value)):
            lines.append(value)
    return lines


def report(path: Path, before: Path | None) -> dict:
    """"now" is the newest sample's figures, "before" the medians of the version before's, "told" the keys of the
    findings the bell has had."""
    lines = read(path)
    samples = [value for value in lines if "told" not in value]
    baseline = [value for value in read(before) if "told" not in value] if before else None
    return {"since": samples[0]["t"] if samples else None,
            "samples": len(samples),
            "latest": samples[-1] if samples else None,
            "now": analysis.figures(samples[-1]) if samples else {},
            "before": analysis.medians(baseline or []),
            "findings": analysis.findings(samples, baseline),
            "ready": analysis.ready(samples),
            "told": [value["told"] for value in lines if "told" in value]}


if __name__ == "__main__":
    print(json.dumps(report(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) > 2 else None)))
