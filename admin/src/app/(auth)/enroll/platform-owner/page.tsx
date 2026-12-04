import Link from "next/link";
import styles from "@/features/auth/login-form.module.css";

export default function PlatformEnrollmentPage() {
  return (
    <div className={styles.login}>
      <header className={styles.header}>
        <h1>Platform enrollment</h1>
        <p>
          Ask a platform operator to provision your account and enroll your
          authenticator. Once enrollment is complete, sign in with your password
          and authenticator code.
        </p>
      </header>
      <div className={styles.secondaryActions}>
        <Link className={styles.link} href="/login">
          Back to sign in
        </Link>
      </div>
    </div>
  );
}
