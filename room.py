"""Optional localhost bridge for the task room. Requires an existing attached client."""
import argparse
import json
import re
import secrets
import sys
import subprocess
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
FOCUS = (Path(sys.executable).parent.parent / "Resources" if getattr(sys, "frozen", False) else HERE) / "focus.sh"


def run(*args):
    return subprocess.run(args, check=True, capture_output=True, encoding="utf-8",
                          timeout=10).stdout.strip()


def pane(prefix, target):
    pid = target["identity"]
    value = target["pane"]
    if not re.fullmatch(r"%[0-9]+", value) or not re.fullmatch(r"[0-9]+-[0-9]+", pid):
        raise ValueError("ペインの設定を確認してください")
    actual = run(*prefix, "tmux", "display-message", "-p", "-t", value,
                 "#{pane_id} #{pid}-#{pane_pid} #{session_id}")
    parts = actual.split()
    if len(parts) != 3 or parts[:2] != [value, pid] or not re.fullmatch(r"\$[0-9]+", parts[2]):
        raise ValueError("ペインが変わっています。移動先を再登録してください")
    return parts[2]


def jump(target):
    local = target["local"]
    pane([], local)
    if not run("tmux", "list-clients", "-F", "#{client_tty}"):
        raise ValueError("Mac の tmux に接続してください")
    if "remote" in target:
        r = target["remote"]
        prefix = ["kubectl", "--context", r["context"], "-n", r["namespace"],
                  "exec", r["pod"], "-c", r["container"], "--"]
        session = pane(prefix, r)
        clients = run(*prefix, "tmux", "list-clients", "-F", "#{client_tty} #{client_pid}")
        if r["client"] not in clients.splitlines():
            raise ValueError("Pod の tmux 接続が変わっています。クライアントを再登録してください")
        tty = r["client"].split()[0]
        run(*prefix, "tmux", "switch-client", "-c", tty, "-t", session,
            ";", "select-window", "-t", r["pane"], ";", "select-pane", "-t", r["pane"])
    run("/bin/sh", str(FOCUS), "--focus", local["pane"], local["identity"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("events", type=Path)
    parser.add_argument("--targets", type=Path)
    args = parser.parse_args()
    targets = json.loads(args.targets.read_text()) if args.targets else {}
    token = secrets.token_urlsafe(32)

    class Handler(BaseHTTPRequestHandler):
        def reply(self, code, data, mime="application/json"):
            body = (data if mime == "text/html" else json.dumps(data)).encode()
            self.send_response(code)
            self.send_header("Content-Type", mime + "; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.headers.get("Host") != host:
                return self.reply(403, None)
            if self.path == "/":
                html = (HERE / "index.html").read_text()
                return self.reply(200, html.replace("let bridge=null", f"let bridge='{token}'"), "text/html")
            if self.path != "/events" or self.headers.get("X-Room") != token:
                return self.reply(403, None)
            try:
                with args.events.open("rb") as stream:
                    data = stream.read(5000001)
                if len(data) > 5000000:
                    raise ValueError()
                self.reply(200, {"log": data.decode(), "targets": list(targets)})
            except (OSError, ValueError):
                self.reply(400, "記録ファイルを確認してください（上限5 MB）")

        def do_POST(self):
            if (self.headers.get("Host") != host or self.headers.get("Origin") != "http://" + host
                    or self.headers.get("X-Room") != token or self.path != "/focus"):
                return self.reply(403, None)
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 512:
                    raise ValueError("ID を確認してください")
                target = targets[self.rfile.read(size).decode()]
                jump(target)
            except ValueError as e:
                return self.reply(400, str(e))
            except (OSError, KeyError, TypeError, subprocess.SubprocessError):
                return self.reply(409, "移動できません。登録情報と tmux・Pod の接続を確認してください")
            self.reply(200, "移動処理を実行しました")

    server = HTTPServer(("127.0.0.1", 0), Handler)
    host = "127.0.0.1:" + str(server.server_port)
    print("http://" + host, flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
