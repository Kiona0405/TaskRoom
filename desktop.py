# coding: utf-8
"""Task Room for macOS. All communication stays inside the application."""
import json
import os
import sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from subprocess import SubprocessError

import AppKit as A
import WebKit as W
import objc
from PyObjCTools import AppHelper

HERE = Path(__file__).resolve().parent
SETTINGS = Path.home() / "TaskRoom" if getattr(sys, "frozen", False) else HERE
sys.path.insert(0, str(HERE))
import room

os.environ["PATH"] = "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
for key in ("TMUX", "TMUX_PANE"):
    os.environ.pop(key, None)


def snapshot(path):
    if path:
        with path.open("rb") as f:
            raw = f.read(5000001)
        if len(raw) > 5000000:
            raise ValueError("記録は 5 MB 以内にしてください")
        config = SETTINGS / "targets.json"
        targets = json.loads(config.read_text(encoding="utf-8")) if config.exists() else {}
        if not isinstance(targets, dict):
            raise ValueError("targets.json の形式を確認してください")
        return {"log": raw.decode(), "title": path.name}, targets
    try:
        rows = room.run("tmux", "list-panes", "-a", "-F",
                        "#{pane_id}|#{pid}-#{pane_pid}|#{pane_current_command}|#{session_name}").splitlines()
    except (OSError, SubprocessError):
        rows = []
    targets, items = {}, []
    for row in rows[:10]:
        pane, identity, cmd, session = row.split("|", 3)
        key = pane + ":" + identity
        targets[key] = {"local": {"pane": pane, "identity": identity}}
        items.append(dict(id=key, name=session, task=cmd, state="working", agent=cmd,
                          pod="Mac " + pane, summary=f"{session} のペイン {pane}。作業状況は未報告です。"))
    return {"panes": items, "total": len(rows)}, targets


class Room(A.NSObject, protocols=[objc.protocolNamed("WKScriptMessageHandler")]):
    def applicationDidFinishLaunching_(self, note):
        self.pool = ThreadPoolExecutor(max_workers=2)
        self.generation = 0
        self.targets = {}
        self.busy = False
        self.pending = False
        self.path = None
        self.mode = "demo"
        app = A.NSApplication.sharedApplication()
        menu = A.NSMenu.new()
        for title, commands in (("Task Room", [("終了", "terminate:", "q")]),
                                ("ウィンドウ", [("最小化", "performMiniaturize:", "m"),
                                             ("閉じる", "performClose:", "w")])):
            item = menu.addItemWithTitle_action_keyEquivalent_(title, None, "")
            sub = A.NSMenu.alloc().initWithTitle_(title)
            item.setSubmenu_(sub)
            for label, selector, key in commands:
                sub.addItemWithTitle_action_keyEquivalent_(label, selector, key)
        app.setMainMenu_(menu)
        frame = A.NSScreen.mainScreen().visibleFrame()
        size = min(1240, frame.size.width-60), min(840, frame.size.height-50)
        self.window = A.NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            ((0, 0), size), 15, A.NSBackingStoreBuffered, False)
        self.window.setTitle_("Task Room  ·  みんなの仕事部屋")
        self.window.setMinSize_((800, 590))
        self.window.setReleasedWhenClosed_(False)
        self.window.center()
        config = W.WKWebViewConfiguration.new()
        config.userContentController().addScriptMessageHandler_name_(self, "room")
        self.web = W.WKWebView.alloc().initWithFrame_configuration_(((0, 0), size), config)
        self.window.setContentView_(self.web)
        self.web.loadHTMLString_baseURL_((HERE / "index.html").read_text(encoding="utf-8"), None)
        self.window.makeKeyAndOrderFront_(None)
        app.activateIgnoringOtherApps_(True)

    def applicationShouldTerminateAfterLastWindowClosed_(self, app):
        return True

    @objc.python_method
    def send(self, data):
        self.web.evaluateJavaScript_completionHandler_("receiveRoom(" + json.dumps(data) + ")", None)
        if os.getenv("TASK_ROOM_TEST"):
            self.web.evaluateJavaScript_completionHandler_(
                """(() => {
                  document.querySelector('.person')?.click()
                  const result = [document.querySelectorAll('.person').length,
                   document.querySelector('#info button')?.textContent]
                  document.querySelector('dialog').close()
                  document.querySelector('#reset').click()
                  result.push(document.querySelectorAll('.person').length)
                  return JSON.stringify(result)
                })()""", self.checked)

    @objc.python_method
    def checked(self, result, error):
        print(ascii(result), ascii(error), flush=True)
        A.NSApp.terminate_(None)

    @objc.python_method
    def finish(self, gen, future, focus):
        if focus:
            self.busy = False
        else:
            self.pending = False
        if gen != self.generation:
            return
        try:
            if focus:
                future.result()
                self.send({"focus": "移動しました"})
            else:
                data, self.targets = future.result()
                self.send(dict(data, targets=list(self.targets)))
        except Exception as exc:
            message = str(exc) if isinstance(exc, ValueError) else "ファイルや tmux・Pod の接続を確認してください"
            self.send({"focus" if focus else "error": message})

    @objc.python_method
    def submit(self, focus, arg):
        generation = self.generation
        job = self.pool.submit(room.jump if focus else snapshot, arg)
        job.add_done_callback(lambda f: AppHelper.callAfter(self.finish, generation, f, focus))

    def userContentController_didReceiveScriptMessage_(self, controller, msg):
        if not msg.frameInfo().isMainFrame():
            return
        body = msg.body()
        action = body.get("action")
        if action == "focus":
            target = self.targets.get(body.get("id"))
            if target and not self.busy:
                self.busy = True
                self.submit(True, target)
            else:
                self.send({"focus": "移動先を確認してください"})
            return
        if action in ("live", "file", "demo"):
            if action == "file":
                panel = A.NSOpenPanel.openPanel()
                panel.setAllowsMultipleSelection_(False)
                panel.setCanChooseDirectories_(False)
                panel.setAllowedFileTypes_(["jsonl", "ndjson", "txt"])
                panel.setDirectoryURL_(A.NSURL.fileURLWithPath_(str(SETTINGS)))
                if panel.runModal() != A.NSModalResponseOK:
                    return
                self.path = Path(panel.URL().path())
            else:
                self.path = None
            self.mode = action
            self.generation += 1
            self.targets = {}
            self.pending = False
        if self.mode != "demo" and action in ("live", "file", "tick") and not self.pending:
            self.pending = True
            self.submit(False, self.path)


app = A.NSApplication.sharedApplication()
app.setActivationPolicy_(A.NSApplicationActivationPolicyRegular)
delegate = Room.new()
app.setDelegate_(delegate)
AppHelper.runEventLoop()
