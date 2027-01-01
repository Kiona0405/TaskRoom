"""Local, single-use questions shared by the Mac app and Codex."""
import json
import lifecycle
import os
import sqlite3
import time
import uuid
from contextlib import closing, contextmanager
from pathlib import Path

DEFAULT = Path.home() / "Library/Application Support/Task Room/choices.sqlite3"


@contextmanager
def database():
    path = Path(os.getenv("TASK_ROOM_DB", DEFAULT))
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with closing(sqlite3.connect(path, timeout=1)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS questions(
            id TEXT PRIMARY KEY, name TEXT, question TEXT, options TEXT,
            expires REAL, answer TEXT)""")
        lifecycle.setup(db)
        yield db


def ask(name, question, options, *, owner=None):
    if not isinstance(options, list) or not 2 <= len(options) <= 5:
        raise ValueError("選択肢は2〜5件です")
    for value, limit in [(name, 80), (question, 500), *((x, 120) for x in options)]:
        if not isinstance(value, str) or not value.strip() or len(value) > limit:
            raise ValueError("名前は80字、質問は500字、選択肢は120字以内で入力してください")
    options = [x.strip() for x in options]
    if len(set(options)) != len(options):
        raise ValueError("選択肢が重複しています")
    key = uuid.uuid4().hex
    with database() as db:
        if owner:
            db.execute("BEGIN IMMEDIATE")
            name = lifecycle.load(db, owner)[0][-1]["name"]
            lifecycle.update(db, owner, "waiting", question, question=key)
        db.execute("DELETE FROM questions WHERE expires < ?", (time.time(),))
        db.execute("INSERT INTO questions VALUES (?,?,?,?,?,NULL)",
                   (key, name, question, json.dumps(options), time.time() + 3600))
    return {"question_id": key, "status": "pending"}


def pending():
    with database() as db:
        rows = db.execute("""SELECT id,name,question,options FROM questions
            WHERE answer IS NULL AND expires > ? ORDER BY rowid LIMIT 20""", (time.time(),))
        return [dict(id=k, name=n, question=q, options=json.loads(o)) for k,n,q,o in rows]


def answer(key, option):
    with database() as db:
        row = db.execute("SELECT options FROM questions WHERE id=?", (key,)).fetchone()
        if not row or option not in json.loads(row[0]):
            raise ValueError("選択肢を確認してください")
        changed = db.execute("""UPDATE questions SET answer=?
            WHERE id=? AND answer IS NULL AND expires > ?""", (option, key, time.time()))
        if not changed.rowcount:
            raise ValueError("回答済み、または期限切れです")
        lifecycle.resolve(db, key, option)


def result(question_id, wait_seconds=0):
    if not isinstance(question_id, str) or type(wait_seconds) is not int or not 0 <= wait_seconds <= 30:
        raise ValueError("質問IDと待ち時間（0〜30秒）を確認してください")
    end = time.monotonic() + wait_seconds
    with database() as db:
        while True:
            row = db.execute("SELECT answer FROM questions WHERE id=? AND expires>?",
                             (question_id, time.time())).fetchone()
            if not row:
                return {"status": "expired_or_unknown"}
            if row[0] is not None:
                return {"status": "answered", "choice": row[0]}
            if time.monotonic() >= end:
                return {"status": "pending", "question_id": question_id}
            time.sleep(0.25)


def agents():
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        return lifecycle.snapshot(db)


def change(fn, *args, **kwargs):
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        return fn(db, *args, **kwargs)
