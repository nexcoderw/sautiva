import { Suspense } from "react";
import { ChangePasswordForm } from "@/features/auth/change-password-form";
import { LogoutButton } from "@/features/auth/logout-button";
import { platformAccess } from "@/features/platform/access";
import { LoadingState } from "@/shared/ui/loading-state";
import { PageHeader } from "@/shared/ui/page-header";
import styles from "./security.module.css";

// An authentication redirect can prevent this segment from rendering.
export const instant = false;

async function SecuritySettings() {
  const access = await platformAccess();
  if (!access.profile) return access.blocked;
  return (
    <>
      <PageHeader
        title="Security & MFA"
        description="Manage access to your platform account."
      />
      <div className={styles.panels}>
        <section className={styles.panel} aria-labelledby="password-heading">
          <h2 id="password-heading">Change password</h2>
          <p>Updating your password signs you out of all sessions.</p>
          <ChangePasswordForm />
        </section>
        <section className={styles.panel} aria-labelledby="sessions-heading">
          <h2 id="sessions-heading">Authenticator and sessions</h2>
          <p>
            Authenticator app verification is required for every sign-in.
            Contact a platform operator if you lose access to your
            authenticator.
          </p>
          <LogoutButton allSessions label="Sign out of all sessions" />
        </section>
      </div>
    </>
  );
}

export default function SecurityPage() {
  return (
    <Suspense fallback={<LoadingState phase="workspace" />}>
      <SecuritySettings />
    </Suspense>
  );
}
