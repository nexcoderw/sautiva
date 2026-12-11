"use client";

import { browserAuthTimeout } from "./request-timeouts";

type AuthAction =
  "login" | "verify" | "logout" | "logout-all" | "change-password";

export async function postAuth(action: AuthAction, body?: object) {
  try {
    const response = await fetch(`/api/auth/${action}`, {
      method: "POST",
      credentials: "same-origin",
      cache: "no-store",
      headers: { "Content-Type": "application/json" },
      body: body && JSON.stringify(body),
      signal: AbortSignal.timeout(browserAuthTimeout),
    });
    if (response.ok) return { ok: true } as const;
    const problem: unknown = await response.json();
    if (
      problem &&
      typeof problem === "object" &&
      "message" in problem &&
      typeof problem.message === "string"
    ) {
      return {
        ok: false,
        message: problem.message,
        status: response.status,
      } as const;
    }
  } catch {
    // The request may have completed before the connection was lost.
  }
  return {
    ok: false,
    status: 0,
    message:
      "We couldn't confirm this action. Check your connection and try again.",
  } as const;
}
