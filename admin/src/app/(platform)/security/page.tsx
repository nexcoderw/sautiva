import { Suspense } from "react";
import { ChangePasswordForm } from "@/features/auth/change-password-form";
import { LogoutButton } from "@/features/auth/logout-button";
import { SecurityTabs } from "@/features/auth/security-tabs";
import { platformAccess } from "@/features/platform/access";
import { LoadingState } from "@/shared/ui/loading-state";
import { Icon } from "@/shared/ui/icon";
import styles from "./security.module.css";

// An authentication redirect can prevent this segment from rendering.
export const instant = false;

async function SecuritySettings() {
  const access = await platformAccess();
  if (!access.profile) return access.blocked;
  return (
    <div className={styles.workspace}>
      <header className={styles.hero}>
        <span className={styles.heroIcon}>
          <Icon name="security" size={26} />
        </span>
        <div className={styles.heroCopy}>
          <h1>Security &amp; MFA</h1>
          <p>Manage your password, authenticator app, and active sessions.</p>
        </div>
      </header>

      <SecurityTabs
        panels={{
          password: (
            <section className={styles.panel} aria-labelledby="password-heading">
              <div className={styles.panelHeader}>
                <span className={styles.panelIcon}>
                  <Icon name="key" />
                </span>
                <div>
                  <h2 id="password-heading">Change password</h2>
                  <p>Verify your current password to set a new one.</p>
                </div>
              </div>
              <ChangePasswordForm />
            </section>
          ),
          authenticator: (
            <section
              className={styles.panel}
              aria-labelledby="authenticator-heading"
            >
              <div className={styles.panelHeader}>
                <span className={styles.panelIcon}>
                  <Icon name="check" />
                </span>
                <div>
                  <h2 id="authenticator-heading">Authenticator app</h2>
                  <p>
                    Sign-in requires a fresh code from your authenticator app.
                  </p>
                </div>
              </div>
              <p className={styles.support}>
                Contact a platform operator if you lose access to your
                authenticator.
              </p>
            </section>
          ),
          sessions: (
            <section
              className={styles.panel}
              aria-labelledby="sessions-heading"
            >
              <div className={styles.panelHeader}>
                <span className={styles.panelIcon}>
                  <Icon name="logout" />
                </span>
                <div>
                  <h2 id="sessions-heading">Active sessions</h2>
                  <p>Sign out of the platform on every device.</p>
                </div>
              </div>
              <LogoutButton allSessions label="Sign out of all sessions" />
            </section>
          ),
        }}
      />
    </div>
  );
}

export default function SecurityPage() {
  return (
    <Suspense fallback={<LoadingState phase="workspace" />}>
      <SecuritySettings />
    </Suspense>
  );
}
