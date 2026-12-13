import { afterEach, describe, expect, it, vi } from "vitest";
import { portalFromHeaders, tenantLoginUrl } from "./portal.server";

vi.mock("server-only", () => ({}));

describe("organization portal hosts", () => {
  afterEach(() => vi.unstubAllEnvs());

  it("uses a production slug from the configured base domain", () => {
    vi.stubEnv("SAUTIVA_ORGANIZATION_ORIGIN", "https://sautiva.rw");
    expect(
      portalFromHeaders(new Headers({ host: "yegocabs.sautiva.rw" })),
    ).toEqual({ origin: "https://yegocabs.sautiva.rw", slug: "yegocabs" });
    expect(tenantLoginUrl("yegocabs")).toBe(
      "https://yegocabs.sautiva.rw/login",
    );
  });

  it.each([
    "admin.sautiva.rw",
    "foo.bar.sautiva.rw",
    "yegocabs.sautiva.rw.example.net",
    "yegocabs.sautiva.rw:4001",
    "yegocabs.sautiva.rw, other.sautiva.rw",
  ])("rejects unsupported host %s", (host) => {
    vi.stubEnv("SAUTIVA_ORGANIZATION_ORIGIN", "https://sautiva.rw");
    expect(portalFromHeaders(new Headers({ host }))).toBeNull();
  });

  it("matches the exact local tenant origin before accepting a mutation", () => {
    vi.stubEnv("SAUTIVA_ORGANIZATION_ORIGIN", "http://localhost:4001");
    const request = new Headers({
      host: "yegocabs.localhost:4001",
      origin: "http://yegocabs.localhost:4001",
      "sec-fetch-site": "same-origin",
    });
    expect(portalFromHeaders(request, true)?.slug).toBe("yegocabs");
    request.set("origin", "http://another.localhost:4001");
    expect(portalFromHeaders(request, true)).toBeNull();
    request.set("host", "localhost:4001");
    expect(portalFromHeaders(request)?.slug).toBeNull();
  });
});
