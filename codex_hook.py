"""Codex command hooks. Only lifecycle metadata reaches Task Room."""
import json
import os
import sys
import uuid

import choices
import lifecycle
from launch_codex import current_pane, display_name


def report(event, key, pid):
    if event == "SessionStart":
        return choices.change(lifecycle.register, key, pid, display_name(pid)[:80], target=current_pane())
    if event == "SessionEnd":
        return choices.change(lifecycle.end_session, key, pid)
    if event in ("UserPromptSubmit", "Stop"):
        target = current_pane()
        if target:
            with choices.database() as db:
                if db.execute("SELECT 1 FROM agents WHERE id=? AND pid=?", (key, pid)).fetchone():
                    lifecycle.set_pane(db, key, target)
    if event == "UserPromptSubmit":
        return choices.change(lifecycle.update, key, "working", "依頼を受け付けました",
                              task="Codex の作業", taskId=uuid.uuid4().hex)
    if event == "Stop":
        return choices.change(lifecycle.update, key, "done", "Codex が応答を終了しました", automatic=True)
    if event == "Interrupt":
        return choices.change(lifecycle.update, key, "blocked", "作業が中断されました")


if __name__ == "__main__":
    data = json.load(sys.stdin)
    key = data.get("session_id")
    if key and not data.get("agent_id") and data.get("source") != "compact":
        try:
            report(data["hook_event_name"], key, os.getppid())
        except ValueError:
            pass  # Explicit exit and unanswered questions take priority.
