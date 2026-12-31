"""Synthetic local reporting tests: an empty report cannot certify a suite."""

from pathlib import Path

import pytest

from scripts.check_no_skips import main


@pytest.mark.unit
@pytest.mark.parametrize("xml", ["<testsuites/>", '<testsuite tests="0" skipped="0"/>'])
def test_empty_junit_is_not_a_passing_report(tmp_path: Path, capsys, xml: str) -> None:
    report = tmp_path / "junit.xml"
    report.write_text(xml, encoding="utf-8")
    assert main([str(report)]) == 1
    assert "no test cases" in capsys.readouterr().err


@pytest.mark.unit
def test_report_with_no_skipped_cases_passes(tmp_path: Path) -> None:
    report = tmp_path / "junit.xml"
    report.write_text('<testsuite><testcase name="fixture"/></testsuite>', encoding="utf-8")
    assert main([str(report)]) == 0


@pytest.mark.unit
def test_report_with_skipped_case_fails(tmp_path: Path, capsys) -> None:
    report = tmp_path / "junit.xml"
    report.write_text(
        '<testsuite><testcase name="fixture">'
        '<skipped message="not executed"/></testcase></testsuite>',
        encoding="utf-8",
    )
    assert main([str(report)]) == 1
    assert "not executed" in capsys.readouterr().err


@pytest.mark.unit
@pytest.mark.parametrize("xml", ["<not-junit><testcase/></not-junit>", "<testsuite>"])
def test_invalid_report_fails(tmp_path: Path, capsys, xml: str) -> None:
    report = tmp_path / "junit.xml"
    report.write_text(xml, encoding="utf-8")
    assert main([str(report)]) == 1
    assert "invalid JUnit report" in capsys.readouterr().err


@pytest.mark.unit
@pytest.mark.parametrize(
    "xml",
    [
        '<testsuite skipped="1"><testcase name="fixture"/></testsuite>',
        '<testsuites skipped="1"><testsuite skipped="0">'
        '<testcase name="fixture"/></testsuite></testsuites>',
        '<testsuite skipped="invalid"><testcase name="fixture"/></testsuite>',
    ],
)
def test_inconsistent_skipped_count_fails(tmp_path: Path, capsys, xml: str) -> None:
    report = tmp_path / "junit.xml"
    report.write_text(xml, encoding="utf-8")
    assert main([str(report)]) == 1
    assert "invalid JUnit report" in capsys.readouterr().err


@pytest.mark.unit
@pytest.mark.parametrize(
    "xml",
    [
        '<testsuite tests="5" skipped="0"><testcase name="fixture"/></testsuite>',
        '<testsuites tests="2"><testsuite tests="1">'
        '<testcase name="fixture"/></testsuite></testsuites>',
        '<testsuite tests="invalid"><testcase name="fixture"/></testsuite>',
    ],
)
def test_inconsistent_test_count_fails(tmp_path: Path, capsys, xml: str) -> None:
    report = tmp_path / "junit.xml"
    report.write_text(xml, encoding="utf-8")
    assert main([str(report)]) == 1
    assert "invalid JUnit report" in capsys.readouterr().err
