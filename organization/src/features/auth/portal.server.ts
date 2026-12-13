import "server-only";
import { ownerSlug } from "./contracts";
import { configuredOrigin } from "./http.server";

const reserved = new Set([
  "admin",
  "api",
  "app",
  "www",
  "auth",
  "login",
  "member",
  "members",
  "portal",
  "dashboard",
  "billing",
  "support",
  "status",
  "static",
  "assets",
  "cdn",
  "mail",
  "notify",
  "dev",
  "staging",
  "test",
  "localhost",
  "account",
  "accounts",
  "oauth",
  "console",
  "internal",
  "health",
  "metrics",
  "production",
  "development",
  "bootstrap",
]);

function portalOrigin() {
  return configuredOrigin(
    process.env.SAUTIVA_ORGANIZATION_ORIGIN,
    "http://localhost:4001",
  );
}

function isTenantSlug(value: string) {
  return ownerSlug.safeParse(value).success && !reserved.has(value);
}

export function portalFromHeaders(headers: Headers, mutation = false) {
  const base = portalOrigin();
  const host = headers.get("host")?.toLowerCase();
  if (!host) return null;

  const suffix = `.${base.host}`;
  const slug =
    host === base.host
      ? null
      : host.endsWith(suffix)
        ? host.slice(0, -suffix.length)
        : "";
  if (slug !== null && !isTenantSlug(slug)) return null;

  const origin = `${base.protocol}//${host}`;
  if (
    mutation &&
    (headers.get("origin") !== origin ||
      ![null, "same-origin"].includes(headers.get("sec-fetch-site")))
  )
    return null;

  return { origin, slug };
}

export function tenantLoginUrl(slug: string) {
  if (!isTenantSlug(slug)) throw new Error("Invalid organization subdomain.");
  const base = portalOrigin();
  return `${base.protocol}//${slug}.${base.host}/login`;
}
