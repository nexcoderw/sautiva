import "server-only";

export const production = process.env.NODE_ENV === "production";

function origin(value: string | undefined, fallback: string): URL {
  if (production && !value)
    throw new Error("Admin origin configuration is missing.");
  const url = new URL(value || fallback);
  if (
    !["http:", "https:"].includes(url.protocol) ||
    (production && url.protocol !== "https:") ||
    url.username ||
    url.password ||
    url.pathname !== "/" ||
    url.search ||
    url.hash
  ) {
    throw new Error("Invalid admin origin configuration.");
  }
  return url;
}

export function adminOrigin() {
  return origin(
    process.env.SAUTIVA_ADMIN_ORIGIN,
    "http://admin.localhost:4000",
  );
}

export function apiOrigin() {
  return origin(process.env.SAUTIVA_API_ORIGIN, "http://127.0.0.1:8000");
}

export const cookieName = production
  ? "__Host-sautiva-admin"
  : "sautiva-admin-dev";
export const challengeCookieName = production
  ? "__Host-sautiva-admin-mfa"
  : "sautiva-admin-mfa-dev";

export const sessionLifetime = 7 * 24 * 60 * 60 * 1000;

export function requestHostMatches(headers: Headers) {
  return headers.get("host") === adminOrigin().host;
}
