"use client";

import { useState } from "react";
import { Icon } from "@/shared/ui/icon";
import { Input, type InputProps } from "@/shared/ui/input";
import styles from "./login-form.module.css";

export function PasswordInput({
  id,
  name,
  ...props
}: Omit<InputProps, "type" | "icon" | "trailingAction">) {
  const [visible, setVisible] = useState(false);
  const field = name === "confirmation" ? "password confirmation" : "password";
  return (
    <Input
      {...props}
      id={id}
      name={name}
      type={visible ? "text" : "password"}
      icon={<Icon name="lock" />}
      trailingAction={
        <button
          type="button"
          className={styles.visibility}
          aria-label={`${visible ? "Hide" : "Show"} ${field}`}
          aria-pressed={visible}
          aria-controls={id}
          onClick={() => setVisible((current) => !current)}
        >
          <Icon name={visible ? "eye-off" : "eye"} />
        </button>
      }
    />
  );
}
