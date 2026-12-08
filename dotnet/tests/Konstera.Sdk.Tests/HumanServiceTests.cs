using Konstera.Sdk;
using Konstera.Sdk.Internal;
using Konstera.Sdk.Services;
using Xunit;

namespace Konstera.Sdk.Tests;

/// <summary>
/// Direct-run tests for the HumanService additions (expiry and withdraw).
/// No kernel is reachable here, so the range check and the kernel-required
/// path are what can be exercised.
/// Known gap: the argument shape (expiresInHours only when given, reason only
/// when given) is not asserted here. KernelMcpClient is a concrete class with no
/// seam, and the Konstera.Sdk Json options are internal with no
/// InternalsVisibleTo. The shape is covered by python/tests/test_human.py.
/// </summary>
public sealed class HumanServiceTests
{
    private static AgentContext BuildCtx() =>
        AgentContext.FromEnv(new KernelMcpClient(url: null));

    [Theory]
    [InlineData(0)]
    [InlineData(337)]
    public async Task Request_Rejects_ExpiresInHours_Out_Of_Range(int hours)
    {
        await Assert.ThrowsAsync<ArgumentOutOfRangeException>(
            () => BuildCtx().Human.RequestAsync(new HumanRequestOptions(
                Kind: "test", Tier: "T1", Summary: "nope", ExpiresInHours: hours)));
    }

    [Fact]
    public async Task Request_Accepts_ExpiresInHours_In_Range_Then_Requires_Kernel()
    {
        var ex = await Assert.ThrowsAsync<InvalidOperationException>(
            () => BuildCtx().Human.RequestAsync(new HumanRequestOptions(
                Kind: "test", Tier: "T1", Summary: "nope", ExpiresInHours: 336)));
        Assert.Contains("KONSTERA_KERNEL_MCP_URL", ex.Message);
    }

    [Fact]
    public async Task Withdraw_Requires_Kernel()
    {
        var ex = await Assert.ThrowsAsync<InvalidOperationException>(
            () => BuildCtx().Human.WithdrawAsync("appr-1", reason: "superseded"));
        Assert.Contains("KONSTERA_KERNEL_MCP_URL", ex.Message);
    }

    [Fact]
    public void Withdrawn_Is_Resolved()
    {
        var decision = new HumanDecision(
            ApprovalId: "appr-1", Kind: "k", Tier: "T1", Status: "withdrawn",
            Summary: "s", SubmitterInstanceId: "inst-1", SubmitterActor: null,
            SubmitterRole: null, InvocationId: null, Options: Array.Empty<string>(),
            Decision: null, DeciderActor: null, DeciderRole: null, DecisionReason: null,
            SubmittedAt: "2026-12-07T12:00:00Z", DecidedAt: null, Detail: null);

        Assert.True(decision.IsResolved);
        Assert.False(decision.IsApproved);
    }

    [Fact]
    public async Task Reopen_Rejects_Empty_Message_Before_Any_Call()
    {
        await Assert.ThrowsAsync<ArgumentException>(
            () => BuildCtx().Human.ReopenAsync("appr-1", "   "));
    }

    [Fact]
    public async Task Reopen_Requires_Kernel()
    {
        var ex = await Assert.ThrowsAsync<InvalidOperationException>(
            () => BuildCtx().Human.ReopenAsync("appr-1", "fixed it"));
        Assert.Contains("KONSTERA_KERNEL_MCP_URL", ex.Message);
    }
}
