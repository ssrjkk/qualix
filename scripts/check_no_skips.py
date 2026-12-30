"""Гейт: зелёный прогон не имеет права прятать пропущенные тесты.

skip — это не «тест прошёл», а «зависимости, ради которой тест написан, не было».
Так integration-слой годами показывал success с `test_real_kafka_produce_consume`
в пропусках: брокера в job не было, skipif молча срабатывал, junit — зелёный.

CI вызывает скрипт сразу после pytest того же слоя, на только что записанном
junit-файле, поэтому проверка смотрит ровно на тот артефакт, по которому слой
считается успешным.
"""

from __future__ import annotations

import sys
import xml.etree.ElementTree as ET
from pathlib import Path


def skipped_cases(path: Path) -> list[tuple[str, str]]:
    """Пары (имя теста, первая строка причины) для каждого <skipped> в отчёте."""
    root = ET.parse(path).getroot()
    if root.tag not in {"testsuite", "testsuites"}:
        raise ValueError("not a JUnit report")
    cases = list(root.iter("testcase"))
    if not cases:
        raise ValueError("JUnit report contains no test cases")
    for group in root.iter():
        if group.tag not in {"testsuite", "testsuites"}:
            continue
        group_cases = list(group.iter("testcase"))
        counters = {
            "tests": len(group_cases),
            "skipped": sum(case.find("skipped") is not None for case in group_cases),
        }
        for key, actual in counters.items():
            declared = group.get(key)
            if declared is None:
                continue
            try:
                count = int(declared)
            except ValueError as exc:
                raise ValueError(f"invalid {key} count") from exc
            if count != actual:
                raise ValueError(
                    f"{key} count ({count}) does not match test case evidence ({actual})"
                )
    out: list[tuple[str, str]] = []
    for case in cases:
        node = case.find("skipped")
        if node is None:
            continue
        name = case.get("name") or "?"
        reason = (node.get("message") or "").strip().splitlines()
        out.append((name, reason[0][:160] if reason else "no reason recorded"))
    return out


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: check_no_skips.py <junit.xml>", file=sys.stderr)
        return 2
    path = Path(argv[0])
    if not path.is_file():
        print(f"FAIL: junit file not found: {path}", file=sys.stderr)
        return 1

    try:
        skipped = skipped_cases(path)
    except (ET.ParseError, OSError, ValueError) as error:
        print(f"FAIL: {path.name} — invalid JUnit report: {error}", file=sys.stderr)
        return 1
    if not skipped:
        print(f"OK: {path.name} — no skipped tests")
        return 0

    print(f"FAIL: {path.name} — {len(skipped)} skipped test(s):", file=sys.stderr)
    for name, reason in skipped:
        print(f"  - {name}: {reason}", file=sys.stderr)
    print(
        "A skipped test is not a passing test: start the dependency it needs "
        "(service container) or delete the test.",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
