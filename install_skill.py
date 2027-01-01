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
        return entry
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
    return entry


def approve_hooks(path, entry):
    print(f"登録先 {path}")
    print("Task Room のユーザーフック（他のプロジェクトで実行）")
    for event, action in [
        ("SessionStart", "入室"), ("UserPromptSubmit", "作業開始"),
        ("Stop", "作業完了"), ("Interrupt", "中断"), ("SessionEnd", "退出"),
    ]:
        print(f"  {event}  {action}")
    print("共通の実行コマンド", entry["hooks"][0]["command"])
    try:
        answer = input("この5件を信頼して有効にしますか？ [y/N] ")
    except EOFError:
        answer = ""
    if answer.strip().lower() not in ("y", "yes"):
        print("登録は完了しました。承認状態は変更していません。後から /hooks で確認できます。")
        return
    import pod_hooks
    try:
        pod_hooks.configure(path, entry)
    except (OSError, RuntimeError, ValueError, KeyError, IndexError, TypeError) as exc:
        sys.exit(f"有効化を確認できませんでした。Codex の /hooks で確認してください。{exc}")
    print("Task Room の5件が有効です。新しい Codex セッションを開始してください。")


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
    path = config.with_name("hooks.json")
    entry = add_hooks(path)
    if not destination.is_symlink():
        destination.symlink_to(SOURCE, target_is_directory=True)
    approve_hooks(path, entry)


if __name__ == "__main__":
    install()
