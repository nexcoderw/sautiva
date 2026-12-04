import { Suspense } from "react";
import { platformAccess } from "@/features/platform/access";
import { Icon } from "@/shared/ui/icon";
import { LoadingState } from "@/shared/ui/loading-state";
import styles from "./page.module.css";

// An authentication redirect can prevent this segment from rendering.
export const instant = false;

async function AccountLanding() {
  const access = await platformAccess();
  if (!access.profile) return access.blocked;
  return (
    <section className={styles.workspace} aria-labelledby="dashboard-title">
      <section className={styles.welcome}>
        <div className={styles.status}>
          <Icon name="check" /> Verified platform session
        </div>
        <h1 id="dashboard-title">
          Welcome back, {access.profile.displayName}.
        </h1>
        <p>You&apos;re signed in to Sautiva Platform Administration.</p>
        <p className={styles.account}>{access.profile.email}</p>
      </section>
    </section>
  );
}

export default function DashboardPage() {
  return (
    <Suspense fallback={<LoadingState phase="workspace" />}>
      <AccountLanding />
    </Suspense>
  );
}
