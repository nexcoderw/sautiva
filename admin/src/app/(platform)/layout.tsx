import { Suspense, type ReactNode } from "react";
import { AuthScreen } from "@/features/auth/auth-screen";
import { platformAccess } from "@/features/platform/access";
import { PlatformLayout } from "@/features/platform/platform-layout";
import { LoadingState } from "@/shared/ui/loading-state";

// An authentication redirect can prevent this segment from rendering.
export const instant = false;

async function VerifiedLayout({ children }: { children: ReactNode }) {
  const access = await platformAccess();
  if (!access.profile) return <AuthScreen>{access.blocked}</AuthScreen>;
  return <PlatformLayout session={access.profile}>{children}</PlatformLayout>;
}

export default function Layout({ children }: { children: ReactNode }) {
  return (
    <Suspense
      fallback={
        <AuthScreen>
          <LoadingState phase="workspace" />
        </AuthScreen>
      }
    >
      <VerifiedLayout>{children}</VerifiedLayout>
    </Suspense>
  );
}
