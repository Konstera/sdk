"""CapabilityService — agent-facing view of the ADR-013 capability layer.

Three operations mirror the kernel MCP tools:

  await ctx.capability.available(name) -> bool
  await ctx.capability.call(name, **args) -> Any  (canonical shape)
  await ctx.capability.bindings(name) -> list[dict]  (bound connections)

When a capability is bound to several connections (two runners, two
mailboxes), `call(name, via_connection="alias", **args)` sends the call to
that one connection instead of the default binding.

Purpose-first indirection over connectors. The agent asks for a canonical
capability (`orders.lookup_by_email`, `tickets.reply`, `knowledge.search`,
`email.send`) — the operator, in the portal, has bound each to a specific
connection at install time.

The agent's code stays vendor-agnostic:

    if await ctx.capability.available("orders.lookup_by_email"):
        orders = await ctx.capability.call("orders.lookup_by_email", email=email)
        # orders is always the canonical shape, no matter what backs it

For optional capabilities (some installs won't bind them), always call
`available()` first — otherwise `call()` raises CapabilityUnbound.
"""
from __future__ import annotations

import json
from typing import Any

from ._invocation_context import current_invocation_id
from ._mcp import KernelMcpClient


class CapabilityError(RuntimeError):
    """Base for capability-related errors surfaced from the kernel."""


class CapabilityUnbound(CapabilityError):
    """The agent has no binding for this capability in the current install.

    Routine — the agent should have checked `available()` first for optional
    capabilities. Not raised for required capabilities because the platform
    blocks agent enable until they're bound (per ADR-013 §Decision).
    """


class CapabilityUpstreamFailed(CapabilityError):
    """The connector or REST recipe backing this capability threw."""


class CapabilityService:
    def __init__(self, mcp: KernelMcpClient, instance_id: str):
        self._mcp = mcp
        self._instance = instance_id

    async def available(self, name: str) -> bool:
        """Check whether a capability is bound for this agent instance.

        Cheap — single DB hit. Use before calling optional capabilities to
        avoid `CapabilityUnbound` exceptions. Required capabilities don't
        need this check (the platform blocks agent enable until they're bound).

        Args:
            name: The canonical capability name (e.g. `"orders.lookup_by_email"`).

        Returns:
            `True` if the operator has bound this capability to a connection,
            `False` otherwise. Fails closed on malformed responses.

        Example:
            >>> if await ctx.capability.available("orders.lookup_by_email"):
            ...     orders = await ctx.capability.call(
            ...         "orders.lookup_by_email", email="customer@example.com"
            ...     )
        """
        raw = await self._mcp.call_tool_for_result(
            "capability_available",
            {"callerInstanceId": self._instance, "name": name},
        )
        try:
            parsed = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            return False
        return bool(parsed.get("available", False))

    async def bindings(self, name: str) -> list[dict[str, Any]]:
        """List the connections a capability is bound to on this agent.

        In default-binding order (the first is the one `call()` uses when
        `via_connection` is not given). Names only, never config or
        credentials. Empty when unbound.

        Args:
            name: The canonical capability name (e.g. `"runner.jobs.start"`).

        Returns:
            A list of `{"connection": alias, "connectorType": str,
            "usable": bool}`. `usable` is False when the connection is bound
            but can't serve the capability. Fails closed (empty list) on
            malformed responses.

        Example:
            >>> runners = await ctx.capability.bindings("runner.jobs.start")
            >>> alias = runners[1]["connection"]
            >>> await ctx.capability.call(
            ...     "runner.jobs.start", via_connection=alias, repo="web"
            ... )
        """
        raw = await self._mcp.call_tool_for_result(
            "capability_bindings",
            {"callerInstanceId": self._instance, "name": name},
        )
        try:
            parsed = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            return []
        items = parsed.get("bindings") if isinstance(parsed, dict) else None
        if not isinstance(items, list):
            return []
        return [b for b in items if isinstance(b, dict)]

    async def call(
        self, name: str, /, *, via_connection: str | None = None, **args: Any
    ) -> Any:
        """Invoke a capability by canonical name.

        `name` is positional-only so a capability can take an argument called
        `name` itself (e.g. `db.object.definition`, `db.proc.stats`):

            await ctx.capability.call("db.proc.stats", name="dbo.procX")

        `via_connection` picks ONE of the connections the capability is bound
        to, by alias, instead of the default binding (the first one, or a
        fan-out across all of them for list reads). It is sent to the kernel
        as `connection`, never inside the capability's args. The kernel
        refuses an alias the capability is not bound to on this agent
        (`CapabilityUnbound`). List the aliases with `bindings()`.

        Args are the canonical arg shape per the capability catalogue. Response
        is always the canonical response shape regardless of which connector
        (Shopify, BigCommerce, custom REST, etc.) backs the capability.

        Args:
            name: Canonical capability name (positional-only).
            via_connection: Optional alias of one bound connection to send
                the call to. `None` (default) keeps the default routing.
            **args: Capability-specific keyword arguments. Shape documented
                per capability in the catalogue.

        Returns:
            The canonical response payload — typically a dict, sometimes a
            list. Shape documented per capability. `None` when the kernel
            returned an empty response.

        Raises:
            CapabilityUnbound: No binding for this capability on this agent
                instance (or, with `via_connection`, none on that
                connection). Expected for optional capabilities — guard with
                `available()` first.
            CapabilityUpstreamFailed: The connector or REST recipe backing
                this capability threw, or returned a response that didn't
                match the canonical schema.
            CapabilityError: Other capability-layer failures (base type —
                both of the above subclass it).

        Example:
            >>> try:
            ...     orders = await ctx.capability.call(
            ...         "orders.lookup_by_email",
            ...         email="customer@example.com",
            ...         limit=10,
            ...     )
            ... except CapabilityUnbound:
            ...     await ctx.log.info("no order source bound; skipping")
            ...     orders = []
            ... except CapabilityUpstreamFailed as e:
            ...     await ctx.log.warn("order lookup failed", error=str(e))
            ...     orders = []
        """
        params: dict[str, Any] = {
            "callerInstanceId": self._instance,
            "name": name,
            "argsJson": json.dumps(args, default=str),
        }
        if via_connection:
            params["connection"] = via_connection
        # The invocation this call belongs to. The kernel uses it only to let a
        # human-authored call (a ticket reply after a reviewer approved it) act
        # for that reviewer, after checking it against its own records.
        invocation_id = current_invocation_id()
        if invocation_id:
            params["invocationId"] = invocation_id
        try:
            raw = await self._mcp.call_tool_for_result("capability_call", params)
        except Exception as e:
            # Kernel surfaces CapabilityError sub-codes as
            # "[Unbound] Agent has no binding..." etc — parse the prefix.
            msg = str(e)
            if "[Unbound]" in msg:
                raise CapabilityUnbound(msg) from e
            if "[UpstreamFailed]" in msg or "[ResponseShapeInvalid]" in msg:
                raise CapabilityUpstreamFailed(msg) from e
            raise CapabilityError(msg) from e

        if not raw:
            return None
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return raw
