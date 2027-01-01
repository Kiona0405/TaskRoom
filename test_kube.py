import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import choices
import kube
import kube_setup
from taskroom_mcp import Session

TARGET = dict(context="test", namespace="dev", pod="pod-1", container="worker")


class TestKube(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        env = patch.dict(os.environ, HOME=temp.name, TASK_ROOM_DB=str(self.root / "pod.db"))
        env.start()
        self.addCleanup(env.stop)
        self.path = self.root / "k8s.json"

    @patch("kube_setup.subprocess.run")
    def test_config(self, run):
        kube_setup.configure(TARGET, self.path)
        kube_setup.configure(TARGET, self.path)
        self.assertEqual(kube.load(self.path), [TARGET])
        self.assertEqual(run.call_args.args[0][:11],
                         ["kubectl","--context","test","-n","dev","exec","-i","pod-1","-c","worker","--"])
        self.assertNotIn("targets.json", json.loads(run.call_args.kwargs["input"]))
        kube_setup.configure(TARGET,self.path,remove=True)
        self.assertEqual(kube.load(self.path), [])
        self.assertEqual(run.call_count,2)

    def test_bad_data(self):
        with self.assertRaises(ValueError):
            kube.command(dict(TARGET,pod="--help"))
        with self.assertRaises(ValueError):
            kube.normalize(dict(agents=[],questions=[dict(options=["x"])]),"x","pod")
        self.path.write_text("{}")
        self.assertTrue(kube.Fleet(self.path).warning)

    def test_disconnect_clears_stale_data(self):
        pod = kube.Pod(TARGET, 0)
        pod.argv = [sys.executable, "-c", "import sys;sys.stdin.readline()"]
        pod.snapshot = ([dict(id="stale")], [], "")
        pod.start()
        try:
            for _ in range(100):
                if pod.snapshot[2]:
                    break
                time.sleep(.02)
            self.assertEqual(pod.snapshot[:2], ([], []))
            self.assertIn("再試行", pod.snapshot[2])
            pod.argv = [sys.executable, "-u", "pod_agent.py"]
            Session("back").register("worker")
            for _ in range(140):
                if pod.snapshot[0]:
                    break
                time.sleep(.05)
            self.assertEqual(pod.snapshot[0][0]["id"], "k8s:0:back")
        finally:
            pod.close()
            pod.join(timeout=3)

    def test_round_trip(self):
        remote = Session("same")
        remote.register("test")
        key = remote.ask("色",["赤","青"])["question_id"]
        pod = kube.Pod(TARGET,0)
        pod.argv = [sys.executable,"-u","pod_agent.py"]
        fleet = kube.Fleet(self.path)
        fleet.pods = [pod]
        pod.start()
        try:
            for _ in range(100):
                if pod.snapshot[1]:
                    break
                time.sleep(.03)
            agents,questions,status = fleet.merge([dict(id="same")],[])
            self.assertEqual([a["id"] for a in agents],["same","k8s:0:same","k8s:0:same"])
            self.assertIn("test/dev/pod-1/worker",status)
            self.assertEqual(agents[-1]["state"],"waiting")
            fleet.answer(questions[0]["id"],"青")
            self.assertEqual(choices.result(key)["choice"],"青")
            self.assertEqual(pod.snapshot[0][-1]["state"],"working")
            self.assertEqual(pod.snapshot[1],[])
            with self.assertRaises(ValueError):
                fleet.answer(questions[0]["id"],"赤")
        finally:
            fleet.close()
            pod.join(timeout=3)
        self.assertFalse(pod.is_alive())
