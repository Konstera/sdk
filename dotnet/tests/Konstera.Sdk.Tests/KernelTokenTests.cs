using System.Collections.Concurrent;
using System.Net;
using Konstera.Sdk.Internal;
using Xunit;

namespace Konstera.Sdk.Tests;

/// <summary>
/// ADR-039 D5: the kernel gives each agent container its own token
/// (<c>KONSTERA_KERNEL_TOKEN</c>); the SDK sends it as a Bearer token on every
/// kernel MCP request so the kernel can bind the call to this instance.
/// </summary>
public sealed class KernelTokenTests
{
    private const string Url = "http://kernel.test/mcp/kernel";

    [Fact]
    public void Auth_header_is_bearer_token()
    {
        var headers = KernelMcpClient.KernelAuthHeaders("tok");
        Assert.Equal("Bearer tok", Assert.Single(headers, h => h.Key == "Authorization").Value);
    }

    [Theory]
    [InlineData(null)]
    [InlineData("")]
    [InlineData("  ")]
    public void No_auth_header_without_token(string? token) =>
        Assert.Empty(KernelMcpClient.KernelAuthHeaders(token));

    [Fact]
    public async Task Bearer_token_is_sent_on_kernel_calls()
    {
        var handler = new RecordingHandler();
        await using var client = new KernelMcpClient(Url, logger: null, token: "tok-123", handler);

        await Assert.ThrowsAnyAsync<Exception>(() =>
            client.CallToolForResultAsync("state_get", new Dictionary<string, object?> { ["instanceId"] = "i", ["key"] = "k" }));

        Assert.NotEmpty(handler.Authorization);
        Assert.All(handler.Authorization, h => Assert.Equal("Bearer tok-123", h));
        Assert.True(client.HasToken);
    }

    [Fact]
    public async Task No_authorization_header_without_token()
    {
        var handler = new RecordingHandler();
        // An explicit empty token: the env var is not consulted for "".
        await using var client = new KernelMcpClient(Url, logger: null, token: "", handler);

        await Assert.ThrowsAnyAsync<Exception>(() =>
            client.CallToolForResultAsync("state_get", new Dictionary<string, object?> { ["instanceId"] = "i", ["key"] = "k" }));

        Assert.NotEmpty(handler.Authorization);
        Assert.All(handler.Authorization, h => Assert.Null(h));
        Assert.False(client.HasToken);
    }

    /// <summary>Records each request's Authorization header and refuses it, as the kernel does for a bad token.</summary>
    private sealed class RecordingHandler : HttpMessageHandler
    {
        private readonly ConcurrentQueue<string?> _seen = new();
        public IReadOnlyCollection<string?> Authorization => _seen.ToArray();

        protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken ct)
        {
            _seen.Enqueue(request.Headers.TryGetValues("Authorization", out var v) ? string.Join(",", v) : null);
            return Task.FromResult(new HttpResponseMessage(HttpStatusCode.Unauthorized)
            {
                Content = new StringContent("""{"error":"invalid_token"}""", System.Text.Encoding.UTF8, "application/json"),
            });
        }
    }
}
