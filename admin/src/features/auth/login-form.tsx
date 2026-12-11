"use client";

import { useRef, useState } from "react";
import { Button } from "@/shared/ui/button";
import { Form } from "@/shared/ui/form";
import { Icon } from "@/shared/ui/icon";
import { Input } from "@/shared/ui/input";
import { PasswordInput } from "@/shared/ui/password-input";
import { postAuth } from "./browser";
import { loginInput } from "./contracts";
import styles from "./login-form.module.css";

export function LoginForm() {
  const [problem, setProblem] = useState<string>();
  const [fields, setFields] = useState<{
    email?: string;
    password?: string;
  }>({});
  const email = useRef<HTMLInputElement>(null);
  const password = useRef<HTMLInputElement>(null);
  async function submit(data: FormData) {
    setProblem(undefined);
    const input = loginInput.safeParse({
      email: data.get("email"),
      password: data.get("password"),
    });
    if (!input.success) {
      const errors = input.error.flatten().fieldErrors;
      setFields({
        email: errors.email && "Enter a valid email address.",
        password: errors.password && "Enter your password.",
      });
      (errors.email ? email.current : password.current)?.focus();
      return;
    }
    setFields({});
    const result = await postAuth("login", input.data);
    if (result.ok) {
      if (password.current) password.current.value = "";
      window.location.replace("/verify");
      return;
    }
    setProblem(result.message);
  }

  return (
    <div className={styles.login}>
      <header className={styles.header}>
        <h1>Welcome back</h1>
        <p>Sign in to your Sautiva administration workspace.</p>
      </header>
      {problem && (
        <p role="alert" className={styles.problem}>
          <Icon name="warning" />
          {problem}
        </p>
      )}
      <Form className={styles.form} noValidate onSubmitAction={submit}>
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
        <PasswordInput
          id="login-password"
          name="password"
          label="Password"
          autoComplete="current-password"
          placeholder="Enter your password"
          required
          maxLength={128}
          error={fields.password}
          ref={password}
        />
        <Button
          type="submit"
          fullWidth
          loadingLabel="Checking credentials…"
          icon={<Icon name="login" />}
        >
          Continue
        </Button>
      </Form>
    </div>
  );
}
