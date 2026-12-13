import "server-only";
import { NextRequest, NextResponse } from "next/server";
import { z } from "zod";
import {
  issuedSession,
  loginChallenge,
  loginInput,
  ownerSession,
  ownerToken,
  verifyInput,
} from "./contracts";
import {
  challengeCookie,
  ownerCookie,
  production,
  readJson,
  requestApi,
} from "./http.server";
import { portalFromHeaders } from "./portal.server";

const cookie = {
  httpOnly: true,
  sameSite: "strict",
  path: "/",
  secure: production,
} as const;
const problemBody = z.object({ detail: z.object({ code: z.string() }) });

function json(body: object, status = 200) {
  return NextResponse.json(body, {
    status,
    headers: { "Cache-Control": "private, no-store" },
  });
}

function problem(status: number, body?: unknown) {
  const code = problemBody.safeParse(body).data?.detail.code;
  if (status === 409 && code === "OWNER_ORGANIZATION_PENDING")
    return json(
      { code, message: "Your organization is waiting for activation." },
      status,
    );
  if (status === 401 && code === "OWNER_EMAIL_CODE_INVALID")
    return json(
      {
        message:
          "That email code is invalid or expired. Try again or start a new sign-in.",
      },
      status,
    );
  if (status === 401 && code === "OWNER_CREDENTIALS_INVALID")
    return json(
      { message: "Check your email and password and try again." },
      status,
    );
  if (status === 401)
    return json(
      { message: "Your credentials or email code could not be verified." },
      status,
    );
  if (status === 403)
    return json(
      { message: "This request cannot access organization sign-in." },
      status,
    );
  if (status === 400 || status === 422)
    return json({ message: "Check the information you entered." }, 422);
  if (status === 429)
    return json(
      { message: "Too many attempts. Wait a moment and try again." },
      status,
    );
  return json(
    {
      message:
        "Organization sign-in is temporarily unavailable. Try again shortly.",
    },
    503,
  );
}

function secret(request: NextRequest, key: string) {
  return ownerToken.safeParse(request.cookies.get(key)?.value).data;
}

export async function getAuth(request: NextRequest, operation: string) {
  if (operation !== "session") return json({ message: "Not found." }, 404);
  try {
    const tenant = portalFromHeaders(request.headers)?.slug;
    if (!tenant) return problem(403);
    const token = secret(request, ownerCookie);
    if (!token) return problem(401);
    const reply = await requestApi("/api/v1/owner/auth/session", {
      token,
      tenant,
    });
    if (reply.status !== 200) return problem(reply.status, reply.body);
    const session = ownerSession.parse(reply.body);
    if (session.organizations[0].slug !== tenant) return problem(401);
    return json(session);
  } catch {
    return problem(503);
  }
}

export async function postAuth(request: NextRequest, operation: string) {
  try {
    const tenant = portalFromHeaders(request.headers, true)?.slug;
    if (!tenant) return problem(403);
    if (operation === "logout") {
      const token = secret(request, ownerCookie);
      if (token) {
        const reply = await requestApi("/api/v1/owner/auth/logout", {
          token,
          method: "POST",
          tenant,
        });
        if (reply.status !== 204 && reply.status !== 401)
          return problem(reply.status, reply.body);
      }
      const response = json({ status: "signed_out" });
      response.cookies.set(ownerCookie, "", { ...cookie, maxAge: 0 });
      response.cookies.set(challengeCookie, "", { ...cookie, maxAge: 0 });
      return response;
    }

    if (operation !== "login" && operation !== "verify")
      return json({ message: "Not found." }, 404);
    if (
      request.headers.get("content-type")?.split(";")[0]?.trim() !==
      "application/json"
    )
      return problem(422);
    const input = await readJson(request.body, 4096).catch(() => null);
    if (operation === "login") {
      const credentials = loginInput.safeParse(input);
      if (!credentials.success) return problem(422);
      const reply = await requestApi("/api/v1/owner/auth/login", {
        body: credentials.data,
        tenant,
      });
      if (reply.status !== 200) return problem(reply.status, reply.body);
      const challenge = loginChallenge.parse(reply.body);
      const response = json({
        status: challenge.status,
        expiresAt: challenge.expiresAt,
      });
      response.cookies.set(challengeCookie, challenge.token, {
        ...cookie,
        expires: new Date(challenge.expiresAt),
      });
      return response;
    }

    const proof = verifyInput.safeParse(input);
    if (!proof.success) return problem(422);
    const token = secret(request, challengeCookie);
    if (!token)
      return json(
        { message: "Your email code has expired. Start sign-in again." },
        401,
      );
    const reply = await requestApi("/api/v1/owner/auth/email-otp/verify", {
      body: { ...proof.data, token },
      tenant,
    });
    if (reply.status !== 200) return problem(reply.status, reply.body);
    const session = issuedSession.parse(reply.body);
    const response = json({ status: session.status });
    response.cookies.set(ownerCookie, session.token, {
      ...cookie,
      expires: new Date(session.expiresAt),
    });
    response.cookies.set(challengeCookie, "", { ...cookie, maxAge: 0 });
    return response;
  } catch {
    return problem(503);
  }
}
