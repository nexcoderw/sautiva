export interface SafeProblem {
  status: number;
  code: string;
  message: string;
  requestId?: string;
}

export type SessionResult =
  | { kind: "authenticated"; session: { permissions: string[] } }
  | { kind: "unauthenticated" | "denied" | "unavailable" };

export function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

export function safeProblem(
  status: number,
  body: unknown,
): SafeProblem {
  const requestId = isRecord(body) ? body.requestId : null;
  const codes: Record<number, string> = {
    400: "VALIDATION_FAILED",
    401: "UNAUTHENTICATED",
    403: "ACCESS_DENIED",
    429: "RATE_LIMITED",
  };
  return {
    status,
    code: codes[status] ?? "SERVICE_UNAVAILABLE",
    message: "The service is temporarily unavailable. Please try again.",
    ...(typeof requestId === "string" && /^[a-zA-Z0-9_-]{1,80}$/u.test(requestId)
      ? { requestId }
      : {}),
  };
}
