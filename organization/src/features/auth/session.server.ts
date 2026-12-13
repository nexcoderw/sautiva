import "server-only";
import { cache } from "react";
import { cookies, headers } from "next/headers";
import { ownerSession, ownerToken, type OwnerSession } from "./contracts";
import { ownerCookie, requestApi } from "./http.server";
import { portalFromHeaders } from "./portal.server";

type OwnerSessionResult =
  | { kind: "authenticated"; session: OwnerSession }
  | { kind: "unauthenticated" | "denied" | "unavailable" };

export const getOwnerSession = cache(async (): Promise<OwnerSessionResult> => {
  try {
    const portal = portalFromHeaders(await headers());
    if (!portal) return { kind: "denied" };
    if (!portal.slug) return { kind: "unauthenticated" };
    const token = ownerToken.safeParse(
      (await cookies()).get(ownerCookie)?.value,
    ).data;
    if (!token) return { kind: "unauthenticated" };
    const reply = await requestApi("/api/v1/owner/auth/session", {
      token,
      tenant: portal.slug,
    });
    if (reply.status === 401) return { kind: "unauthenticated" };
    if (reply.status !== 200) return { kind: "unavailable" };
    const session = ownerSession.parse(reply.body);
    if (session.organizations[0].slug !== portal.slug)
      return { kind: "unauthenticated" };
    return { kind: "authenticated", session };
  } catch {
    return { kind: "unavailable" };
  }
});
