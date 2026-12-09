/**
 * ADR-039 D5: the kernel gives each agent container its own token
 * (KONSTERA_KERNEL_TOKEN); the SDK sends it as a Bearer token on every kernel
 * MCP request so the kernel can bind the call to this instance.
 */
import { afterEach, describe, expect, test, vi } from "vitest";
import { KERNEL_TOKEN_ENV, KernelMcpClient, kernelAuthHeaders } from "../src/mcp.js";

const URL_ = "http://kernel.test/mcp/kernel";

/** A fetch that records each request's Authorization header and refuses it, as the kernel does for a bad token. */
function recordingFetch(): { fetchImpl: typeof fetch; seen: Array<string | null> } {
  const seen: Array<string | null> = [];
  const fetchImpl = (async (_input: unknown, init?: RequestInit) => {
    seen.push(new Headers(init?.headers).get("authorization"));
    return new Response(JSON.stringify({ error: "invalid_token" }), {
      status: 401,
      headers: { "content-type": "application/json" },
    });
  }) as unknown as typeof fetch;
  return { fetchImpl, seen };
}

describe("kernel token", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
  });

  test("auth header is a bearer token", () => {
    expect(kernelAuthHeaders("tok")).toEqual({ Authorization: "Bearer tok" });
  });

  test("no auth header without a token", () => {
    expect(kernelAuthHeaders(undefined)).toEqual({});
    expect(kernelAuthHeaders("")).toEqual({});
  });

  test("token defaults to KONSTERA_KERNEL_TOKEN", () => {
    vi.stubEnv(KERNEL_TOKEN_ENV, "from-env");
    expect(new KernelMcpClient(URL_).hasToken).toBe(true);
  });

  test("token is not exposed as a property", () => {
    const client = new KernelMcpClient(URL_, "s3cret-token");
    expect(JSON.stringify(client)).not.toContain("s3cret-token");
    expect(Object.values(client)).not.toContain("s3cret-token");
  });

  test("bearer token is sent on kernel calls", async () => {
    const { fetchImpl, seen } = recordingFetch();
    const client = new KernelMcpClient(URL_, "tok-123", fetchImpl);

    await expect(client.callToolForResult("state_get", { instanceId: "i", key: "k" })).rejects.toThrow();

    expect(seen.length).toBeGreaterThan(0);
    expect(seen.every((h) => h === "Bearer tok-123")).toBe(true);
  });

  test("no authorization header without a token", async () => {
    vi.stubEnv(KERNEL_TOKEN_ENV, "");
    const { fetchImpl, seen } = recordingFetch();
    const client = new KernelMcpClient(URL_, undefined, fetchImpl);

    await expect(client.callToolForResult("state_get", { instanceId: "i", key: "k" })).rejects.toThrow();

    expect(seen.length).toBeGreaterThan(0);
    expect(seen.every((h) => h === null)).toBe(true);
  });
});
