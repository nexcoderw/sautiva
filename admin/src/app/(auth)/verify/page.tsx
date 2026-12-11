import { Suspense } from "react";
import { cookies, headers } from "next/headers";
import { redirect } from "next/navigation";
import { AuthNotice } from "@/features/auth/auth-notice";
import {
  challengeCookieName,
  requestHostMatches,
} from "@/features/auth/config.server";
import { challengeToken } from "@/features/auth/contracts";
import { VerifyForm } from "@/features/auth/verify-form";
import { LoadingState } from "@/shared/ui/loading-state";

export const instant = false;

async function VerifySignIn() {
  if (!requestHostMatches(await headers()))
    return <AuthNotice retryable={false} />;
  const pending = (await cookies()).get(challengeCookieName)?.value;
  if (!challengeToken.safeParse(pending).success) redirect("/login");
  return <VerifyForm />;
}

export default function VerifyPage() {
  return (
    <Suspense fallback={<LoadingState />}>
      <VerifySignIn />
    </Suspense>
  );
}
