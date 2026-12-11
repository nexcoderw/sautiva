"use client";

import { useState } from "react";
import { Button } from "@/shared/ui/button";
import { Form } from "@/shared/ui/form";
import { Icon } from "@/shared/ui/icon";
import { PasswordInput } from "@/shared/ui/password-input";
import { postAuth } from "./browser";
import { passwordInput } from "./contracts";
import styles from "./change-password-form.module.css";

export function ChangePasswordForm() {
  const [problem, setProblem] = useState<string>();

  async function submit(data: FormData) {
    setProblem(undefined);
    const input = passwordInput.safeParse({
      current_password: data.get("current"),
      new_password: data.get("next"),
      confirm_password: data.get("confirmation"),
    });
    if (!input.success) {
      const mismatch = input.error.issues.find(
        (issue) => issue.code === "custom",
      );
      setProblem(
        mismatch?.message ??
          "Enter your current password and a new password of at least eight characters.",
      );
      return;
    }
    const result = await postAuth("change-password", input.data);
    if (result.ok) window.location.replace("/login");
    else setProblem(result.message);
  }

  return (
    <Form className={styles.form} onSubmitAction={submit}>
      <PasswordInput
        id="current-password"
        name="current"
        label="Current password"
        autoComplete="current-password"
        required
        maxLength={128}
      />
      <PasswordInput
        id="new-password"
        name="next"
        label="New password"
        autoComplete="new-password"
        hint="Use at least eight characters."
        required
        minLength={8}
        maxLength={128}
      />
      <PasswordInput
        id="confirm-password"
        name="confirmation"
        label="Confirm new password"
        autoComplete="new-password"
        required
        minLength={8}
        maxLength={128}
      />
      {problem && (
        <p role="alert" className={styles.problem}>
          <Icon name="warning" />
          {problem}
        </p>
      )}
      <div className={styles.footer}>
        <p id="password-change-note">
          Updating your password signs you out on all devices.
        </p>
        <Button
          type="submit"
          icon={<Icon name="lock" />}
          loadingLabel="Updating password…"
          aria-describedby="password-change-note"
        >
          Update password
        </Button>
      </div>
    </Form>
  );
}
