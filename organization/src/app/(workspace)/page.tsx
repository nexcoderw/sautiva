import { Suspense } from "react";
import { getOwnerSession } from "@/features/auth/session.server";
import { Icon } from "@/shared/ui/icon";
import { LoadingState } from "@/shared/ui/loading-state";
import styles from "./page.module.css";

export const instant = false;

async function Dashboard() {
  const result = await getOwnerSession();
  if (result.kind !== "authenticated") return null;
  const {
    displayName,
    email,
    organizations: [organization],
  } = result.session;
  return (
    <section className={styles.welcome}>
      <div className={styles.status}>
        <Icon name="check" /> Verified organization session
      </div>
      <h1>Welcome back, {displayName}.</h1>
      <p>You’re signed in to the Sautiva Organization Portal.</p>
      <p className={styles.account}>{email}</p>
      <div className={styles.note}>
        <Icon name="branches" />
        <div>
          <h2>{organization.name}</h2>
          <p>Organization owner</p>
        </div>
      </div>
    </section>
  );
}

export default function Page() {
  return (
    <Suspense fallback={<LoadingState phase="workspace" />}>
      <Dashboard />
    </Suspense>
  );
}
