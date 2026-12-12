"use client";

import { useState, useTransition, type FormEvent } from "react";
import { acceptOwnerEnrollment, sendOwnerCode, startOwnerEnrollment, verifyOwnerCredentials } from "./enrollment-actions";
import styles from "./owner-enrollment.module.css";

interface Enrollment {
  challengeToken: string;
  organizationName: string;
  invitedDisplayName: string;
  nextStep: "register" | "sign_in";
}

export function OwnerEnrollment() {
  const [enrollment, setEnrollment] = useState<Enrollment | null>(null);
  const [credentialsVerified, setCredentialsVerified] = useState(false);
  const [codeSent, setCodeSent] = useState(false);
  const [accepted, setAccepted] = useState("");
  const [error, setError] = useState("");
  const [pending, run] = useTransition();

  function openInvitation() {
    setError("");
    run(async () => {
      const hash = new URLSearchParams(window.location.hash.slice(1));
      const result = await startOwnerEnrollment({ invitationToken: hash.get("token") });
      if ("error" in result) setError(result.error);
      else {
        window.history.replaceState(null, "", window.location.pathname);
        setEnrollment(result.data);
      }
    });
  }

  function verifyCredentials(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!enrollment) return;
    const values = new FormData(event.currentTarget);
    if (enrollment.nextStep === "register" && values.get("password") !== values.get("confirmation")) {
      setError("Passwords must match.");
      return;
    }
    setError("");
    run(async () => {
      const result = await verifyOwnerCredentials({
        challengeToken: enrollment.challengeToken,
        password: values.get("password"),
      });
      if ("error" in result) setError(result.error);
      else {
        setEnrollment({ ...enrollment, challengeToken: result.data.challengeToken });
        setCredentialsVerified(true);
      }
    });
  }

  function emailCode() {
    if (!enrollment) return;
    setError("");
    run(async () => {
      const result = await sendOwnerCode({ challengeToken: enrollment.challengeToken });
      if ("error" in result) setError(result.error);
      else setCodeSent(true);
    });
  }

  function acceptInvitation(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!enrollment) return;
    const values = new FormData(event.currentTarget);
    setError("");
    run(async () => {
      const result = await acceptOwnerEnrollment({
        challengeToken: enrollment.challengeToken,
        code: values.get("code"),
      });
      if ("error" in result) setError(result.error);
      else {
        setEnrollment(null);
        setAccepted(result.data.organizationName);
      }
    });
  }

  return (
    <main className={styles.page}>
      <section className={styles.card} aria-labelledby="invitation-title">
        <h1 id="invitation-title">{accepted ? "Invitation accepted" : "Organization owner invitation"}</h1>
        {accepted ? (
          <p>You’re now a verified owner of {accepted}. Your platform administrator can activate the organization.</p>
        ) : enrollment ? (
          <>
            <p>{enrollment.invitedDisplayName}, verify your email to become an owner of {enrollment.organizationName}.</p>
            {!credentialsVerified ? (
              <form className={styles.form} onSubmit={verifyCredentials}>
                <label>
                  {enrollment.nextStep === "register" ? "Create password" : "Current password"}
                  <input required name="password" type="password" maxLength={128} minLength={enrollment.nextStep === "register" ? 8 : 1} autoComplete={enrollment.nextStep === "register" ? "new-password" : "current-password"} />
                </label>
                {enrollment.nextStep === "register" && (
                  <label>
                    Confirm password
                    <input required name="confirmation" type="password" minLength={8} maxLength={128} autoComplete="new-password" />
                  </label>
                )}
                <button type="submit" disabled={pending}>Continue</button>
              </form>
            ) : codeSent ? (
              <form className={styles.form} onSubmit={acceptInvitation}>
                <label>
                  Email verification code
                  <input required name="code" inputMode="numeric" pattern="[0-9]{6}" maxLength={6} autoComplete="one-time-code" />
                </label>
                <button type="submit" disabled={pending}>Accept invitation</button>
                <button className={styles.secondary} type="button" disabled={pending} onClick={emailCode}>Request another email code</button>
              </form>
            ) : (
              <button type="button" disabled={pending} onClick={emailCode}>Email me a verification code</button>
            )}
          </>
        ) : (
          <button type="button" disabled={pending} onClick={openInvitation}>Continue with invitation</button>
        )}
        {error && <p className={styles.error} role="alert">{error}</p>}
      </section>
    </main>
  );
}
