import { afterEach, describe, expect, it, vi } from "vitest";
import nextConfig from "./next.config";

describe("local admin sign-in redirects", () => {
  afterEach(() => vi.unstubAllEnvs());

  it.each([undefined, "http://admin.localhost:4000/"])(
    "routes localhost to the isolated sign-in hostname with origin %s",
    async (origin) => {
      vi.stubEnv("NODE_ENV", "development");
      vi.stubEnv("SAUTIVA_ADMIN_ORIGIN", origin);

      expect(await nextConfig.redirects?.()).toEqual(
        ["/", "/login"].map((source) => ({
          source,
          has: [{ type: "header", key: "host", value: "localhost:4000" }],
          destination: "http://admin.localhost:4000/login",
          permanent: false,
        })),
      );
    },
  );

  it("respects a custom development origin", async () => {
    vi.stubEnv("NODE_ENV", "development");
    vi.stubEnv("SAUTIVA_ADMIN_ORIGIN", "http://localhost:4000");
    expect(await nextConfig.redirects?.()).toEqual([]);
  });

  it("keeps the localhost redirects out of production", async () => {
    vi.stubEnv("NODE_ENV", "production");
    vi.stubEnv("SAUTIVA_ADMIN_ORIGIN", undefined);
    expect(await nextConfig.redirects?.()).toEqual([]);
  });
});
