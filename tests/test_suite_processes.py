"""When the suite starts more processes. A worker that did would start workers without end."""
from types import SimpleNamespace

import conftest
import pytest

WHOLE = pytest.Config.ArgsSource.TESTPATHS


def processes(monkeypatch, source=WHOLE, worker_by_environment=False, given=None, **more):
    monkeypatch.setattr(conftest, "IS_WORKER", worker_by_environment)
    asked = more.pop("options", {})
    options = SimpleNamespace(**{"numprocesses": given, "dist": "no", "usepdb": False, "trace": False, "capture": "fd", "collectonly": False, **asked})
    conftest.pytest_cmdline_main(SimpleNamespace(option=options, args_source=source, ArgsSource=pytest.Config.ArgsSource, **more))
    return options.numprocesses


def test_the_whole_suite_starts_several(monkeypatch):
    monkeypatch.setattr("os.cpu_count", lambda: 12)
    assert processes(monkeypatch) == conftest.PROCESSES
    monkeypatch.setattr("os.cpu_count", lambda: 2)
    assert processes(monkeypatch) == 2


@pytest.mark.parametrize("more", [{"worker_by_environment": True}, {"workerinput": {}}], ids=["by its environment", "by its configuration"])
def test_a_worker_starts_none(monkeypatch, more):
    assert processes(monkeypatch, **more) is None


@pytest.mark.parametrize("more", [{"source": pytest.Config.ArgsSource.ARGS}, {"options": {"usepdb": True}}, {"options": {"trace": True}}, {"options": {"capture": "no"}}, {"options": {"collectonly": True}}],
                         ids=["chosen files", "debugger", "trace", "output not captured", "list"])
def test_what_is_better_off_in_one_process_stays_there(monkeypatch, more):
    assert processes(monkeypatch, **more) is None


def test_a_number_on_the_command_line_holds(monkeypatch):
    assert [processes(monkeypatch, given=number) for number in (0, 3)] == [0, 3]
