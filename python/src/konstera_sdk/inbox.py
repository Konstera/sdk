"""InboxService — an agent's own thread in the tenant Inbox.

An agent opens a thread for a piece of work it is doing (for example, one
ticket), posts progress notes to it, and closes it when the work is done.
The thread is keyed by (calling agent, `ref`), so calling `thread()` again
with the same `ref` updates the same thread instead of opening a new one.
An approval whose `detail.source_ref.ticket_id` equals the same `ref` joins
that thread too.

The service touches only the caller's own threads. It cannot read or change
threads opened by other agents or by people.

Typical agent flow (working → done):
    # Start of the work: open the thread and post a first note
    await ctx.inbox.thread(
        ref="ticket-4411",
        status="open",
        subject="Reply to ticket 4411",
        note="Working: drafting a reply from the order history.",
    )
    # ... the work runs ...
    # End of the work: post the result and close the thread
    await ctx.inbox.thread(
        ref="ticket-4411",
        status="closed",
        note="Done: reply sent to the customer.",
    )
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Literal

from ._mcp import KernelMcpClient

ThreadStatus = Literal["open", "closed"]


@dataclass(slots=True, frozen=True)
class InboxThread:
    """Result of `InboxService.thread()`."""

    thread_id: str
    """UUID of the agent's thread in the Inbox."""
    created: bool
    """True if this call opened the thread, False if it updated an existing one."""
    note_id: str | None
    """UUID of the note added by this call, or None if no `note` was given."""


class InboxService:
    """Agent-owned Inbox threads. Every call is scoped to this agent instance."""

    def __init__(self, mcp: KernelMcpClient, instance_id: str):
        self._mcp = mcp
        self._instance = instance_id

    async def thread(
        self,
        *,
        ref: str,
        status: ThreadStatus,
        subject: str | None = None,
        note: str | None = None,
    ) -> InboxThread:
        """Open or update this agent's Inbox thread for `ref`.

        Args:
            ref: Stable key for the work this thread tracks, such as a ticket
                id. 1-200 characters. The same `ref` always maps to the same
                thread for this agent.
            status: `"open"` while the work is in progress, `"closed"` when it
                is finished. While the thread waits on a reviewer (a pending
                approval draft), `status` is ignored and the note is still
                added; withdraw the approval first (`ctx.human.withdraw`) to
                close the thread.
            subject: Thread title shown in the Inbox. Used when the thread is
                created; optional on later calls.
            note: Markdown note added to the thread, up to 4000 characters.
                Use it for progress ("Working: ...") and outcomes ("Done: ...").

        Returns:
            `InboxThread` with the thread id, whether this call created it, and
            the id of the note it added (None when no `note` was given).

        Example:
            >>> # Working → done: open with a note, then close the thread
            >>> await ctx.inbox.thread(
            ...     ref="ticket-4411",
            ...     status="open",
            ...     subject="Reply to ticket 4411",
            ...     note="Working: drafting a reply from the order history.",
            ... )
            >>> result = await ctx.inbox.thread(
            ...     ref="ticket-4411",
            ...     status="closed",
            ...     note="Done: reply sent to the customer.",
            ... )
            >>> result.created
            False
        """
        args: dict[str, Any] = {
            "instanceId": self._instance,
            "threadRef": ref,
            "status": status,
        }
        if subject is not None:
            args["subject"] = subject
        if note is not None:
            args["noteMd"] = note

        raw = await self._mcp.call_tool_for_result("inbox_agent_thread", args)
        d = json.loads(raw) if raw else {}
        note_id = d.get("noteId")
        return InboxThread(
            thread_id=str(d.get("threadId", "")),
            created=bool(d.get("created", False)),
            note_id=str(note_id) if note_id is not None else None,
        )
