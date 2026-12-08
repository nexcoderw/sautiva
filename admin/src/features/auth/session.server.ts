import "server-only";
import { io } from "next/cache";
import { cache } from "react";
import { cookies, headers } from "next/headers";
import { cookieName, requestHostMatches } from "./config.server";
import {
  profileInput,
  tokenPair,
  type PlatformProfile,
  type TokenPair,
} from "./contracts";
import { callPlatform } from "./http.server";
import { platformAuthTimeout } from "./request-timeouts";
import {
  newSessionId,
  readSession,
  replaceSession,
  type SessionRecord,
} from "./session-store.server";

const refreshMarginMs = 5000;

export function activeRecord(
  tokens: TokenPair,
  expires: number,
): SessionRecord {
  return {
    state: "active",
    tokens,
    accessExpires: Date.now() + tokens.expires_in * 1000,
    expires,
  };
}

export async function sessionTokens(id: string) {
  for (let attempt = 0; attempt < 12; attempt++) {
    const stored = await readSession(id);
    if (!stored) return null;
    const current = stored.record;
    if (current.state === "refreshing") {
      await new Promise((resolve) => setTimeout(resolve, 150));
      continue;
    }
    if (current.accessExpires > Date.now() + refreshMarginMs)
      return { raw: stored.raw, tokens: current.tokens };

    // Remove the old refresh token from the shared store before sending it.
    // A process exit or ambiguous response must not cause a second refresh with that token.
    const marker = {
      state: "refreshing" as const,
      nonce: newSessionId(),
      expires: Math.min(current.expires, Date.now() + platformAuthTimeout + 7_000),
    };
    if (!(await replaceSession(id, stored.raw, marker))) continue;
    const markerRaw = JSON.stringify(marker);
    try {
      const result = await callPlatform("refresh", {
        body: { refresh_token: current.tokens.refresh_token },
      });
      if (result.status === 401 || result.status === 403) {
        await replaceSession(id, markerRaw, null);
        return null;
      }
      if (result.status !== 200)
        throw new Error("Session refresh is unavailable.");
      const tokens = tokenPair.parse(result.value);
      const replacement = activeRecord(tokens, current.expires);
      if (!(await replaceSession(id, markerRaw, replacement))) return null;
      return { raw: JSON.stringify(replacement), tokens };
    } catch {
      await replaceSession(id, markerRaw, null).catch(() => undefined);
      throw new Error("Session refresh is unavailable.");
    }
  }
  throw new Error("Session refresh is in progress.");
}

export function parseProfile(value: unknown): PlatformProfile {
  const data = profileInput.parse(value);
  return {
    displayName: `${data.first_name} ${data.last_name}`,
    email: data.email,
    role: data.platform_role,
  };
}

export type PlatformSession =
  | { kind: "authenticated"; profile: PlatformProfile }
  | { kind: "unauthenticated" | "denied" | "unavailable" };

export async function verifySession(id: string): Promise<PlatformSession> {
  try {
    const active = await sessionTokens(id);
    if (!active) return { kind: "unauthenticated" };
    const result = await callPlatform("me", {
      token: active.tokens.access_token,
    });
    if (result.status === 401) {
      await replaceSession(id, active.raw, null);
      return { kind: "unauthenticated" };
    }
    if (result.status === 403) return { kind: "denied" };
    if (result.status !== 200) return { kind: "unavailable" };
    return { kind: "authenticated", profile: parseProfile(result.value) };
  } catch {
    return { kind: "unavailable" };
  }
}

export const getPlatformSession = cache(async (): Promise<PlatformSession> => {
  try {
    if (!requestHostMatches(await headers())) return { kind: "denied" };
    const id = (await cookies()).get(cookieName)?.value;
    if (!id) return { kind: "unauthenticated" };
    await io();
    return verifySession(id);
  } catch {
    return { kind: "unavailable" };
  }
});
