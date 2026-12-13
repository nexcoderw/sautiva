"use client";

import { useEffect, useRef, useState } from "react";
import { z } from "zod";
import { Button } from "@/shared/ui/button";
import { Form } from "@/shared/ui/form";
import { Icon } from "@/shared/ui/icon";
import { Input } from "@/shared/ui/input";
import { OtpInput } from "@/shared/ui/otp-input";
import { authRequest, OwnerRequestError } from "./browser";
import { PasswordInput } from "./password-input";
import styles from "./login-form.module.css";

const challenge = z.object({
  status: z.literal("email_otp_required"),
  expiresAt: z.iso.datetime(),
});
const authenticated = z.object({ status: z.literal("authenticated") });

export function LoginForm({ organization }: { organization: string }) {
  const [step, setStep] = useState<"credentials" | "code">("credentials");
  const [code, setCode] = useState("");
  const [error, setError] = useState<string>();
  const heading = useRef<HTMLHeadingElement>(null);
  const verifying = step === "code";

  useEffect(() => {
    if (verifying) heading.current?.focus();
  }, [verifying]);

  async function submit(data: FormData) {
    setError(undefined);
    try {
      if (verifying) {
        await authRequest("verify", authenticated, { code });
        window.location.replace("/");
        return;
      }

      await authRequest("login", challenge, {
        email: String(data.get("email") ?? ""),
        password: String(data.get("password") ?? ""),
      });
      setCode("");
      setStep("code");
    } catch (cause) {
      setCode("");
      if (cause instanceof OwnerRequestError) {
        setError(cause.message);
      } else {
        setError("We couldn't complete this step. Try again.");
      }
    }
  }

  return (
    <section className={styles.login}>
      <header className={styles.header}>
        <h1 ref={heading} tabIndex={-1}>
          {verifying ? "Enter your email code" : "Sign in to your organization"}
        </h1>
        <p>
          {verifying
            ? "Enter the six-digit code we sent to your email. It expires within five minutes."
            : `Use your organization email and password for ${organization}.`}
        </p>
      </header>
      {error && (
        <p role="alert" className={styles.problem}>
          {error}
        </p>
      )}
      <Form key={step} onSubmitAction={submit} className={styles.form}>
        {verifying ? (
          <OtpInput
            id="owner-code"
            label="Email code"
            name="code"
            value={code}
            onValueChange={setCode}
            autoSubmit={false}
            required
          />
        ) : (
          <>
            <Input
              id="owner-email"
              name="email"
              label="Email"
              type="email"
              placeholder="you@company.com"
              autoComplete="username"
              maxLength={254}
              required
            />
            <PasswordInput
              id="owner-password"
              name="password"
              label="Password"
              placeholder="Enter your password"
              autoComplete="current-password"
              maxLength={128}
              required
            />
          </>
        )}
        <Button
          type="submit"
          icon={verifying ? undefined : <Icon name="email" />}
          disabled={verifying && code.length !== 6}
        >
          {verifying ? "Verify email code" : "Send email code"}
        </Button>
        {verifying && (
          <Button
            variant="secondary"
            onClick={() => {
              setStep("credentials");
              setCode("");
              setError(undefined);
            }}
          >
            Back to sign-in
          </Button>
        )}
      </Form>
    </section>
  );
}
