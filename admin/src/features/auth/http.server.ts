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

const reconnectDelays = [150, 350, 700, 1_000];

function refused(error: unknown): boolean {
  return (
    typeof error === "object" &&
    error !== null &&
    "code" in error &&
    error.code === "ECONNREFUSED"
  );
}

function connectionRefused(error: unknown): boolean {
  if (!(error instanceof TypeError)) return false;
  const cause: unknown = error.cause;
  if (cause instanceof AggregateError)
    return cause.errors.length > 0 && cause.errors.every(refused);
  return refused(cause);
}

export async function callPlatform(
  operation: Operation,
  options: { token?: string; body?: object } = {},
) {
  const url = new URL(`/api/v1/platform/auth/${operation}`, apiOrigin());
  const request: RequestInit = {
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
  };
  let response: Response;
  for (let attempt = 0; ; attempt++) {
    try {
      response = await fetch(url, request);
      break;
    } catch (error) {
      const canReconnect = connectionRefused(error);
      const delay = reconnectDelays[attempt];
      // A refusal happens before the API receives the credentials. An HTTP
      // error or interrupted response may have already changed sign-in state.
      if (operation !== "login/start" || !canReconnect || delay === undefined) {
        if (operation === "login/start")
          console.warn("Platform sign-in request failed", {
            reason: canReconnect ? "connection_refused" : "transport_error",
          });
        throw error;
      }
      await new Promise<void>((resolve) => setTimeout(resolve, delay));
    }
  }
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
