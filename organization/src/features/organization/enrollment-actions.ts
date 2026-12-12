"use server";

import { headers } from "next/headers";
import { z } from "zod";

const token = z.string().regex(/^[A-Za-z0-9_-]{43}$/u);
const displayText = z.string().min(1).max(160);
const start = z.object({ invitationToken: token }).strict();
const code = z.object({ challengeToken: token }).strict();
const credentials = code.extend({ password: z.string().min(1).max(128) }).strict();
const accept = code.extend({ code: z.string().regex(/^[0-9]{6}$/u) }).strict();

const started = z.object({
  challengeToken: token,
  organizationName: displayText,
  invitedDisplayName: displayText,
  nextStep: z.enum(["register", "sign_in"]),
});
const verified = z.object({ challengeToken: token });
const sent = z.object({ expiresAt: z.iso.datetime() });
const accepted = z.object({ status: z.literal("accepted"), organizationName: displayText });

function origin(value: string | undefined, developmentFallback: string) {
  const production = process.env.NODE_ENV === "production";
  if (!value && production) throw new Error("Owner enrollment origin is missing.");
  const url = new URL(value || developmentFallback);
  if (
    (url.protocol !== "https:" && (production || url.protocol !== "http:")) ||
    url.username || url.password || url.pathname !== "/" || url.search || url.hash
  ) throw new Error("Owner enrollment origin is invalid.");
  return url;
}

function problem(status: number) {
  switch (status) {
    case 400:
    case 422:
      return "Review the information you entered and try again.";
    case 401:
      return "The information could not be verified. Check it and try again.";
    case 409:
      return "Enrollment has changed or is already in progress. Use your current code or try again after it expires.";
    case 429:
      return "Wait for your current code to expire before requesting another.";
    default:
      return "Owner enrollment is temporarily unavailable. Try again later.";
  }
}

async function call<T>(
  action: "challenges" | "credentials" | "email-otp" | "acceptances",
  json: unknown,
  responseSchema: z.ZodType<T>,
): Promise<{ data: T } | { error: string }> {
  try {
    const portal = origin(process.env.SAUTIVA_ORGANIZATION_ORIGIN, "http://localhost:4001");
    const incoming = await headers();
    if (
      incoming.get("host") !== portal.host ||
      incoming.get("origin") !== portal.origin ||
      ![null, "same-origin"].includes(incoming.get("sec-fetch-site"))
    ) return { error: "Open your invitation on the Sautiva organization portal." };

    const api = origin(process.env.SAUTIVA_API_ORIGIN, "http://127.0.0.1:8000");
    const response = await fetch(new URL(`/api/v1/owner-enrollment/${action}`, api), {
      body: JSON.stringify(json),
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      redirect: "error",
      cache: "no-store",
      signal: AbortSignal.timeout(15_000),
    });

    if (!response.ok) {
      await response.body?.cancel();
      return { error: problem(response.status) };
    }
    const reader = response.body?.getReader();
    if (!reader) return { error: problem(503) };
    const decoder = new TextDecoder("utf-8", { fatal: true });
    let content = "";
    let size = 0;
    try {
      for (;;) {
        const chunk = await reader.read();
        if (chunk.done) break;
        size += chunk.value.byteLength;
        if (size > 8192) return { error: problem(503) };
        content += decoder.decode(chunk.value, { stream: true });
      }
      const data = responseSchema.parse(JSON.parse(content + decoder.decode()));
      return { data };
    } finally {
      await reader.cancel().catch(() => undefined);
      reader.releaseLock();
    }
  } catch {
    return { error: problem(503) };
  }
}

export async function startOwnerEnrollment(value: unknown) {
  const input = start.safeParse(value);
  if (!input.success) return { error: "This invitation link is incomplete." };
  return call("challenges", input.data, started);
}

export async function verifyOwnerCredentials(value: unknown) {
  const input = credentials.safeParse(value);
  if (!input.success) return { error: problem(400) };
  return call("credentials", input.data, verified);
}

export async function sendOwnerCode(value: unknown) {
  const input = code.safeParse(value);
  if (!input.success) return { error: problem(400) };
  return call("email-otp", input.data, sent);
}

export async function acceptOwnerEnrollment(value: unknown) {
  const input = accept.safeParse(value);
  if (!input.success) return { error: problem(400) };
  return call("acceptances", input.data, accepted);
}
