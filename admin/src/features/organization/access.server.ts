import "server-only";
import { cookies, headers } from "next/headers";
import { adminOrigin, apiOrigin, cookieName, requestHostMatches } from "@/features/auth/config.server";
import { boundedJson } from "@/features/auth/http.server";
import { getPlatformSession, sessionTokens } from "@/features/auth/session.server";
import { ORGANIZATIONS_CREATE, ORGANIZATIONS_READ, ORGANIZATIONS_UPDATE, organizationApiPath, type OrganizationTarget } from "./contracts";
import { ORGANIZATIONS_ACTIVATE, ORGANIZATIONS_SUSPEND } from "./lifecycle";
import { OWNER_PERMISSIONS } from "./owner-invitations";
import { isRecord, type SessionResult } from "./problem";

export async function getSession(): Promise<SessionResult> {
  const session = await getPlatformSession();
  if (session.kind !== "authenticated") return session;
  return {
    kind: "authenticated",
    session: {
      permissions: [
        ORGANIZATIONS_READ,
        ORGANIZATIONS_CREATE,
        ORGANIZATIONS_UPDATE,
        ORGANIZATIONS_ACTIVATE,
        ORGANIZATIONS_SUSPEND,
        ...Object.values(OWNER_PERMISSIONS),
      ],
    },
  };
}

export async function requestAllowed() {
  const incoming = await headers();
  return (
    requestHostMatches(incoming) &&
    incoming.get("origin") === adminOrigin().origin &&
    [null, "same-origin"].includes(incoming.get("sec-fetch-site"))
  );
}

export async function requestOrganizationApi(request: {
  path: string;
  method: "GET" | "POST" | "PATCH";
  body?: object;
  updatedAt?: string;
}) {
  const id = (await cookies()).get(cookieName)?.value;
  const active = id ? await sessionTokens(id) : null;
  if (!active) return { status: 401, body: null, cookieCount: 0 };

  const response = await fetch(new URL(request.path, apiOrigin()), {
    method: request.method,
    headers: {
      Accept: "application/json",
      Authorization: `Bearer ${active.tokens.access_token}`,
      ...(request.body && { "Content-Type": "application/json" }),
      ...(request.updatedAt && { "If-Match": `"${request.updatedAt}"` }),
    },
    body: request.body ? JSON.stringify(request.body) : undefined,
    cache: "no-store",
    redirect: "error",
    signal: AbortSignal.timeout(12_000),
  });
  const cookieCount = Number(response.headers.has("set-cookie"));
  const body = await boundedJson(response.body, 131072);
  return {
    status: response.status,
    body: response.ok || !isRecord(body) ? body : body.detail,
    cookieCount,
  };
}

export function readOrganization(target: OrganizationTarget) {
  return requestOrganizationApi({ path: organizationApiPath(target), method: "GET" });
}
