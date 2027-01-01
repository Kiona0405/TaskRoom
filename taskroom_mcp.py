"""Minimal MCP stdio transport. Only the local Mac UI can submit an answer."""
import json
import os
import uuid
import lifecycle
import sqlite3
import sys
from launch_codex import current_pane, display_name

import choices

TOOLS = [
    dict(name="ask_choice",
         description="Ask the user one single-choice question in Task Room. Then call get_choice with the returned question_id. Do not repeat pending questions.",
         inputSchema=dict(type="object", additionalProperties=False,
                          required=["name", "question", "options"], properties={
                              "name": dict(type="string", description="Agent name or tmux session name", maxLength=80),
                              "question": dict(type="string", maxLength=500),
                              "options": dict(type="array", minItems=2, maxItems=5, uniqueItems=True,
                                              items=dict(type="string", maxLength=120))})),
    dict(name="get_choice",
         description="Read a Task Room answer. Use wait_seconds=30 to wait. Pending is never consent. Questions expire after one hour.",
         inputSchema=dict(type="object", additionalProperties=False, required=["question_id"],
                          properties={"question_id": dict(type="string"),
                                      "wait_seconds": dict(type="integer", minimum=0, maximum=30, default=0)}))
]
def tool(name, description, fields=None, required=()):
    return dict(name=name, description=description,
                inputSchema=dict(type="object", properties=fields or {},
                                 required=list(required), additionalProperties=False))


TOOLS += [
    tool("register_agent", "Join Task Room or change this agent's display name.",
         {"name": {"type": "string", "maxLength": 80}}),
    tool("get_status", "Read this agent's current Task Room report."),
    tool("update_status", "Report a concise task title and progress. Use blocked when unable to proceed.",
         {"state": {"enum": ["working", "waiting", "blocked", "done"], "type": "string"},
          "task": {"type": "string", "maxLength": 160},
          "taskId": {"type": "string", "maxLength": 100},
          "summary": {"type": "string", "maxLength": 1000}}, ["state", "summary"]),
    tool("complete_task", "Mark the current task done and report its result.",
         {"summary": {"type": "string", "maxLength": 1000}}, ["summary"]),
    tool("unregister_agent", "Leave Task Room only when explicitly requested. Exit is automatic."),
]
TOOLS[0]["inputSchema"]["required"] = ["question", "options"]
TOOLS[0]["inputSchema"]["properties"].pop("name")


class Session:
    def __init__(self, key=None, pid=None, name=None):
        self.key = key or uuid.uuid4().hex
        self.pid = int(pid or os.getpid())
        self.name = name or f"Codex · {self.pid}"

    def register(self, name=None):
        report = choices.change(lifecycle.register, self.key, self.pid,
                                self.name if name is None else name, name is not None, target=current_pane())
        return report

    def status(self):
        with choices.database() as db:
            return lifecycle.load(db, self.key)[0][-1]

    def ask(self, question, options, name=None):
        return choices.ask(self.status()["name"], question, options, owner=self.key)

    def update(self, state, summary, task=None, taskId=None):
        return choices.change(lifecycle.update, self.key, state, summary, task, taskId)

    def complete(self, summary):
        return self.update("done", summary)

    def leave(self):
        return choices.change(lifecycle.leave, self.key)


def call_tool(params):
    key = (params.get("_meta") or {}).get("threadId")
    if not isinstance(key, str) or not key.strip():
        raise ValueError("Codex の threadId を確認できません。")
    owner = os.getppid()
    session = Session(key, owner)
    if params["name"] == "register_agent":
        session.name = display_name(owner)[:80]
    handlers = dict(ask_choice=session.ask, get_choice=choices.result,
                    register_agent=session.register, get_status=session.status,
                    update_status=session.update, complete_task=session.complete,
                    unregister_agent=session.leave)
    return handlers[params["name"]](**params.get("arguments", {}))


def dispatch(message):
    method = message.get("method")
    if method == "initialize":
        version = message["params"]["protocolVersion"]
        versions = ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25")
        return dict(protocolVersion=version if version in versions else versions[-1],
                    instructions="Hooks handle entry, exit and turn changes. Use update_status for task details and complete_task for results. Register manually only on request. Use ask_choice for simple decisions and get_choice for the response.",
                    capabilities={"tools": {}}, serverInfo=dict(name="taskroom", version="0.1.0"))
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": TOOLS}
    if method == "tools/call":
        params = message["params"]
        try:
            data = call_tool(params)
            text = json.dumps(data, ensure_ascii=False)
            failed = False
        except (ValueError, TypeError, sqlite3.Error, OSError) as exc:
            text, failed = str(exc), True
        return dict(content=[dict(type="text", text=text)], isError=failed)
    raise NotImplementedError


def main():
    for line in sys.stdin:
        response = {"jsonrpc": "2.0", "id": None}
        try:
            msg = json.loads(line)
            if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
                response["error"] = dict(code=-32600, message="Invalid request")
            elif "id" not in msg:
                continue
            else:
                response["id"] = msg["id"]
                response["result"] = dispatch(msg)
        except json.JSONDecodeError:
            response["error"] = dict(code=-32700, message="Parse error")
        except NotImplementedError:
            response["error"] = dict(code=-32601, message="Method not found")
        except (KeyError, TypeError):
            response["error"] = dict(code=-32602, message="Invalid params")
        print(json.dumps(response), flush=True)


if __name__ == "__main__":
    main()
