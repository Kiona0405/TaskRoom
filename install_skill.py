"""Link the skill and register its auto-join server in the user's Codex config."""
import json
import os
import shlex
import tempfile
from pathlib import Path
import subprocess
import sys
import tomllib

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / ".agents/skills/task-room"


def add_hooks(path):
    if path.is_symlink():
        sys.exit(f"シンボリックリンクの設定を保持しました。{path}")
    original = path.read_text() if path.exists() else None
    data = json.loads(original) if original is not None else {}
    groups = data.setdefault("hooks", {})
    # The project already supplies its own hooks.
    command = ('if [ "$(git rev-parse --show-toplevel 2>/dev/null)" != '
               + shlex.quote(str(ROOT)) + ' ]; then exec '
               + shlex.join([sys.executable, str(ROOT / "codex_hook.py")]) + '; fi')
    entry = {"hooks": [{"type": "command", "command": command, "timeout": 3}]}
    changed = False
    for event in json.loads((ROOT / ".codex/hooks.json").read_text())["hooks"]:
        handlers = groups.setdefault(event, [])
        if entry not in handlers:
            handlers.append(entry)
            changed = True
    if not changed:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")
    try:
        if (path.read_text() if path.exists() else None) != original:
            sys.exit("hooks.json が更新されました。再実行してください。")
        os.replace(f.name, path)
    finally:
        Path(f.name).unlink(missing_ok=True)


def install():
    home = Path.home()
    destination = home / ".agents/skills/task-room"
    config = Path(os.getenv("CODEX_HOME", home / ".codex")) / "config.toml"
    settings = tomllib.loads(config.read_text()) if config.exists() else {}
    existing = settings.get("mcp_servers", {}).get("taskroom")
    args = [str(ROOT / "taskroom_mcp.py")]
    if existing is not None and (existing.get("args") != args or
                                 existing.get("command") != sys.executable or
                                 not existing.get("enabled", True)):
        sys.exit("既存の taskroom MCP 設定を保持しました。codex mcp get taskroom で確認してください。")
    if os.path.lexists(destination) and destination.resolve() != SOURCE:
        sys.exit(f"既存のスキルを保持しました。{destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    if existing is None:
        subprocess.run(["codex", "mcp", "add", "taskroom", "--", sys.executable, *args],
                       cwd=home, check=True)
    add_hooks(config.with_name("hooks.json"))
    if not destination.is_symlink():
        destination.symlink_to(SOURCE, target_is_directory=True)
    print("Codex の /hooks で Task Room の5件を確認し、有効にしてから新しいセッションを開始してください。")


if __name__ == "__main__":
    install()
