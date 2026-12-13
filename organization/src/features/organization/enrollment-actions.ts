"use server";

import { headers } from "next/headers";
import { z } from "zod";
import { ownerSlug } from "@/features/auth/contracts";
import { requestApi } from "@/features/auth/http.server";
import {
  portalFromHeaders,
  tenantLoginUrl,
} from "@/features/auth/portal.server";

const token = z.string().regex(/^[A-Za-z0-9_-]{43}$/u);
const displayText = z.string().min(1).max(160);
const start = z.object({ invitationToken: token }).strict();
const code = z.object({ challengeToken: token }).strict();
const credentials = code
  .extend({ password: z.string().min(1).max(128) })
  .strict();
const accept = code.extend({ code: z.string().regex(/^[0-9]{6}$/u) }).strict();

const started = z.object({
  challengeToken: token,
  organizationName: displayText,
  invitedDisplayName: displayText,
  nextStep: z.enum(["register", "sign_in"]),
});
const verified = z.object({ challengeToken: token });
const sent = z.object({ expiresAt: z.iso.datetime() });
const accepted = z.object({
  status: z.literal("accepted"),
  organizationName: displayText,
  organizationSlug: ownerSlug,
});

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
  json: object,
  responseSchema: z.ZodType<T>,
): Promise<{ data: T } | { error: string }> {
  try {
    const portal = portalFromHeaders(await headers(), true);
    if (!portal)
      return {
        error: "Open your invitation on the Sautiva organization portal.",
      };
    const response = await requestApi(`/api/v1/owner-enrollment/${action}`, {
      body: json,
      tenant: portal.slug ?? undefined,
    });
    if (response.status < 200 || response.status >= 300)
      return { error: problem(response.status) };
    return { data: responseSchema.parse(response.body) };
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
  const result = await call("acceptances", input.data, accepted);
  if ("error" in result) return result;
  return {
    data: {
      ...result.data,
      signInUrl: tenantLoginUrl(result.data.organizationSlug),
    },
  };
}
