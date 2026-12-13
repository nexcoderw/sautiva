import { Suspense } from "react";
import { redirect } from "next/navigation";
import { AuthNotice } from "@/features/auth/auth-notice";
import { ownerSlug } from "@/features/auth/contracts";
import { LoginForm } from "@/features/auth/login-form";
import { getOwnerSession } from "@/features/auth/session.server";
import { LoadingState } from "@/shared/ui/loading-state";

export const instant = false;
export const metadata = { title: "Organization sign-in · Sautiva" };

type Props = { searchParams: Promise<{ organization?: string | string[] }> };

async function SignIn({ searchParams }: Props) {
  const result = await getOwnerSession();
  if (result.kind === "authenticated") redirect("/");
  if (result.kind === "denied")
    return (
      <AuthNotice
        title="Access unavailable"
        message="Open the configured Sautiva organization portal."
      />
    );
  if (result.kind === "unavailable")
    return (
      <AuthNotice message="Organization sign-in is temporarily unavailable. Try again shortly." />
    );
  const slug = ownerSlug.safeParse((await searchParams).organization).data;
  return <LoginForm initialSlug={slug} />;
}

export default function Page(props: Props) {
  return (
    <Suspense fallback={<LoadingState phase="session-check" />}>
      <SignIn {...props} />
    </Suspense>
  );
}
