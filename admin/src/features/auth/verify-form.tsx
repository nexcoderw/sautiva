"use client";

import Link from "next/link";
import { useState } from "react";
import { Button } from "@/shared/ui/button";
import { Form } from "@/shared/ui/form";
import { Icon } from "@/shared/ui/icon";
import { OtpInput } from "@/shared/ui/otp-input";
import { postAuth } from "./browser";
import { verifyInput } from "./contracts";
import styles from "./login-form.module.css";

export function VerifyForm() {
  const [code, setCode] = useState("");
  const [problem, setProblem] = useState<string>();
  const [expired, setExpired] = useState(false);

  async function submit(data: FormData) {
    if (expired) return;
    const input = verifyInput.safeParse({ totp_code: data.get("totp_code") });
    if (!input.success) {
      setProblem("Enter the six-digit code from your authenticator app.");
      return;
    }
    setProblem(undefined);
    const result = await postAuth("verify", input.data);
    if (result.ok) {
      window.location.replace("/");
      return;
    }
    setCode("");
    setExpired(result.status === 410);
    setProblem(result.message);
  }

  return (
    <div className={styles.login}>
      <header className={styles.header}>
        <h1>Verify your identity</h1>
        <p>Enter the six-digit code from your authenticator app.</p>
      </header>
      {problem && (
        <p role="alert" className={styles.problem}>
          <Icon name="warning" />
          {problem}
        </p>
      )}
      {!expired && (
        <Form className={styles.form} noValidate onSubmitAction={submit}>
          <OtpInput
            id="login-code"
            name="totp_code"
            label="Verification code"
            value={code}
            onValueChange={setCode}
            required
          />
          <Button
            type="submit"
            fullWidth
            loadingLabel="Verifying code…"
            icon={<Icon name="check" />}
          >
            Verify and sign in
          </Button>
        </Form>
      )}
      <div className={styles.secondaryActions}>
        <Link className={styles.link} href="/login" prefetch={false}>
          Back to sign in
        </Link>
      </div>
    </div>
  );
}
