"use client";

import { useEffect, useRef, useState } from "react";
import { Button } from "@/shared/ui/button";
import { Form, useSubmissionPending } from "@/shared/ui/form";
import { Icon } from "@/shared/ui/icon";
import { Input } from "@/shared/ui/input";
import { OtpInput } from "@/shared/ui/otp-input";
import { postAuth } from "./browser";
import { loginInput } from "./contracts";
import styles from "./login-form.module.css";

export function LoginForm() {
  const [verify, setVerify] = useState(false);
  const [visible, setVisible] = useState(false);
  const [code, setCode] = useState("");
  const [problem, setProblem] = useState<string>();
  const [fields, setFields] = useState<{
    email?: string;
    password?: string;
    code?: string;
  }>({});
  const email = useRef<HTMLInputElement>(null);
  const password = useRef<HTMLInputElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    if (verify) heading.current?.focus();
  }, [verify]);

  async function submit(data: FormData) {
    setProblem(undefined);
    const input = loginInput.safeParse({
      email: data.get("email"),
      password: data.get("password"),
      totp_code: verify ? data.get("totp_code") : "000000",
    });
    if (!input.success) {
      const errors = input.error.flatten().fieldErrors;
      setFields({
        email: errors.email && "Enter a valid email address.",
        password: errors.password && "Enter your password.",
        code: errors.totp_code && "Enter a six-digit verification code.",
      });
      if (!verify) (errors.email ? email.current : password.current)?.focus();
      return;
    }
    setFields({});
    if (!verify) {
      setVisible(false);
      setVerify(true);
      return;
    }
    const result = await postAuth("login", input.data);
    setCode("");
    if (result.ok) {
      if (password.current) password.current.value = "";
      window.location.replace("/");
      return;
    }
    setProblem(result.message);
  }

  function restart() {
    setCode("");
    setProblem(undefined);
    setFields({});
    if (password.current) password.current.value = "";
    setVerify(false);
    requestAnimationFrame(() => email.current?.focus());
  }

  return (
    <div className={styles.login}>
      <header className={styles.header}>
        <h1 ref={heading} tabIndex={-1}>
          {verify ? "Verify your identity" : "Welcome back"}
        </h1>
        <p>
          {verify
            ? "Enter the six-digit code from your authenticator app."
            : "Sign in to your Sautiva administration workspace."}
        </p>
      </header>
      {problem && (
        <p role="alert" className={styles.problem}>
          <Icon name="warning" />
          {problem}
        </p>
      )}
      <Form className={styles.form} noValidate onSubmitAction={submit}>
        <div hidden={verify}>
          <div className={styles.form}>
            <Input
              id="login-email"
              name="email"
              label="Email address"
              type="email"
              autoComplete="username"
              autoCapitalize="none"
              spellCheck={false}
              placeholder="you@company.com"
              required
              maxLength={254}
              error={fields.email}
              ref={email}
            />
            <Input
              id="login-password"
              name="password"
              label="Password"
              type={visible ? "text" : "password"}
              autoComplete="current-password"
              placeholder="Enter your password"
              icon={<Icon name="lock" />}
              required
              maxLength={128}
              error={fields.password}
              ref={password}
              trailingAction={
                <button
                  type="button"
                  className={styles.visibility}
                  aria-label={visible ? "Hide password" : "Show password"}
                  aria-controls="login-password"
                  aria-pressed={visible}
                  onClick={() => setVisible(!visible)}
                >
                  <Icon name={visible ? "eye-off" : "eye"} />
                </button>
              }
            />
            {!verify && (
              <Button type="submit" fullWidth icon={<Icon name="login" />}>
                Sign in
              </Button>
            )}
          </div>
        </div>
        {verify && (
          <>
            <OtpInput
              id="login-code"
              name="totp_code"
              label="Verification code"
              value={code}
              onValueChange={setCode}
              required
              error={fields.code}
            />
            <Button
              type="submit"
              fullWidth
              loadingLabel="Verifying…"
              icon={<Icon name="check" />}
            >
              Verify and sign in
            </Button>
            <div className={styles.secondaryActions}>
              <BackButton onBack={restart} />
            </div>
          </>
        )}
      </Form>
    </div>
  );
}

function BackButton({ onBack }: { onBack: () => void }) {
  const pending = useSubmissionPending();
  return (
    <button
      type="button"
      className={styles.link}
      disabled={pending}
      onClick={onBack}
    >
      Try again with email and password
    </button>
  );
}
