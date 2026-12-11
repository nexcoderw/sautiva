import "server-only";
import { NextRequest, NextResponse } from "next/server";
import {
  adminOrigin,
  challengeCookieName,
  cookieName,
  production,
  requestHostMatches,
  sessionLifetime,
} from "./config.server";
import {
  challengeToken,
  loginChallenge,
  loginInput,
  passwordInput,
  tokenPair,
  verifyInput,
} from "./contracts";
import { boundedJson, callPlatform } from "./http.server";
import { activeRecord, sessionTokens, verifySession } from "./session.server";
import {
  createSession,
  newSessionId,
  readSession,
  replaceSession,
} from "./session-store.server";

function reply(value: object, status = 200, retryAfter?: string | null) {
  const response = NextResponse.json(value, {
    status,
    headers: { "Cache-Control": "private, no-store" },
  });
  if (retryAfter && /^[0-9]{1,4}$/u.test(retryAfter))
    response.headers.set("Retry-After", retryAfter);
  return response;
}

const cookie = {
  httpOnly: true,
  sameSite: "strict",
  path: "/",
  secure: production,
} as const;

function clear(response: NextResponse) {
  response.cookies.set(cookieName, "", { ...cookie, maxAge: 0 });
  return response;
}

function originAllowed(request: NextRequest) {
  return (
    requestHostMatches(request.headers) &&
    request.headers.get("origin") === adminOrigin().origin &&
    [null, "same-origin"].includes(request.headers.get("sec-fetch-site"))
  );
}

async function jsonInput(request: NextRequest) {
  if (
    request.headers.get("content-type")?.split(";")[0]?.trim() !==
    "application/json"
  )
    return null;
  return boundedJson(request.body, 4096).catch(() => null);
}

function upstreamError(status: number, retryAfter: string | null) {
  if (status === 401)
    return reply({ message: "Sign in again to continue." }, 401);
  if (status === 403)
    return reply({ message: "Your account does not have access." }, 403);
  if (status === 422)
    return reply({ message: "Check the form and try again." }, 422);
  if (status === 429)
    return reply(
      { message: "Too many attempts. Try again later." },
      429,
      retryAfter,
    );
  return reply(
    { message: "The platform is temporarily unavailable. Try again." },
    503,
  );
}

export async function login(request: NextRequest) {
  try {
    if (!originAllowed(request))
      return reply({ message: "Request origin denied." }, 403);
    const input = loginInput.safeParse(await jsonInput(request));
    if (!input.success)
      return reply({ message: "Enter a valid email and password." }, 422);
    const result = await callPlatform("login/start", { body: input.data });
    if (result.status === 401)
      return reply({ message: "Check your email and password." }, 401);
    if (result.status === 403)
      return reply(
        { message: "Enroll an authenticator before signing in." },
        403,
      );
    if (result.status !== 200)
      return upstreamError(result.status, result.retryAfter);

    const pending = loginChallenge.parse(result.value);
    const response = reply({ ok: true });
    response.cookies.set(challengeCookieName, pending.challenge, {
      ...cookie,
      maxAge: pending.expires_in,
    });
    return response;
  } catch {
    return upstreamError(503, null);
  }
}

function expiredLogin() {
  const response = reply(
    { message: "Verification expired. Sign in again." },
    410,
  );
  response.cookies.set(challengeCookieName, "", { ...cookie, maxAge: 0 });
  return response;
}

export async function verifyLogin(request: NextRequest) {
  try {
    if (!originAllowed(request))
      return reply({ message: "Request origin denied." }, 403);
    const input = verifyInput.safeParse(await jsonInput(request));
    if (!input.success)
      return reply({ message: "Enter a six-digit authenticator code." }, 422);
    const pending = challengeToken.safeParse(
      request.cookies.get(challengeCookieName)?.value,
    );
    if (!pending.success) return expiredLogin();
    const result = await callPlatform("login/verify", {
      body: { challenge: pending.data, ...input.data },
    });
    if (result.status === 410) return expiredLogin();
    if (result.status === 401)
      return reply(
        {
          message:
            "That authenticator code is invalid or expired. Try a fresh code.",
        },
        401,
      );
    if (result.status !== 200)
      return upstreamError(result.status, result.retryAfter);

    // The API created the session after checking both factors and the current
    // role. The dashboard still validates that session through /me.
    const tokens = tokenPair.parse(result.value);
    try {
      const previousId = request.cookies.get(cookieName)?.value;
      if (previousId) {
        const previous = await readSession(previousId);
        if (previous) await replaceSession(previousId, previous.raw, null);
      }
      const id = newSessionId();
      await createSession(
        id,
        activeRecord(tokens, Date.now() + sessionLifetime),
      );
      const response = reply({ ok: true });
      response.cookies.set(challengeCookieName, "", { ...cookie, maxAge: 0 });
      response.cookies.set(cookieName, id, {
        ...cookie,
        maxAge: sessionLifetime / 1000,
      });
      return response;
    } catch {
      await callPlatform("logout", { token: tokens.access_token }).catch(
        () => undefined,
      );
      return upstreamError(503, null);
    }
  } catch {
    return upstreamError(503, null);
  }
}

export async function session(request: NextRequest) {
  try {
    if (
      !requestHostMatches(request.headers) ||
      ![null, "same-origin", "none"].includes(
        request.headers.get("sec-fetch-site"),
      )
    ) {
      return reply({ message: "Request origin denied." }, 403);
    }
    const id = request.cookies.get(cookieName)?.value;
    if (!id) return reply({ message: "Sign in to continue." }, 401);
    const result = await verifySession(id);
    if (result.kind === "authenticated")
      return reply({ profile: result.profile });
    if (result.kind === "unauthenticated")
      return clear(reply({ message: "Sign in to continue." }, 401));
    return upstreamError(result.kind === "denied" ? 403 : 503, null);
  } catch {
    return upstreamError(503, null);
  }
}

type Mutation = "logout" | "logout-all" | "change-password";

export async function mutateSession(request: NextRequest, operation: Mutation) {
  try {
    if (!originAllowed(request))
      return reply({ message: "Request origin denied." }, 403);
    const body =
      operation === "change-password"
        ? passwordInput.safeParse(await jsonInput(request))
        : null;
    if (body && !body.success) {
      const mismatch = body.error.issues.find(
        (issue) => issue.code === "custom",
      );
      return reply(
        { message: mismatch?.message ?? "Check your password entries." },
        422,
      );
    }
    const id = request.cookies.get(cookieName)?.value;
    if (!id) return clear(reply({ message: "Sign in to continue." }, 401));
    const active = await sessionTokens(id);
    if (!active) return clear(reply({ message: "Sign in to continue." }, 401));
    const result = await callPlatform(operation, {
      token: active.tokens.access_token,
      body: body?.data,
    });
    if (result.status === 401 && operation === "change-password") {
      return reply(
        {
          message: "The current password was rejected or the session expired.",
        },
        401,
      );
    }
    if (operation === "change-password" && result.status === 204) {
      // The API already revoked all sessions. Clear the browser credentials
      // even if a concurrent refresh changed the session-store record.
      await replaceSession(id, active.raw, null).catch(() => false);
      const response = clear(reply({ ok: true }));
      response.cookies.set(challengeCookieName, "", { ...cookie, maxAge: 0 });
      return response;
    }
    if (result.status !== 204 && result.status !== 401)
      return upstreamError(result.status, result.retryAfter);
    if (
      !(await replaceSession(id, active.raw, null)) &&
      (await readSession(id))
    )
      return upstreamError(503, null);
    return clear(reply({ ok: true }));
  } catch {
    return upstreamError(503, null);
  }
}
