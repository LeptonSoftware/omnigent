"""A session resumed in a new process is told which background work it lost."""

from __future__ import annotations

import io
import json
import os
import shutil
import sys
import time
from pathlib import Path

import pytest

from omnigent.harnesses.claude_native import hook as claude_native_hook
from omnigent.harnesses.claude_native.bridge import prepare_bridge_dir

SID = "796fcb23-791e-432d-b0d1-1d4f28ed1661"
BUILD = {
    "id": "bftd1igvo",
    "type": "shell",
    "status": "running",
    "description": "Full test suite",
    "command": "TOKEN=hunter2 cargo test",
}
CRON = {"id": "c1", "cron": "7 * * * *"}


class Session:
    """Drives the real hook command the way Claude Code does."""

    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys) -> None:
        self.tmp_path, self.monkeypatch, self.capsys = tmp_path, monkeypatch, capsys
        self.launch()

    def launch(self) -> None:
        self.bridge_dir = prepare_bridge_dir("conv_a", workspace=self.tmp_path)

    def hook(self, event: str, **fields: object) -> str | None:
        payload = {"hook_event_name": event, "session_id": SID, **fields}
        self.monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))
        assert claude_native_hook.main(["--bridge-dir", str(self.bridge_dir)]) == 0
        captured = self.capsys.readouterr()
        assert captured.err == ""
        if not captured.out:
            return None
        output = json.loads(captured.out)["hookSpecificOutput"]
        assert output["hookEventName"] == "SessionStart"
        return output["additionalContext"]

    def stop(self, tasks: list | None = None, crons: list | None = None) -> None:
        self.hook("Stop", background_tasks=tasks or [], session_crons=crons or [])

    def resume(self) -> str | None:
        return self.hook("SessionStart", source="resume")


@pytest.fixture
def session(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys) -> Session:
    monkeypatch.setattr("omnigent.harnesses.claude_native.bridge._TRUSTED_PARENT", tmp_path)
    monkeypatch.setattr("omnigent.harnesses.claude_native.bridge._BRIDGE_ROOT", tmp_path / "b")
    monkeypatch.setenv("OMNIGENT_DATA_DIR", str(tmp_path / "data"))
    s = Session(tmp_path, monkeypatch, capsys)
    assert s.hook("SessionStart", source="startup") is None
    return s


def test_relaunch_names_the_lost_work_once(session: Session) -> None:
    done = {**BUILD, "id": "old", "status": "completed", "description": "Finished lint"}
    session.stop([BUILD, done], [CRON])
    # The orphan sweep deletes a dead runner's bridge directory.
    shutil.rmtree(session.bridge_dir)
    session.launch()

    notice = session.resume()

    assert notice is not None
    assert "- shell bftd1igvo: Full test suite" in notice
    assert "1 scheduled session task(s)" in notice
    assert "Finished lint" not in notice
    assert "hunter2" not in notice
    session.launch()
    assert session.resume() is None


def test_nothing_is_said_when_nothing_was_running(session: Session) -> None:
    session.stop([BUILD])
    session.stop()
    session.launch()
    assert session.resume() is None


@pytest.mark.parametrize("source", ["compact", "resume"])
def test_a_live_process_keeps_its_work(session: Session, source: str) -> None:
    session.stop([BUILD])
    assert session.hook("SessionStart", source=source) is None
    session.launch()
    assert "Full test suite" in (session.resume() or "")


def test_another_session_is_not_told(session: Session) -> None:
    session.stop([BUILD])
    session.launch()
    assert session.hook("SessionStart", source="resume", session_id="other-1") is None


def test_the_kept_file_is_private_and_holds_no_command(session: Session) -> None:
    folder = session.tmp_path / "data" / "claude-native-open-work"
    folder.mkdir(parents=True)
    stale = folder / "gone.json"
    stale.write_text("{}")
    os.utime(stale, (time.time() - 31 * 86400,) * 2)

    session.stop([BUILD])

    (kept,) = folder.glob("*.json")
    assert kept.stat().st_mode & 0o777 == 0o600
    assert "hunter2" not in kept.read_text()
