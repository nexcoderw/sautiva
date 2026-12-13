import { Suspense } from "react";
import { headers } from "next/headers";
import { redirect } from "next/navigation";
import { z } from "zod";
import { AuthNotice } from "@/features/auth/auth-notice";
import { LoginForm } from "@/features/auth/login-form";
import { requestApi } from "@/features/auth/http.server";
import { portalFromHeaders } from "@/features/auth/portal.server";
import { getOwnerSession } from "@/features/auth/session.server";
import { LoadingState } from "@/shared/ui/loading-state";

export const instant = false;
export const metadata = { title: "Organization sign-in · Sautiva" };

const organization = z.object({
  name: z.string().min(1).max(160),
  slug: z.string(),
});

async function findOrganization(slug: string) {
  try {
    const result = await requestApi(`/api/v1/owner/portal/${slug}`);
    if (result.status === 404) return { kind: "missing" } as const;
    const record = organization.safeParse(result.body);
    if (result.status === 200 && record.success && record.data.slug === slug)
      return { kind: "active", name: record.data.name } as const;
  } catch {
    // An upstream connection failure is temporary.
  }
  return { kind: "unavailable" } as const;
}

async function SignIn() {
  const portal = portalFromHeaders(await headers());
  if (!portal?.slug)
    return (
      <AuthNotice
        title="Open your organization workspace"
        message="Use the workspace address provided by your administrator."
        retryable={false}
      />
    );

  const session = await getOwnerSession();
  if (session.kind === "authenticated") redirect("/");
  const target =
    session.kind === "unauthenticated"
      ? await findOrganization(portal.slug)
      : ({ kind: "unavailable" } as const);
  if (target.kind === "active") return <LoginForm organization={target.name} />;
  if (target.kind === "missing")
    return (
      <AuthNotice
        title="Workspace unavailable"
        message="Check the workspace address or ask your administrator about activation."
      />
    );
  return (
    <AuthNotice message="Organization sign-in is temporarily unavailable. Try again shortly." />
  );
}

export default function Page() {
  return (
    <Suspense fallback={<LoadingState phase="session-check" />}>
      <SignIn />
    </Suspense>
  );
}
