"""Resolve the name once per Codex session."""
import os
import subprocess


def current_pane():
    pane = os.environ.get("TMUX_PANE", "")
    if not os.environ.get("TMUX") or not pane.startswith("%") or not pane[1:].isdigit():
        return None
    try:
        result = subprocess.check_output(
            ["tmux", "display-message", "-p", "-t", pane, "#{pane_id} #{pid}-#{pane_pid}"],
            text=True, timeout=1, stderr=subprocess.DEVNULL).split()
        if len(result) == 2 and result[0] == pane:
            return tuple(result)
    except (OSError, subprocess.SubprocessError):
        pass
    return None


def display_name(pid=None):
    if os.environ.get("TASKROOM_NAME"):
        return os.environ["TASKROOM_NAME"]
    if os.environ.get("TMUX"):
        try:
            name = subprocess.check_output(["tmux", "display-message", "-p", "-t", os.getenv("TMUX_PANE", ""), "#S"],
                                           text=True, timeout=1, stderr=subprocess.DEVNULL).strip()
            if name:
                return name
        except (OSError, subprocess.SubprocessError):
            pass
    return "Codex · " + str(pid or os.getpid())
