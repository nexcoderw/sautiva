import "server-only";
import { cache } from "react";
import { cookies, headers } from "next/headers";
import { ownerSession, ownerToken, type OwnerSession } from "./contracts";
import { ownerCookie, portalAllows, requestApi } from "./http.server";

type OwnerSessionResult =
  | { kind: "authenticated"; session: OwnerSession }
  | { kind: "unauthenticated" | "denied" | "unavailable" };

export const getOwnerSession = cache(async (): Promise<OwnerSessionResult> => {
  try {
    if (!portalAllows(await headers(), false)) return { kind: "denied" };
    const token = ownerToken.safeParse(
      (await cookies()).get(ownerCookie)?.value,
    ).data;
    if (!token) return { kind: "unauthenticated" };
    const reply = await requestApi("/api/v1/owner/auth/session", { token });
    if (reply.status === 401) return { kind: "unauthenticated" };
    if (reply.status !== 200) return { kind: "unavailable" };
    return { kind: "authenticated", session: ownerSession.parse(reply.body) };
  } catch {
    return { kind: "unavailable" };
  }
});
