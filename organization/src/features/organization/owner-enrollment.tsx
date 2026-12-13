"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { PasswordInput } from "@/features/auth/password-input";
import { Button } from "@/shared/ui/button";
import { Form } from "@/shared/ui/form";
import { Icon } from "@/shared/ui/icon";
import { Input } from "@/shared/ui/input";
import { OtpInput } from "@/shared/ui/otp-input";
import {
  acceptOwnerEnrollment,
  sendOwnerCode,
  startOwnerEnrollment,
  verifyOwnerCredentials,
} from "./enrollment-actions";
import styles from "./owner-enrollment.module.css";

type Enrollment =
  | { step: "invitation" }
  | {
      step: "credentials" | "send" | "code";
      challengeToken: string;
      organizationName: string;
      invitedDisplayName: string;
      nextStep: "register" | "sign_in";
    }
  | { step: "accepted"; organizationName: string; organizationSlug: string };

export function OwnerEnrollment() {
  const [state, setState] = useState<Enrollment>({ step: "invitation" });
  const [code, setCode] = useState("");
  const [error, setError] = useState<string>();
  const heading = useRef<HTMLHeadingElement>(null);
  const router = useRouter();
  const step = state.step;

  useEffect(() => {
    if (step !== "invitation") heading.current?.focus();
  }, [step]);

  async function submit(data: FormData) {
    setError(undefined);
    switch (state.step) {
      case "invitation": {
        const hash = new URLSearchParams(window.location.hash.slice(1));
        const result = await startOwnerEnrollment({
          invitationToken: hash.get("token"),
        });
        if ("error" in result) return setError(result.error);
        window.history.replaceState(null, "", window.location.pathname);
        setState({ ...result.data, step: "credentials" });
        break;
      }
      case "credentials": {
        const password = data.get("password");
        if (
          state.nextStep === "register" &&
          password !== data.get("confirmation")
        )
          return setError("The passwords don’t match.");
        const result = await verifyOwnerCredentials({
          challengeToken: state.challengeToken,
          password,
        });
        if ("error" in result) return setError(result.error);
        const next = { ...state, challengeToken: result.data.challengeToken };
        const sent = await sendOwnerCode({
          challengeToken: next.challengeToken,
        });
        if ("error" in sent) {
          setState({ ...next, step: "send" });
          return setError(sent.error);
        }
        setState({ ...next, step: "code" });
        break;
      }
      case "send": {
        const result = await sendOwnerCode({
          challengeToken: state.challengeToken,
        });
        if ("error" in result) return setError(result.error);
        setCode("");
        setState({ ...state, step: "code" });
        break;
      }
      case "code": {
        const result = await acceptOwnerEnrollment({
          challengeToken: state.challengeToken,
          code,
        });
        if ("error" in result) {
          setCode("");
          return setError(result.error);
        }
        setCode("");
        setState({ ...result.data, step: "accepted" });
        break;
      }
    }
  }

  const title = {
    invitation: "Organization owner invitation",
    credentials: "Set up organization access",
    send: "Verify your email",
    code: "Enter your email code",
    accepted: "Invitation accepted",
  }[step];

  return (
    <section className={styles.login}>
      <header className={styles.header}>
        <h1 ref={heading} tabIndex={-1}>
          {title}
        </h1>
        {state.step === "accepted" ? (
          <p>Sign in once {state.organizationName} is active.</p>
        ) : state.step === "code" ? (
          <p>
            Enter the six-digit code we sent to your email. It expires within
            five minutes.
          </p>
        ) : state.step === "invitation" ? (
          <p>Continue to set up access to your organization.</p>
        ) : (
          <p>Complete setup for {state.organizationName}.</p>
        )}
      </header>
      {error && (
        <p role="alert" className={styles.problem}>
          {error}
        </p>
      )}
      {state.step === "accepted" ? (
        <Button
          onClick={() =>
            router.replace(
              `/login?organization=${encodeURIComponent(state.organizationSlug)}`,
            )
          }
        >
          Go to sign-in
        </Button>
      ) : (
        <Form key={step} onSubmitAction={submit} className={styles.form}>
          {state.step === "credentials" && (
            <>
              <Input
                id="invited-name"
                label="Invited name"
                value={state.invitedDisplayName}
                readOnly
              />
              <PasswordInput
                id="invited-password"
                name="password"
                label={
                  state.nextStep === "register"
                    ? "Create password"
                    : "Current password"
                }
                autoComplete={
                  state.nextStep === "register"
                    ? "new-password"
                    : "current-password"
                }
                minLength={state.nextStep === "register" ? 8 : 1}
                maxLength={128}
                required
              />
              {state.nextStep === "register" && (
                <PasswordInput
                  id="invited-confirmation"
                  name="confirmation"
                  label="Confirm password"
                  minLength={8}
                  autoComplete="new-password"
                  maxLength={128}
                  required
                />
              )}
            </>
          )}
          {state.step === "code" && (
            <OtpInput
              id="invitation-code"
              label="Email code"
              name="code"
              value={code}
              onValueChange={setCode}
              autoSubmit={false}
              required
            />
          )}
          <Button
            type="submit"
            disabled={state.step === "code" && code.length !== 6}
            icon={
              state.step === "credentials" || state.step === "send" ? (
                <Icon name="email" />
              ) : undefined
            }
          >
            {state.step === "invitation"
              ? "Continue with invitation"
              : state.step === "code"
                ? "Accept invitation"
                : "Send email code"}
          </Button>
          {state.step === "code" && (
            <Button
              variant="secondary"
              onClick={() => setState({ ...state, step: "send" })}
            >
              Request a new code
            </Button>
          )}
        </Form>
      )}
    </section>
  );
}
