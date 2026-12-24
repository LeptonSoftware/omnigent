"""Tell a relaunched Claude session which background work ended with the last process.

Background commands, monitors and subagents run inside the Claude process, so an
idle shutdown or a crash of the runner ends them without a word. Every ``Stop``
hook lists what is still running; that list is kept outside the bridge directory,
which the orphan sweep deletes once its runner is dead, and the first
``SessionStart`` of the next process reads it back.
"""

from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path

from omnigent.harnesses.claude_native.bridge import _TERMINAL_BACKGROUND_TASK_STATUSES
from omnigent.process_logging import data_dir

_DIR_NAME = "claude-native-open-work"
_LIST_LIMIT = 20
_LABEL_MAX_CHARS = 200
# A session nobody resumes would otherwise leave its file for good.
_KEEP_S = 30 * 24 * 60 * 60.0


def _path(claude_session_id: str) -> Path | None:
    if not claude_session_id or not claude_session_id.replace("-", "").isalnum():
        return None
    return data_dir() / _DIR_NAME / f"{claude_session_id}.json"


def _task_label(task: object) -> str | None:
    """Return one line for a task still running, or ``None`` when it ended."""
    if not isinstance(task, dict) or task.get("status") in _TERMINAL_BACKGROUND_TASK_STATUSES:
        return None
    # The command is the fallback only: it can carry a credential, and this file
    # outlives the bridge directory.
    text = task.get("description") or task.get("command") or "no description"
    label = " ".join(str(text).split())[:_LABEL_MAX_CHARS]
    return f"{task.get('type') or 'task'} {task.get('id') or '(no id)'}: {label}"


def remember_open_work(payload: dict[str, object]) -> None:
    """
    Keep the work a finished turn left running, or forget it when none is left.

    :param payload: ``Stop`` hook payload with ``session_id``,
        ``background_tasks`` and ``session_crons``.
    """
    path = _path(str(payload.get("session_id") or ""))
    if path is None:
        return
    raw_tasks = payload.get("background_tasks")
    raw_crons = payload.get("session_crons")
    tasks = (
        [label for t in raw_tasks if (label := _task_label(t))]
        if isinstance(raw_tasks, list)
        else []
    )
    crons = len(raw_crons) if isinstance(raw_crons, list) else 0
    if not tasks and not crons:
        path.unlink(missing_ok=True)
        return
    now = time.time()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    # ``mkstemp`` creates the file readable by its owner only.
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump({"at": now, "tasks": tasks, "crons": crons}, handle)
    os.replace(tmp, path)
    for other in path.parent.glob("*.json"):
        if other != path and now - other.stat().st_mtime > _KEEP_S:
            other.unlink(missing_ok=True)


def take_lost_work_notice(claude_session_id: str) -> str | None:
    """
    Return the notice for work that ended with the previous process, once.

    :param claude_session_id: The resumed Claude session id.
    :returns: Text for the resumed session, or ``None`` when nothing was open.
    """
    path = _path(claude_session_id)
    if path is None or not path.exists():
        return None
    saved = json.loads(path.read_text(encoding="utf-8"))
    os.unlink(path)
    tasks: list[str] = saved["tasks"]
    since = time.strftime("%Y-%m-%d %H:%MZ", time.gmtime(saved["at"]))
    lines = [f"This session's process was restarted. Its last turn ended at {since}."]
    if tasks:
        lines.append(
            "This background work was running then and ended with the old process, unless it "
            "had finished before. It will not report back. Check what it left behind, then "
            "start again what is still needed:"
        )
        lines += [f"- {task}" for task in tasks[:_LIST_LIMIT]]
        if len(tasks) > _LIST_LIMIT:
            lines.append(f"- and {len(tasks) - _LIST_LIMIT} more")
    if saved["crons"]:
        lines.append(
            f"It also had {saved['crons']} scheduled session task(s). They did not run while the "
            "session was down: list them, and create again any that are missing."
        )
    return "\n".join(lines)
