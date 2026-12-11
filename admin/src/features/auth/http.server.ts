import "server-only";
import { apiOrigin } from "./config.server";
import { platformAuthTimeout, platformLoginTimeout } from "./request-timeouts";

export async function boundedJson(
  body: ReadableStream<Uint8Array> | null,
  maximum: number,
) {
  if (!body) throw new Error("Missing JSON body.");
  const reader = body.getReader();
  const decoder = new TextDecoder("utf-8", { fatal: true });
  let size = 0;
  let value = "";
  try {
    while (true) {
      const chunk = await reader.read();
      if (chunk.done) break;
      size += chunk.value.byteLength;
      if (size > maximum) throw new Error("JSON body exceeds its limit.");
      value += decoder.decode(chunk.value, { stream: true });
    }
    return JSON.parse(value + decoder.decode()) as unknown;
  } catch (error) {
    await reader.cancel().catch(() => undefined);
    throw error;
  } finally {
    reader.releaseLock();
  }
}

type Operation =
  | "login/start"
  | "login/verify"
  | "me"
  | "refresh"
  | "logout"
  | "logout-all"
  | "change-password";

export async function callPlatform(
  operation: Operation,
  options: { token?: string; body?: object } = {},
) {
  const response = await fetch(
    new URL(`/api/v1/platform/auth/${operation}`, apiOrigin()),
    {
      method: operation === "me" ? "GET" : "POST",
      headers: {
        Accept: "application/json",
        ...(options.body ? { "Content-Type": "application/json" } : {}),
        ...(options.token ? { Authorization: `Bearer ${options.token}` } : {}),
      },
      body: options.body ? JSON.stringify(options.body) : undefined,
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout(
        operation.startsWith("login/")
          ? platformLoginTimeout
          : platformAuthTimeout,
      ),
    },
  );
  const retryAfter = response.headers.get("retry-after");
  if (
    response.status !== 200 ||
    !["login/start", "login/verify", "refresh", "me"].includes(operation)
  ) {
    await response.body?.cancel().catch(() => undefined);
    return { status: response.status, retryAfter, value: null };
  }
  return {
    status: response.status,
    retryAfter,
    value: await boundedJson(response.body, 8192),
  };
}
