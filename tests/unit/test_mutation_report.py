"""Offline mutation-report tests using only disposable sources and runner stubs."""

from pathlib import Path
from subprocess import CompletedProcess

import pytest

from scripts import mutation_test


@pytest.fixture
def target(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    source = tmp_path / "fixture.py"
    source.write_bytes(b"def matches(value):\r\n    return value == 1\r\n")
    monkeypatch.setattr(mutation_test, "REPO", tmp_path)
    monkeypatch.setattr(mutation_test, "TARGETS", [(source, [])])
    return source


def runner(monkeypatch: pytest.MonkeyPatch, statuses: list[int]) -> None:
    results = iter(statuses)

    def run(*args: object, **kwargs: object) -> CompletedProcess[str]:
        return CompletedProcess([], next(results), stdout="fixture output", stderr="")

    monkeypatch.setattr(mutation_test.subprocess, "run", run)


@pytest.mark.unit
@pytest.mark.parametrize("statuses", [[1], [5], [0, 2], [0, 3], [0, 4], [0, 5]])
def test_failed_runner_does_not_certify_mutation_score(target, monkeypatch, capsys, statuses):
    original = target.read_bytes()
    runner(monkeypatch, statuses)
    with pytest.raises(SystemExit) as result:
        mutation_test.main()
    assert result.value.code != 0
    assert "Mutation score:" not in capsys.readouterr().out
    assert target.read_bytes() == original


@pytest.mark.unit
def test_no_generated_mutants_is_not_a_perfect_score(target, monkeypatch, capsys):
    target.write_text("pass\n", encoding="utf-8")
    runner(monkeypatch, [0])
    with pytest.raises(SystemExit) as result:
        mutation_test.main()
    assert result.value.code != 0
    assert "Mutation score:" not in capsys.readouterr().out


@pytest.mark.unit
@pytest.mark.parametrize("status", [0, 1])
def test_real_mutant_test_result_keeps_existing_meaning(target, monkeypatch, capsys, status):
    original = target.read_bytes()
    runner(monkeypatch, [0, status])
    if status == 0:
        with pytest.raises(SystemExit) as result:
            mutation_test.main()
        assert result.value.code == 1
    else:
        mutation_test.main()
    report = capsys.readouterr().out
    assert ("SURVIVED" if status == 0 else "KILLED") in report
    assert ("Mutation score: 0.0%" if status == 0 else "Mutation score: 100.0%") in report
    assert target.read_bytes() == original
