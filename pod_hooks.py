"""Configure only the five user hooks installed by Task Room for Codex."""
import json
import signal
import subprocess
from contextlib import contextmanager
from pathlib import Path

EVENTS = {"SessionStart", "UserPromptSubmit", "Stop", "Interrupt", "SessionEnd"}


@contextmanager
def codex_api():
    def timeout(*_):
        raise TimeoutError("Codex の設定がタイムアウトしました")

    process = subprocess.Popen(["codex", "app-server"], cwd=Path.home(), text=True,
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    previous = signal.signal(signal.SIGALRM, timeout)
    signal.alarm(30)
    serial = 0

    def call(method, params):
        nonlocal serial
        serial += 1
        request = dict(jsonrpc="2.0", method=method, params=params, id=serial)
        process.stdin.write(json.dumps(request) + "\n")
        process.stdin.flush()
        for line in process.stdout:
            result = json.loads(line)
            if result.get("id") == serial and "method" not in result:
                if "error" in result:
                    raise RuntimeError(f"{method}: {result['error'].get('message')}")
                return result["result"]
        raise RuntimeError("Codex app-server が応答しませんでした")

    try:
        call("initialize", {"clientInfo": {"name": "taskroom_setup", "version": "1"}})
        process.stdin.write('{"jsonrpc":"2.0","method":"initialized"}\n')
        process.stdin.flush()
        yield call
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)
        process.stdin.close()
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        process.stdout.close()


def select_hooks(call, path, entry):
    groups = json.loads(path.read_text())["hooks"]
    command = entry["hooks"][0]["command"]
    listing = call("hooks/list", {"cwds": [str(Path.home())]})["data"][0]
    selected = {}
    for hook in listing["hooks"]:
        if (hook.get("source") != "user" or hook.get("isManaged")
                or hook.get("command") != command or Path(hook["sourcePath"]).resolve() != path.resolve()):
            continue
        event = hook["eventName"][0].upper() + hook["eventName"][1:]
        if event not in EVENTS:
            continue
        # The source index must still point to the exact group we installed.
        _, group, index = hook["key"].rsplit(":", 2)
        if (event in selected or hook["handlerType"] != "command" or index != "0"
                or not group.isdecimal() or groups[event][int(group)] != entry
                or hook.get("matcher") or hook.get("async") or hook["timeoutSec"] != 3):
            raise ValueError(f"{event} のフック定義が一致しません")
        selected[event] = hook
    if selected.keys() != EVENTS:
        raise ValueError("Codex が Task Room の5件を認識できませんでした。Codex バージョンを確認してください")
    return selected


def configure(path, entry):
    with codex_api() as call:
        selected = select_hooks(call, path, entry)
        states = {h["key"]: {"enabled": True, "trusted_hash": h["currentHash"]}
                  for h in selected.values() if not h["enabled"] or h["trustStatus"] != "trusted"}
        if states:
            call("config/batchWrite", {"edits": [
                {"keyPath": "hooks.state", "value": states, "mergeStrategy": "upsert"}]})
        verified = select_hooks(call, path, entry)
        for event, hook in verified.items():
            if (hook["trustStatus"] != "trusted" or not hook["enabled"]
                    or hook["currentHash"] != selected[event]["currentHash"]):
                raise RuntimeError(f"{event} の有効化を確認できませんでした")
