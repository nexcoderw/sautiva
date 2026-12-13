import "server-only";

export const production = process.env.NODE_ENV === "production";
export const ownerCookie = production
  ? "__Host-sautiva-owner"
  : "sautiva-owner-dev";
export const challengeCookie = production
  ? "__Host-sautiva-owner-code"
  : "sautiva-owner-code-dev";

function origin(value: string | undefined, fallback: string) {
  if (!value && production)
    throw new Error("Organization origin configuration is missing.");
  const url = new URL(value || fallback);
  if (
    (url.protocol !== "https:" && (production || url.protocol !== "http:")) ||
    url.username ||
    url.password ||
    url.pathname !== "/" ||
    url.search ||
    url.hash
  )
    throw new Error("Organization origin configuration is invalid.");
  return url;
}

export function portalAllows(headers: Headers, mutation: boolean) {
  const portal = origin(
    process.env.SAUTIVA_ORGANIZATION_ORIGIN,
    "http://localhost:4001",
  );
  return (
    headers.get("host") === portal.host &&
    (!mutation ||
      (headers.get("origin") === portal.origin &&
        [null, "same-origin"].includes(headers.get("sec-fetch-site"))))
  );
}

export async function readJson(
  body: ReadableStream<Uint8Array> | null,
  limit: number,
) {
  if (!body) throw new Error("Missing JSON body.");
  const reader = body.getReader();
  const decoder = new TextDecoder("utf-8", { fatal: true });
  let value = "";
  let size = 0;
  try {
    while (true) {
      const chunk = await reader.read();
      if (chunk.done) break;
      size += chunk.value.byteLength;
      if (size > limit) throw new Error("JSON body exceeds its limit.");
      value += decoder.decode(chunk.value, { stream: true });
    }
    return JSON.parse(value + decoder.decode()) as unknown;
  } finally {
    await reader.cancel().catch(() => undefined);
    reader.releaseLock();
  }
}

export async function requestApi(
  path: `/api/v1/owner/${string}` | `/api/v1/owner-enrollment/${string}`,
  options: { body?: object; token?: string; method?: "POST" } = {},
) {
  const api = origin(process.env.SAUTIVA_API_ORIGIN, "http://127.0.0.1:8000");
  const reply = await fetch(new URL(path, api), {
    method: options.method ?? (options.body ? "POST" : "GET"),
    headers: {
      Accept: "application/json",
      ...(options.body && { "Content-Type": "application/json" }),
      ...(options.token && { Authorization: `Bearer ${options.token}` }),
    },
    body: options.body ? JSON.stringify(options.body) : undefined,
    redirect: "error",
    cache: "no-store",
    signal: AbortSignal.timeout(options.body ? 30_000 : 15_000),
  });
  return {
    status: reply.status,
    body: reply.status === 204 ? null : await readJson(reply.body, 8192),
  };
}
