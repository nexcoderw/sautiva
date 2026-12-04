import { redirect } from "next/navigation";
import { AuthNotice } from "@/features/auth/auth-notice";
import { getPlatformSession } from "@/features/auth/session.server";

export async function platformAccess() {
  const session = await getPlatformSession();
  if (session.kind === "unauthenticated") redirect("/login");
  if (session.kind === "authenticated") return { profile: session.profile };
  return {
    blocked:
      session.kind === "denied" ? (
        <AuthNotice
          title="Access unavailable"
          message="This address or account cannot access the admin workspace."
          retryable={false}
        />
      ) : (
        <AuthNotice />
      ),
  };
}
