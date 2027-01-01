"""Read only configured Pod streams. No inbound network listener."""
import json
import os
import queue
import re
import select
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path

CONFIG = Path.home() / "TaskRoom/k8s.json"
START = """from pathlib import Path
import sys,runpy
root=Path.home()/'.local/share/task-room'
sys.path.insert(0,str(root))
runpy.run_path(str(root/'pod_agent.py'),run_name='__main__')
"""


def command(target):
    context = target["context"]
    if not isinstance(context, str) or not context or context.startswith("-"):
        raise ValueError("context を確認してください")
    for field in ("namespace", "pod", "container"):
        if not re.fullmatch(r"[a-z0-9][a-z0-9.-]*", target[field]):
            raise ValueError(f"{field} を確認してください")
    return ["kubectl", "--context", context, "-n", target["namespace"], "exec", "-i",
            target["pod"], "-c", target["container"], "--", "python3"]


def load(path=CONFIG):
    data = json.loads(path.read_text()) if path.exists() else []
    if not isinstance(data, list):
        raise ValueError("k8s.json は配列で指定してください")
    if len({tuple(command(t)) for t in data}) != len(data):
        raise ValueError("Pod が重複しています")
    return data


def exchange(process, request):
    process.stdin.write((json.dumps(request) + "\n").encode())
    process.stdin.flush()
    limit = time.monotonic() + 12
    buf = bytearray()
    while len(buf) < 5000000:
        ready, _, _ = select.select([process.stdout], [], [], max(0, limit - time.monotonic()))
        if not ready:
            raise TimeoutError()
        chunk = os.read(process.stdout.fileno(), 65536)
        if not chunk:
            raise EOFError()
        buf.extend(chunk)
        if b"\n" in chunk:
            return json.loads(buf)
    raise ValueError("Pod の報告が大きすぎます")


def normalize(data, prefix, label):
    def field(obj, key):
        value = obj[key]
        if not isinstance(value, str) or not value.strip():
            raise ValueError(key)
        return value

    events, questions = [], []
    for event in data["agents"]:
        item = {k: field(event, k) for k in ("id", "name", "taskId", "task", "state", "summary", "at")}
        if item["state"] not in ("idle", "working", "waiting", "done", "blocked"):
            raise ValueError("state")
        stamp = datetime.fromisoformat(item["at"])
        if stamp.tzinfo is None:
            raise ValueError("at")
        item.update(id=prefix + item["id"], pod=label, agent="Codex",
                    at=stamp.isoformat(timespec="milliseconds"))
        events.append(item)
    for q in data["questions"]:
        opts = q["options"]
        if (not isinstance(opts, list) or not 2 <= len(opts) <= 5
                or not all(isinstance(x, str) and 0 < len(x) <= 120 for x in opts)):
            raise ValueError("options")
        questions.append(dict(id=prefix + field(q, "id"), name=field(q, "name") + " ・ " + label,
                              question=field(q, "question"), options=opts))
    return events, questions


class Pod(threading.Thread):
    def __init__(self, target, index):
        super().__init__(daemon=True)
        self.argv = command(target) + ["-u", "-c", START]
        self.prefix = f"k8s:{index}:"
        self.label = "/".join(target[k] for k in ("context", "namespace", "pod", "container"))
        self.snapshot = ([], [], "接続を確認中")
        self.requests = queue.Queue()
        self.stop = threading.Event()
        self.process = None

    def close(self):
        self.stop.set()
        self.requests.put(None)
        process = self.process
        if process:
            process.terminate()

    def answer(self, key, option):
        if not any(q["id"] == key and option in q["options"] for q in self.snapshot[1]):
            raise ValueError("Pod の質問が更新されました")
        reply = queue.Queue()
        self.requests.put((dict(id=key[len(self.prefix):], answer=option), reply, time.monotonic() + 5))
        try:
            error = reply.get(timeout=14)
        except queue.Empty:
            raise ValueError("Pod への回答結果を確認できませんでした") from None
        if error:
            raise ValueError(error)

    def run(self):
        while not self.stop.is_set():
            reply = None
            try:
                self.process = subprocess.Popen(self.argv, stdin=subprocess.PIPE,
                                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
                request = {}
                while not self.stop.is_set():
                    data = exchange(self.process, request)
                    if data != {"unchanged": True}:
                        self.snapshot = (*normalize(data, self.prefix, self.label), "")
                    if reply:
                        reply.put("回答済み、または期限切れです" if data.get("error") else None)
                        reply = None
                    try:
                        item = self.requests.get(timeout=2)
                    except queue.Empty:
                        request = {}
                        continue
                    if item is None:
                        return
                    request, reply, deadline = item
                    if time.monotonic() > deadline:
                        reply.put("Pod への送信がタイムアウトしました")
                        request, reply = {}, None
            except (OSError, EOFError, ValueError, KeyError, TypeError, OverflowError):
                self.snapshot = ([], [], "通信エラー・再試行中")
                if reply:
                    reply.put("Pod への回答結果を確認できませんでした")
                while True:
                    try:
                        item = self.requests.get_nowait()
                    except queue.Empty:
                        break
                    if item:
                        item[1].put("Pod に接続できませんでした")
            finally:
                if self.process:
                    self.process.kill()
                    self.process.wait()
                    self.process.stdin.close()
                    self.process.stdout.close()
                    self.process = None
            self.stop.wait(5)


class Fleet:
    def __init__(self, path=CONFIG):
        self.pods = []
        self.warning = ""
        try:
            self.pods = [Pod(t, i) for i, t in enumerate(load(path))]
        except (OSError, ValueError, TypeError, KeyError):
            self.warning = "TaskRoom/k8s.json を確認してください"
        for pod in self.pods:
            pod.start()

    def close(self):
        for pod in self.pods:
            pod.close()

    def answer(self, key, option):
        for pod in self.pods:
            if key.startswith(pod.prefix):
                return pod.answer(key, option)
        raise ValueError("Pod が見つかりません")

    def merge(self, agents, questions):
        lines = [self.warning] if self.warning else []
        for pod in self.pods:
            events, pending, error = pod.snapshot
            agents.extend(events)
            questions.extend(pending)
            lines.append(pod.label + " ・ " + (error or f"{len({e['id'] for e in events})}人"))
        return agents, questions, "　".join(lines)
