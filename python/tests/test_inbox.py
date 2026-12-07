"""InboxService — an agent's own Inbox thread.

Covers:
- `thread()` sends instance, ref, status and the optional subject / note
- absent optionals are omitted from the call
- the `inbox_agent_thread` result maps to `InboxThread`
"""
from __future__ import annotations

import json
from typing import Any

from konstera_sdk.inbox import InboxService, InboxThread


class RecordingMcp:
    def __init__(self, responses: list[str] | None = None):
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.responses = responses or []

    async def call_tool_for_result(self, tool: str, args: dict[str, Any]) -> str:
        self.calls.append((tool, args))
        return self.responses.pop(0) if self.responses else ""


class TestThread:
    async def test_inbox_thread_sends_ref_status_subject_note(self):
        mcp = RecordingMcp(
            responses=[json.dumps({"threadId": "t-1", "created": True, "noteId": "n-1"})]
        )
        svc = InboxService(mcp, "inst-1")  # type: ignore[arg-type]

        await svc.thread(ref="ticket-4411", status="open", subject="Reply", note="Working")

        tool, args = mcp.calls[0]
        assert tool == "inbox_agent_thread"
        assert args == {
            "instanceId": "inst-1",
            "threadRef": "ticket-4411",
            "status": "open",
            "subject": "Reply",
            "noteMd": "Working",
        }

    async def test_inbox_thread_omits_absent_optionals(self):
        mcp = RecordingMcp(
            responses=[json.dumps({"threadId": "t-1", "created": False, "noteId": None})]
        )
        svc = InboxService(mcp, "inst-1")  # type: ignore[arg-type]

        await svc.thread(ref="ticket-4411", status="closed")

        assert mcp.calls[0][1] == {
            "instanceId": "inst-1",
            "threadRef": "ticket-4411",
            "status": "closed",
        }

    async def test_inbox_thread_parses_result(self):
        mcp = RecordingMcp(
            responses=[json.dumps({"threadId": "t-1", "created": True, "noteId": "n-1"})]
        )
        svc = InboxService(mcp, "inst-1")  # type: ignore[arg-type]

        result = await svc.thread(ref="ticket-4411", status="open", note="Working")

        assert result == InboxThread(thread_id="t-1", created=True, note_id="n-1")

    async def test_inbox_thread_parses_result_without_note(self):
        mcp = RecordingMcp(
            responses=[json.dumps({"threadId": "t-1", "created": False, "noteId": None})]
        )
        svc = InboxService(mcp, "inst-1")  # type: ignore[arg-type]

        result = await svc.thread(ref="ticket-4411", status="closed")

        assert result.note_id is None
        assert result.created is False
