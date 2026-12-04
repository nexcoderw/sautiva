import { Suspense } from "react";
import { redirect } from "next/navigation";
import { AuthNotice } from "@/features/auth/auth-notice";
import { LoginForm } from "@/features/auth/login-form";
import { getPlatformSession } from "@/features/auth/session.server";
import { LoadingState } from "@/shared/ui/loading-state";

// An authentication redirect can prevent this segment from rendering.
export const instant = false;

async function SignIn() {
  const session = await getPlatformSession();
  if (session.kind === "authenticated") redirect("/");
  if (session.kind === "denied")
    return (
      <AuthNotice
        title="Access unavailable"
        message="This address or account cannot access the admin workspace."
        retryable={false}
      />
    );
  if (session.kind === "unavailable") return <AuthNotice />;
  return <LoginForm />;
}

export default function LoginPage() {
  return (
    <Suspense fallback={<LoadingState />}>
      <SignIn />
    </Suspense>
  );
}
