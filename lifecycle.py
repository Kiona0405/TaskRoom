"""A Codex session owns one agent. Mutations share the question transaction."""
import json
import os
import time
import uuid
from datetime import datetime, timezone


def setup(db):
    db.execute("""CREATE TABLE IF NOT EXISTS agents(
        id TEXT PRIMARY KEY, pid INTEGER NOT NULL, history TEXT NOT NULL,
        pending TEXT UNIQUE)""")
    db.execute("""CREATE TABLE IF NOT EXISTS agent_panes(
        id TEXT PRIMARY KEY, pane TEXT NOT NULL, identity TEXT NOT NULL)""")


def set_pane(db, key, target):
    db.execute("DELETE FROM agent_panes WHERE id=?", (key,))
    if target:
        db.execute("INSERT INTO agent_panes VALUES (?,?,?)", (key, *target))


def load(db, key):
    row = db.execute("SELECT history,pending FROM agents WHERE id=?", (key,)).fetchone()
    if not row:
        raise ValueError("エージェントが未登録です")
    return json.loads(row[0]), row[1]


def save(db, key, history, event, pending=None):
    event["at"] = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
    db.execute("UPDATE agents SET history=?, pending=? WHERE id=?",
               (json.dumps((history + [event])[-50:], ensure_ascii=False), pending, key))
    return event


def text(value, limit):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f"1〜{limit}文字で入力してください")
    return value.strip()


def register(db, key, pid, name, rename=False, *, target=None):
    set_pane(db, key, target)
    name = text(name, 80)
    inserted = db.execute("INSERT OR IGNORE INTO agents VALUES (?,?,?,NULL)", (key, pid, "[]"))
    if inserted.rowcount:
        return save(db, key, [], dict(id=key, name=name, agent="Codex", taskId="idle",
                                      task="指示待ち", summary="依頼を待っています", state="idle"))
    db.execute("UPDATE agents SET pid=? WHERE id=?", (pid, key))
    history, pending = load(db, key)
    if rename and name != history[-1]["name"]:
        return save(db, key, history, dict(history[-1], name=name), pending)
    return history[-1]


def end_session(db, key, pid):
    # A resumed session can outlive its original Codex process.
    if db.execute("SELECT 1 FROM agents WHERE id=? AND pid=?", (key, pid)).fetchone():
        return leave(db, key)


def leave(db, key):
    set_pane(db, key, None)
    db.execute("DELETE FROM questions WHERE id=(SELECT pending FROM agents WHERE id=?)", (key,))
    db.execute("DELETE FROM agents WHERE id=?", (key,))
    return {"status": "offline"}


def update(db, key, state, summary, task=None, taskId=None, *, question=None, automatic=False):
    if state not in ("working", "waiting", "blocked", "done"):
        raise ValueError("状態を確認してください")
    history, pending = load(db, key)
    last = history[-1]
    if pending:
        raise ValueError("未回答の質問があります")
    if automatic and state == "done" and last["state"] != "working":
        return last
    event = dict(last, state=state, summary=text(summary, 1000))
    if taskId is not None:
        event["taskId"] = text(taskId, 100)
    elif last["state"] in ("idle", "done"):
        event["taskId"] = uuid.uuid4().hex
    if task is not None:
        event["task"] = text(task, 160)
    elif last["state"] == "idle":
        event["task"] = "Codex の作業"
    return save(db, key, history, event, question)


def resolve(db, question, option=None):
    row = db.execute("SELECT id,history FROM agents WHERE pending=?", (question,)).fetchone()
    if row:
        key, raw = row
        history = json.loads(raw)
        event = dict(history[-1], state="working" if option else "blocked",
                     summary="回答を受け取りました ・ " + option if option else "質問の期限が切れました")
        save(db, key, history, event)


def snapshot(db):
    events = []
    rows = db.execute("""SELECT a.id,a.pid,a.pending,q.expires FROM agents a
        LEFT JOIN questions q ON a.pending=q.id ORDER BY a.rowid""").fetchall()
    for key, pid, pending, expires in rows:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            leave(db, key)
            continue
        except PermissionError:
            pass
        if pending and (not expires or expires <= time.time()):
            resolve(db, pending)
        events.extend(load(db, key)[0])
    return events
