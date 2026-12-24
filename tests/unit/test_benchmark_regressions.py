"""Regression tests for CI's read-only, report-only benchmark threshold."""

import json
import sys
from pathlib import Path

import pytest

from scripts.check_benchmark_regressions import SUITE, Comparison, compare, main, report

pytestmark = pytest.mark.unit


def current(*benchmarks):
    return {"benchmarks": [{"fullname": name, "stats": {"ops": ops}} for name, ops in benchmarks]}


def previous(commit, *benchmarks, tool="pytest", unit="iter/sec"):
    return {
        "commit": {"id": commit},
        "tool": tool,
        "benches": [{"name": name, "value": ops, "unit": unit} for name, ops in benchmarks],
    }


def history(*suites):
    return {"entries": {SUITE: list(suites)}}


def test_missing_baseline_or_only_current_commit():
    data = current(("test", 100))
    for cache in (None, {"entries": {}}, history(), history(previous("new", ("test", 200)))):
        result = compare(data, cache, "new")
        assert result == Comparison(None, 0, [], [])
        assert "no comparison" in report(result)


def test_latest_distinct_commit_threshold_and_ops_direction():
    old = previous("oldest", ("slower", 10))
    prior = previous("prior", ("slower", 200), ("boundary", 150), ("faster", 100), ("removed", 50))
    same = previous("new", ("slower", 1000))
    result = compare(
        current(("slower", 100), ("boundary", 100), ("faster", 200), ("added", 1)),
        history(old, prior, same),
        "new",
    )
    assert result == Comparison("prior", 3, [("slower", 2.0)], [])


@pytest.mark.parametrize("bad", [0, -1, float("inf"), float("nan"), True, "100", None])
def test_skips_invalid_old_or_new_values(bad):
    for old, new in ((bad, 100), (100, bad)):
        result = compare(current(("test", new)), history(previous("prior", ("test", old))), "new")
        assert result == Comparison("prior", 0, [], ["test"])


def test_skips_incompatible_metric_and_nonfinite_ratio():
    cache = history(previous("prior", ("test", 100), unit="ns"))
    assert compare(current(("test", 10)), cache, "new").skipped == ["test"]
    cache = history(previous("prior", ("test", 1e308)))
    assert compare(current(("test", 1e-308)), cache, "new").skipped == ["test"]


@pytest.mark.parametrize(
    ("data", "cache", "message"),
    [
        ({"benchmarks": []}, None, "no tests"),
        ({"benchmarks": [None]}, None, "current benchmark"),
        (current(("test", 10), ("test", 20)), None, "duplicate current"),
        (current(("test", 10)), {}, "history entries"),
        (current(("test", 10)), history(previous("prior", ("test", 10), tool="cargo")), "pytest"),
    ],
)
def test_reports_malformed_structure_as_failure(data, cache, message):
    with pytest.raises(ValueError, match=message):
        compare(data, cache, "new")


def _invoke(monkeypatch, tmp_path: Path, cache_text: str | None):
    data = tmp_path / "current.json"
    cache = tmp_path / "history.json"
    summary = tmp_path / "summary.md"
    data.write_text(json.dumps(current(("test<&\r\n::error::%", 100), ("edge", 100))))
    if cache_text is not None:
        cache.write_text(cache_text)
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "check_benchmark_regressions.py",
            "--current",
            str(data),
            "--history",
            str(cache),
            "--commit",
            "new",
        ],
    )
    return main(), summary


def test_cli_warns_but_does_not_fail_on_regression(tmp_path, monkeypatch, capsys):
    cache = history(previous("prior", ("test<&\r\n::error::%", 200), ("edge", 150)))
    status, summary = _invoke(monkeypatch, tmp_path, json.dumps(cache))
    assert status == 0
    output = capsys.readouterr().out
    assert output.count("::warning::") == 1
    assert "test<&%0D%0A::error::%25" in output
    assert "\n::error::" not in output
    content = summary.read_text()
    assert "report-only" in content
    assert "1 slowdowns exceeding 150%" in content
    assert "2.00x slower" in content
    assert "test&lt;&amp;" in content
    assert "edge" not in content


def test_cli_cache_miss_is_success(tmp_path, monkeypatch):
    status, summary = _invoke(monkeypatch, tmp_path, None)
    assert status == 0
    assert "no comparison" in summary.read_text()


@pytest.mark.parametrize("malformed", ["{", "null", "[]"])
def test_cli_invalid_existing_cache_is_error(tmp_path, monkeypatch, capsys, malformed):
    status, summary = _invoke(monkeypatch, tmp_path, malformed)
    assert status == 1
    assert not summary.exists()
    assert "Invalid benchmark comparison input" in capsys.readouterr().err
