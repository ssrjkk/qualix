"""Regression tests for the dependency-free coverage badge."""

import json
import sys
from pathlib import Path
from xml.etree import ElementTree

import pytest

from scripts.generate_coverage_badge import badge_svg, coverage_percent, main

pytestmark = pytest.mark.unit
SVG = {"svg": "http://www.w3.org/2000/svg"}


def test_combines_line_and_branch_coverage():
    report = {
        "totals": {
            "covered_lines": 10,
            "num_statements": 10,
            "covered_branches": 5,
            "num_branches": 10,
        }
    }
    assert coverage_percent(report) == 75
    assert coverage_percent({"totals": {"covered_lines": 3, "num_statements": 4}}) == 75
    assert coverage_percent({"totals": {"covered_lines": 0, "num_statements": 0}}) == 0


@pytest.mark.parametrize("bad", [None, {}, {"totals": []}, {"totals": {}}])
def test_rejects_invalid_report(bad):
    with pytest.raises(ValueError, match="coverage (report|count)"):
        coverage_percent(bad)


@pytest.mark.parametrize("bad", [-1, True, 11, 0.5, "1"])
def test_rejects_invalid_counter(bad):
    with pytest.raises(ValueError, match="coverage count|covered counts"):
        coverage_percent({"totals": {"covered_lines": bad, "num_statements": 10}})


@pytest.mark.parametrize(
    ("percent", "color"),
    [(0, "#e05d44"), (50, "#fe7d37"), (75, "#97ca00"), (90, "#4b0"), (100, "#4b0")],
)
def test_svg_label_percentage_and_color(percent, color):
    svg = badge_svg(percent)
    root = ElementTree.fromstring(svg)
    label = f"coverage: {percent:.2f}%"
    assert root.attrib["aria-label"] == label
    assert root.find("svg:title", SVG).text == label
    assert color in svg
    assert svg == badge_svg(percent)


@pytest.mark.parametrize("bad", [-1, 101, float("nan"), float("inf")])
def test_rejects_invalid_percent(bad):
    with pytest.raises(ValueError, match="coverage percentage"):
        badge_svg(bad)


def test_cli_uses_report_and_does_not_overwrite_on_bad_input(tmp_path, monkeypatch):
    report = tmp_path / "coverage.json"
    badge = tmp_path / "coverage.svg"
    report.write_text(json.dumps({"totals": {"covered_lines": 37, "num_statements": 40}}))
    monkeypatch.setattr(sys, "argv", ["generate_coverage_badge.py", str(report), str(badge)])
    main()
    svg = badge.read_text()
    assert "92.50%" in svg
    report.write_text("{}")
    with pytest.raises(ValueError, match="coverage report"):
        main()
    assert badge.read_text() == svg


@pytest.mark.parametrize("existing", [True, False])
@pytest.mark.parametrize("failure", ["write", "replace"])
def test_saving_badge_never_publishes_partial_svg(tmp_path, monkeypatch, existing, failure):
    report = tmp_path / "coverage.json"
    badge = tmp_path / "coverage.svg"
    report.write_text(
        json.dumps({"totals": {"covered_lines": 3, "num_statements": 4}}), encoding="utf-8"
    )
    original = badge_svg(50).encode("utf-8")
    if existing:
        badge.write_bytes(original)
    expected_paths = set(tmp_path.iterdir())
    monkeypatch.setattr(sys, "argv", ["generate_coverage_badge.py", str(report), str(badge)])
    write_text = Path.write_text

    def fail_write(path, _data, **kwargs):
        write_text(path, "<svg", **kwargs)
        raise OSError("simulated incomplete write")

    def fail_replace(_path, _destination):
        raise OSError("simulated failed replacement")

    with monkeypatch.context() as patch:
        if failure == "write":
            patch.setattr(Path, "write_text", fail_write)
        else:
            patch.setattr(Path, "replace", fail_replace)
        with pytest.raises(OSError, match="simulated"):
            main()
    assert set(tmp_path.iterdir()) == expected_paths
    if existing:
        assert badge.read_bytes() == original

    main()
    assert "75.00%" in badge.read_text(encoding="utf-8")
    assert ElementTree.parse(badge).getroot().tag == "{http://www.w3.org/2000/svg}svg"
    assert set(tmp_path.iterdir()) == {report, badge}


@pytest.mark.parametrize("alias", [False, True])
def test_cli_rejects_badge_destination_aliasing_source_report(tmp_path, monkeypatch, capsys, alias):
    report = tmp_path / "coverage.json"
    original = b'{"totals":{"covered_lines":3,"num_statements":4},"meta":{"version":"fixture"}}'
    report.write_bytes(original)
    (tmp_path / "child").mkdir()
    destination = tmp_path / "child" / ".." / report.name if alias else report
    monkeypatch.setattr(sys, "argv", ["generate_coverage_badge.py", str(report), str(destination)])

    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 2
    assert "badge destination is the source coverage report" in capsys.readouterr().err
    assert report.read_bytes() == original
    assert set(tmp_path.iterdir()) == {report, tmp_path / "child"}

    badge = tmp_path / "coverage.svg"
    monkeypatch.setattr(sys, "argv", ["generate_coverage_badge.py", str(report), str(badge)])
    main()
    assert "75.00%" in badge.read_text(encoding="utf-8")
    assert report.read_bytes() == original


@pytest.mark.parametrize(
    ("meta", "branches"),
    [({}, {"num_branches": 2}), ({}, {"covered_branches": 0}), ({"branch_coverage": True}, {})],
)
def test_cli_incomplete_branch_counts_do_not_replace_badge(tmp_path, monkeypatch, meta, branches):
    report = tmp_path / "coverage.json"
    badge = tmp_path / "coverage.svg"
    totals = {"covered_lines": 2, "num_statements": 2, **branches}
    report.write_text(json.dumps({"meta": meta, "totals": totals}), encoding="utf-8")
    previous = badge_svg(75).encode("utf-8")
    badge.write_bytes(previous)
    monkeypatch.setattr(sys, "argv", ["generate_coverage_badge.py", str(report), str(badge)])

    with pytest.raises(ValueError, match="branch counts"):
        main()
    assert badge.read_bytes() == previous
