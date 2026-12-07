using System.Text.Json;
using System.Text.Json.Serialization;
using Konstera.Sdk.Internal;

namespace Konstera.Sdk.Services;

/// <summary>Result of <see cref="InboxService.ThreadAsync"/>.</summary>
public sealed record InboxThread(
    [property: JsonPropertyName("threadId")] string ThreadId,
    [property: JsonPropertyName("created")]  bool Created,
    [property: JsonPropertyName("noteId")]   string? NoteId);

/// <summary>
/// An agent's own Inbox thread. Threads are keyed by (calling agent, threadRef):
/// calling again with the same ref updates the same thread. Every call is scoped
/// to this agent instance; threads opened by other agents or people are out of reach.
/// </summary>
/// <example>
/// Working → done: open with a note, then close the thread.
/// <code>
/// await ctx.Inbox.ThreadAsync("ticket-4411", "open",
///     subject: "Reply to ticket 4411",
///     noteMd: "Working: drafting a reply from the order history.");
/// await ctx.Inbox.ThreadAsync("ticket-4411", "closed",
///     noteMd: "Done: reply sent to the customer.");
/// </code>
/// </example>
public sealed class InboxService
{
    private readonly KernelMcpClient _mcp;
    private readonly string _instanceId;

    public InboxService(KernelMcpClient mcp, string instanceId)
    {
        _mcp = mcp;
        _instanceId = instanceId;
    }

    /// <summary>
    /// Open or update this agent's Inbox thread for <paramref name="threadRef"/>.
    /// </summary>
    /// <param name="threadRef">Stable key for the tracked work, 1-200 characters.</param>
    /// <param name="status">"open" while the work is in progress, "closed" when finished. While the
    /// thread waits on a reviewer (a pending approval draft), the status is ignored and the note is
    /// still added; withdraw the approval first (<see cref="HumanService.WithdrawAsync"/>) to close the thread.</param>
    /// <param name="subject">Thread title; used when the thread is created.</param>
    /// <param name="noteMd">Markdown note added to the thread, up to 4000 characters.</param>
    public async Task<InboxThread> ThreadAsync(
        string threadRef,
        string status,
        string? subject = null,
        string? noteMd = null,
        CancellationToken ct = default)
    {
        var args = new Dictionary<string, object?>
        {
            ["instanceId"] = _instanceId,
            ["threadRef"]  = threadRef,
            ["status"]     = status,
        };
        if (subject is not null) args["subject"] = subject;
        if (noteMd is not null)  args["noteMd"]  = noteMd;

        var raw = await _mcp.CallToolForResultAsync("inbox_agent_thread", args, ct);
        return JsonSerializer.Deserialize<InboxThread>(raw ?? "{}", Json.Options)!;
    }
}
