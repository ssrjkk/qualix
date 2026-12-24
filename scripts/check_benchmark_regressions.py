"""Report pytest-benchmark slowdowns without requesting GitHub write permissions.

The pinned benchmark action's summary shows all ratios, but its alert check is
skipped when both comment-on-alert and fail-on-alert are disabled. Compare the
restored history before the action appends/truncates it, using its same latest
*distinct commit* baseline and pytest OPS metric (higher is better).
"""

import argparse
import json
import math
import os
import sys
from dataclasses import dataclass
from html import escape
from pathlib import Path
from typing import Any

SUITE = "qualix Benchmarks"
THRESHOLD = 1.5


@dataclass(frozen=True)
class Comparison:
    baseline: str | None
    compared: int
    regressions: list[tuple[str, float]]
    skipped: list[str]


def _object(value: Any, description: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{description} must be a JSON object")
    return value


def _rows(value: Any, description: str) -> list[Any]:
    if not isinstance(value, list):
        raise ValueError(f"{description} must be a JSON array")
    return value


def _name(value: Any, description: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{description} must be a nonempty string")
    return value


def _ops(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if math.isfinite(number) and number > 0 else None


def compare(current: Any, history: Any | None, commit: str) -> Comparison:
    """Compare matching valid throughput values; ignore new benchmark names."""
    raw = _rows(_object(current, "benchmark output").get("benchmarks"), "benchmarks")
    if not raw:
        raise ValueError("benchmark output contains no tests")
    latest: dict[str, Any] = {}
    for item in raw:
        row = _object(item, "current benchmark")
        name = _name(row.get("fullname"), "benchmark fullname")
        if name in latest:
            raise ValueError(f"duplicate current benchmark: {name!r}")
        latest[name] = _object(row.get("stats"), f"stats for {name!r}").get("ops")

    if history is None:
        return Comparison(None, 0, [], [])
    entries = _object(_object(history, "benchmark history").get("entries"), "history entries")
    suites = _rows(entries.get(SUITE, []), "benchmark suites")
    for item in reversed(suites):
        previous = _object(item, "previous suite")
        baseline = _name(_object(previous.get("commit"), "suite commit").get("id"), "commit id")
        if baseline != commit:
            break
    else:
        return Comparison(None, 0, [], [])

    if previous.get("tool") != "pytest":
        raise ValueError("cached reference does not describe a pytest benchmark suite")
    old: dict[str, dict[str, Any]] = {}
    for item in _rows(previous.get("benches"), "previous suite benchmarks"):
        row = _object(item, "previous benchmark")
        name = _name(row.get("name"), "cached benchmark name")
        if name in old:
            raise ValueError(f"duplicate cached benchmark: {name!r}")
        old[name] = row

    compared = 0
    regressions = []
    skipped = []
    for name, raw_ops in latest.items():
        if name not in old:
            continue
        before, after = _ops(old[name].get("value")), _ops(raw_ops)
        if old[name].get("unit") != "iter/sec" or before is None or after is None:
            skipped.append(name)
            continue
        ratio = before / after
        if not math.isfinite(ratio):
            skipped.append(name)
            continue
        compared += 1
        if ratio > THRESHOLD:
            regressions.append((name, ratio))
    return Comparison(baseline, compared, regressions, skipped)


def _warning(message: str) -> None:
    # Escape workflow-command metacharacters in test names.
    command = message.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    print(f"::warning::{command}")


def _label(name: str) -> str:
    return f"<code>{escape(' '.join(name.split()))}</code>"


def report(result: Comparison) -> str:
    lines = ["## Benchmark timing alerts (report-only, >150%)"]
    if result.baseline is None:
        lines.append("No previous benchmark history for a different commit; no comparison.")
    else:
        lines.append(
            f"Baseline {_label(result.baseline)}: {result.compared} comparable results; "
            f"{len(result.regressions)} slowdowns exceeding 150%."
        )
        for name, ratio in result.regressions:
            _warning(f"Benchmark regression: {name} is {ratio:.2f}x slower than the baseline.")
            lines.append(f"- ⚠️ {_label(name)}: {ratio:.2f}x slower")
        if result.skipped:
            _warning(f"Skipped {len(result.skipped)} invalid benchmark throughput comparison(s).")
            lines.append(f"- Skipped invalid throughput comparison(s): {len(result.skipped)}.")
    return "\n".join(lines) + "\n\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--current", type=Path, required=True)
    parser.add_argument("--history", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    args = parser.parse_args()
    try:
        current = json.loads(args.current.read_text(encoding="utf-8"))
        try:
            history = json.loads(args.history.read_text(encoding="utf-8"))
        except FileNotFoundError:
            history = None
        else:
            _object(history, "benchmark history")
        summary = report(compare(current, history, _name(args.commit, "current commit")))
        summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
        if summary_path:
            with Path(summary_path).open("a", encoding="utf-8") as output:
                output.write(summary)
        else:
            print(summary, end="")
    except (OSError, ValueError, UnicodeError) as exc:
        print(f"Invalid benchmark comparison input: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
