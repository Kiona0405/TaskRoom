---
name: task-room
description: Join or leave Task Room from the current Codex session, report status, or ask a single-choice question. Use for 「Task Room に入室」「ルームから退出」「Task Room で相談」. Skip for ordinary coding work on the Task Room app itself.
---

# Task Room

SessionStart registers automatically once the command hooks are trusted. This skill handles explicit commands after startup. Use this session's `taskroom` MCP tools. Keep the current Codex running. Never launch another Codex or edit the SQLite database.

- `$task-room` alone, 入室, join or a requested display name: call `register_agent` once. Omit `name` unless a name was requested. Confirm the returned name and state. Repeated registration keeps the same agent and history. Joining alone is not a completed task.
- 退出 or leave: call `unregister_agent` and stop reporting. Mention that pending questions and live history are removed. Do not terminate Codex.
- 状態 or status: call `get_status`. If offline, report that without joining.
- For work requested during participation, call `update_status` with state `working`, a short task title and summary. Use `blocked` with the reason if stuck, or `complete_task` with the result when done. Do not copy private prompts or secrets.
- For a requested choice, send `ask_choice` once with a question and 2–5 distinct options. Read `get_choice` with the same question_id and wait_seconds up to 30. Retry pending reads while the user wants to wait. Never interpret timeout as a choice. Report the selected option. Keep authorization for external actions separate.

If the tools are missing, explain that the session needs the Task Room MCP server. In the trusted TaskRoom repository reopen Codex after loading project config. For other repositories use the one-time `make install-skill` in TaskRoom and review the five command hooks with /hooks before starting a new session. Do not claim success without a tool result.
