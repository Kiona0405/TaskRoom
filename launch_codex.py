"""Resolve the name once per Codex session."""
import os
import subprocess


def display_name(pid=None):
    if os.environ.get("TASKROOM_NAME"):
        return os.environ["TASKROOM_NAME"]
    if os.environ.get("TMUX"):
        try:
            name = subprocess.check_output(["tmux", "display-message", "-p", "#S"],
                                           text=True, timeout=1, stderr=subprocess.DEVNULL).strip()
            if name:
                return name
        except (OSError, subprocess.SubprocessError):
            pass
    return "Codex · " + str(pid or os.getpid())
