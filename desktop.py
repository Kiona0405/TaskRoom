# coding: utf-8
"""Task Room for macOS. Optional outbound kubectl streams."""
import json
import os
import sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

import AppKit as A
import WebKit as W
import objc
from PyObjCTools import AppHelper

HERE = Path(__file__).resolve().parent
SETTINGS = Path.home() / "TaskRoom" if getattr(sys, "frozen", False) else HERE
sys.path.insert(0, str(HERE))
import room
import choices
import kube

os.environ["PATH"] = "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
for key in ("TMUX", "TMUX_PANE"):
    os.environ.pop(key, None)


def jump_agent(key):
    with choices.database() as db:
        row = db.execute("SELECT pane,identity FROM agent_panes WHERE id=?", (key,)).fetchone()
    if not row:
        raise ValueError("tmux の移動先が未登録です")
    room.jump({"local": {"pane": row[0], "identity": row[1]}})


def snapshot(path):
    with path.open("rb") as f:
        raw = f.read(5000001)
    if len(raw) > 5000000:
        raise ValueError("記録は 5 MB 以内にしてください")
    config = SETTINGS / "targets.json"
    targets = json.loads(config.read_text(encoding="utf-8")) if config.exists() else {}
    if not isinstance(targets, dict):
        raise ValueError("targets.json の形式を確認してください")
    return {"log": raw.decode(), "title": path.name}, targets


class Room(A.NSObject, protocols=[objc.protocolNamed("WKScriptMessageHandler")]):
    def applicationDidFinishLaunching_(self, note):
        self.fleet = kube.Fleet()
        self.pool = ThreadPoolExecutor(max_workers=2)
        self.generation = 0
        self.targets = {}
        self.busy = False
        self.pending = False
        self.path = None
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

    def applicationWillTerminate_(self, note):
        self.fleet.close()

    def applicationShouldTerminateAfterLastWindowClosed_(self, app):
        return True

    @objc.python_method
    def send(self, data):
        self.web.evaluateJavaScript_completionHandler_("receiveRoom(" + json.dumps(data) + ")", None)

    @objc.python_method
    def check_startup(self):
        self.web.evaluateJavaScript_completionHandler_(
            """(() => {
              const result = [document.querySelectorAll('.person').length,
               document.querySelector('#mode').textContent,
               document.querySelector('#next').hidden]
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
        action = snapshot
        if focus:
            action = jump_agent if self.path is None else room.jump
        job = self.pool.submit(action, arg)
        job.add_done_callback(lambda f: AppHelper.callAfter(self.finish, generation, f, focus))

    @objc.python_method
    def refresh_choices(self, body):
        if getattr(self, "reading_choices", False) and body is None:
            return

        def read():
            if body:
                if body[0].startswith("k8s:"):
                    self.fleet.answer(*body)
                else:
                    choices.answer(*body)
            with choices.database() as db:
                ids = [row[0] for row in db.execute("SELECT id FROM agent_panes")]
            return self.fleet.merge(choices.agents(), choices.pending()), ids

        self.reading_choices = True
        self.pool.submit(read).add_done_callback(
            lambda f: AppHelper.callAfter(self.show_choices, f, body))

    @objc.python_method
    def show_choices(self, future, body):
        self.reading_choices = False
        try:
            (agents, questions, pods), ids = future.result()
            data = {"questions": questions, "agents": agents, "pods": pods, "liveTargets": ids}
            if body:
                data["notice"] = "回答を保存しました"
        except Exception as exc:
            data = {"notice": str(exc) if isinstance(exc, ValueError) else "質問の読み書きに失敗しました"}
        self.web.evaluateJavaScript_completionHandler_(
            "showQuestions(" + json.dumps(data) + ")", None)

    def userContentController_didReceiveScriptMessage_(self, controller, msg):
        if not msg.frameInfo().isMainFrame():
            return
        body = msg.body()
        action = body.get("action")
        if action == "ready" and os.getenv("TASK_ROOM_TEST"):
            self.check_startup()
            return
        if action in ("ready", "tick", "answer"):
            if action == "answer":
                self.refresh_choices((str(body.get("id")), str(body.get("option"))))
                return
            self.refresh_choices(None)
        if action == "focus":
            key = body.get("id")
            target = key if self.path is None else self.targets.get(key)
            if target and not self.busy:
                self.busy = True
                self.submit(True, target)
            else:
                self.send({"focus": "移動先を確認してください"})
            return
        if action in ("file", "close"):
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
            self.generation += 1
            self.targets = {}
            self.pending = False
        if self.path is not None and action in ("file", "tick") and not self.pending:
            self.pending = True
            self.submit(False, self.path)


app = A.NSApplication.sharedApplication()
app.setActivationPolicy_(A.NSApplicationActivationPolicyRegular)
delegate = Room.new()
app.setDelegate_(delegate)
AppHelper.runEventLoop()
