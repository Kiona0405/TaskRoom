import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import choices
from pathlib import Path
from taskroom_mcp import Session


class TestChoices(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        env = patch.dict(os.environ, TASK_ROOM_DB=temp.name + "/test.sqlite3")
        env.start()
        self.addCleanup(env.stop)

    @patch("taskroom_mcp.current_pane", return_value=("%7", "20-21"))
    def test_pane_lifecycle(self, pane):
        session = Session("local")
        session.register()
        with choices.database() as db:
            self.assertEqual(db.execute("SELECT * FROM agent_panes").fetchall(),
                             [("local", "%7", "20-21")])
        session.leave()
        with choices.database() as db:
            self.assertIsNone(db.execute("SELECT * FROM agent_panes").fetchone())

    def test_stdio(self):
        with subprocess.Popen([sys.executable, "taskroom_mcp.py"], text=True,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE) as server:
            def send(method, **params):
                params["_meta"] = {"threadId": "first"}
                server.stdin.write(json.dumps(dict(jsonrpc="2.0", id=1, method=method, params=params))+"\n")
                server.stdin.flush()

            def read():
                return json.loads(server.stdout.readline())["result"]

            def value():
                return json.loads(read()["content"][0]["text"])

            try:
                send("initialize", protocolVersion="2025-06-18")
                self.assertIn("tools", read()["capabilities"])
                server.stdin.write('{"jsonrpc":"2.0","method":"notifications/initialized"}\n')
                send("tools/list")
                self.assertEqual([t["name"] for t in read()["tools"]], ["ask_choice", "get_choice",
                                  "register_agent", "get_status", "update_status", "complete_task", "unregister_agent"])
                self.assertEqual(choices.agents(), [])
                send("tools/call", name="register_agent", arguments={"name": "backend"})
                self.assertEqual(value()["name"], "backend")
                send("tools/call", name="update_status", arguments=dict(
                    task="色を選択", summary="準備中", state="working"))
                task_id = value()["taskId"]
                send("tools/call", name="ask_choice", arguments=dict(
                    name="backend", question="色は？", options=["赤", "青"]))
                key = value()["question_id"]
                self.assertEqual(choices.agents()[-1]["state"], "waiting")
                self.assertEqual(choices.pending()[0]["id"], key)
                send("tools/call", name="get_choice", arguments=dict(question_id=key))
                self.assertEqual(value()["status"], "pending")
                send("tools/call", name="get_choice", arguments=dict(question_id=key, wait_seconds=3))
                choices.answer(key, "青")
                self.assertEqual(value(), {"status":"answered", "choice":"青"})
                self.assertEqual(choices.pending(), [])
                send("tools/call", name="get_status")
                state = value()
                self.assertEqual((state["state"], state["taskId"]), ("working", task_id))
                send("tools/call", name="complete_task", arguments={"summary": "完了"})
                self.assertEqual(value()["state"], "done")
                send("tools/call", name="unregister_agent")
                self.assertEqual(value()["status"], "offline")
                self.assertEqual(choices.agents(), [])
                send("tools/call", name="register_agent")
                self.assertEqual(value()["state"], "idle")
                with self.assertRaises(ValueError):
                    choices.answer(key, "赤")
            finally:
                server.stdin.close()

        self.assertEqual(choices.agents()[-1]["id"], "first")

    def test_hooks(self):
        session = Session()
        hooks = json.loads(Path(".codex/hooks.json").read_text())["hooks"]
        env = dict(os.environ, TASKROOM_NAME="test")
        for event, state in [("SessionStart", "idle"), ("UserPromptSubmit", "working"), ("Interrupt", "blocked"),
                             ("Stop", "blocked"), ("UserPromptSubmit", "working"), ("Stop", "done")]:
            command = hooks[event][0]["hooks"][0]["command"]
            subprocess.run(["/bin/sh", "-c", command], env=env, check=True, text=True,
                           input=json.dumps({"hook_event_name": event, "prompt": "private", "session_id": session.key}))
            self.assertEqual(session.status()["state"], state)
        self.assertNotIn("private", str(choices.agents()))
        self.assertEqual(choices.agents()[-1]["state"], "done")
        subprocess.run(["/bin/sh","-c",hooks["SessionEnd"][0]["hooks"][0]["command"]],
                       env=env, check=True, text=True,
                       input=json.dumps(dict(hook_event_name="SessionEnd", session_id=session.key)))
        self.assertEqual(choices.agents(), [])

    def test_reconnect(self):
        import codex_hook
        from taskroom_mcp import dispatch
        key = "thread-one"
        codex_hook.report("SessionStart", key, os.getpid())
        codex_hook.report("UserPromptSubmit", key, os.getpid())
        msg = dict(method="initialize", params={"protocolVersion":"2025-06-18"})
        dispatch(msg)
        dispatch(msg)
        before = choices.agents()
        self.assertEqual(len(before), 2)
        status = dict(method="tools/call", params={"name":"get_status", "_meta":{"threadId": key}})
        self.assertEqual(json.loads(dispatch(status)["content"][0]["text"]), before[-1])
        self.assertEqual(choices.agents(), before)
        status["params"]["_meta"] = {}
        self.assertTrue(dispatch(status)["isError"])
        codex_hook.report("SessionEnd", key, os.getpid()+1)
        self.assertEqual(choices.agents(), before)

    def test_parallel_and_exit(self):
        a, b = Session(), Session()
        a.register("same")
        b.register("same")
        key = a.ask("選択", ["a", "b"])["question_id"]
        b.ask("別件", ["red", "blue"])
        with self.assertRaises(ValueError):
            b.ask("重複", ["c", "d"])
        choices.answer(key, "a")
        self.assertEqual(a.status()["state"], "working")
        self.assertEqual(b.status()["state"], "waiting")
        b.leave()
        self.assertEqual(choices.pending(), [])
        with patch("lifecycle.os.kill", side_effect=ProcessLookupError):
            self.assertEqual(choices.agents(), [])

    def test_validation_and_expiry(self):
        with self.assertRaises(ValueError):
            choices.ask("test", "色", ["赤", " 赤 "])
        key = choices.ask("test", "色", ["赤", "青"])["question_id"]
        with self.assertRaises(ValueError):
            choices.answer(key, "緑")
        with patch("choices.time.time", return_value=10**11):
            self.assertEqual(choices.pending(), [])
            self.assertEqual(choices.result(key)["status"], "expired_or_unknown")
            with self.assertRaises(ValueError):
                choices.answer(key, "赤")
