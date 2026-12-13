import { afterEach, describe, expect, it, vi } from "vitest";
import { callPlatform } from "./http.server";

vi.mock("server-only", () => ({}));

const refused = Object.assign(new Error("test connect refused"), {
  code: "ECONNREFUSED",
});
const noConnection = new TypeError("fetch failed", { cause: refused });
const credentials = {
  email: "fixture@example.com",
  password: "fixture password",
};

describe("platform sign-in connection recovery", () => {
  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("sends credentials once the API starts accepting connections", async () => {
    vi.useFakeTimers();
    const request = vi
      .fn()
      .mockRejectedValueOnce(noConnection)
      .mockRejectedValueOnce(
        new TypeError("fetch failed", {
          cause: new AggregateError([refused, refused]),
        }),
      )
      .mockResolvedValueOnce(
        Response.json({ challenge: "fixture", expires_in: 300 }),
      );
    vi.stubGlobal("fetch", request);

    const result = callPlatform("login/start", { body: credentials });
    await vi.runAllTimersAsync();
    await expect(result).resolves.toMatchObject({
      status: 200,
      value: { expires_in: 300 },
    });
    expect(request).toHaveBeenCalledTimes(3);
  });

  it.each([401, 429, 503])(
    "returns the API's %s without resubmitting credentials",
    async (status) => {
      const request = vi
        .fn()
        .mockResolvedValueOnce(Response.json({}, { status }));
      vi.stubGlobal("fetch", request);

      await expect(
        callPlatform("login/start", { body: credentials }),
      ).resolves.toMatchObject({ status });
      expect(request).toHaveBeenCalledTimes(1);
    },
  );

  it("stops reconnecting when the API remains unavailable", async () => {
    vi.useFakeTimers();
    const request = vi.fn().mockRejectedValue(noConnection);
    vi.stubGlobal("fetch", request);
    vi.spyOn(console, "warn").mockImplementation(() => undefined);

    const result = expect(
      callPlatform("login/start", { body: credentials }),
    ).rejects.toBe(noConnection);
    await vi.runAllTimersAsync();
    await result;
    expect(request).toHaveBeenCalledTimes(5);
  });

  it("does not retry when a connection drops after the request may have been received", async () => {
    const reset = new TypeError("fetch failed", {
      cause: { code: "ECONNRESET" },
    });
    const request = vi.fn().mockRejectedValueOnce(reset);
    vi.stubGlobal("fetch", request);
    vi.spyOn(console, "warn").mockImplementation(() => undefined);

    await expect(
      callPlatform("login/start", { body: credentials }),
    ).rejects.toBe(reset);
    expect(request).toHaveBeenCalledTimes(1);
  });

  it("does not retry an authenticator verification request", async () => {
    const request = vi.fn().mockRejectedValueOnce(noConnection);
    vi.stubGlobal("fetch", request);

    await expect(
      callPlatform("login/verify", { body: { code: "012345" } }),
    ).rejects.toBe(noConnection);
    expect(request).toHaveBeenCalledTimes(1);
  });
});
