import { Suspense, type ReactNode } from "react";
import { redirect } from "next/navigation";
import { AuthNotice } from "@/features/auth/auth-notice";
import { AuthScreen } from "@/features/auth/auth-screen";
import { getOwnerSession } from "@/features/auth/session.server";
import { SessionMonitor } from "@/features/auth/session-monitor";
import { OrganizationLayout } from "@/features/organization/organization-layout";
import { LoadingState } from "@/shared/ui/loading-state";

export const instant = false;

async function VerifiedWorkspace({ children }: { children: ReactNode }) {
  const result = await getOwnerSession();
  if (result.kind === "unauthenticated") redirect("/login");
  if (result.kind !== "authenticated")
    return (
      <AuthScreen>
        <AuthNotice
          title={result.kind === "denied" ? "Access unavailable" : undefined}
          message="The organization workspace couldn't be verified. Try again."
        />
      </AuthScreen>
    );
  return (
    <OrganizationLayout session={result.session}>
      <SessionMonitor />
      {children}
    </OrganizationLayout>
  );
}

export default function Layout({ children }: { children: ReactNode }) {
  return (
    <Suspense fallback={<LoadingState phase="session-check" />}>
      <VerifiedWorkspace>{children}</VerifiedWorkspace>
    </Suspense>
  );
}
