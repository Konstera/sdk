using System.Text.Json;
using Konstera.Sdk;
using Konstera.Sdk.Internal;
using Konstera.Sdk.Services;
using Xunit;

namespace Konstera.Sdk.Tests;

/// <summary>
/// Direct-run tests for InboxService. No kernel is reachable here, so the
/// kernel-required path and the result shape are exercised.
/// Known gap: the argument shape (instanceId, threadRef, status, subject and
/// noteMd only when given) is not asserted here. KernelMcpClient is a concrete
/// class with no seam, so no recording fake can be injected without changing
/// production code. The shape is covered by python/tests/test_inbox.py.
/// The result parser uses default Web options because the SDK's Json.Options is
/// internal and not visible to this test assembly.
/// </summary>
public sealed class InboxTests
{
    private static AgentContext BuildCtx() =>
        AgentContext.FromEnv(new KernelMcpClient(url: null));

    [Fact]
    public async Task Thread_Requires_Kernel()
    {
        var ex = await Assert.ThrowsAsync<InvalidOperationException>(
            () => BuildCtx().Inbox.ThreadAsync("ticket-4411", "open", noteMd: "Working"));
        Assert.Contains("KONSTERA_KERNEL_MCP_URL", ex.Message);
    }

    [Fact]
    public void Thread_Result_Parses_With_And_Without_Note()
    {
        var withNote = JsonSerializer.Deserialize<InboxThread>(
            """{"threadId":"t-1","created":true,"noteId":"n-1"}""",
            new JsonSerializerOptions(JsonSerializerDefaults.Web))!;
        Assert.Equal("t-1", withNote.ThreadId);
        Assert.True(withNote.Created);
        Assert.Equal("n-1", withNote.NoteId);

        var withoutNote = JsonSerializer.Deserialize<InboxThread>(
            """{"threadId":"t-1","created":false,"noteId":null}""",
            new JsonSerializerOptions(JsonSerializerDefaults.Web))!;
        Assert.False(withoutNote.Created);
        Assert.Null(withoutNote.NoteId);
    }
}
