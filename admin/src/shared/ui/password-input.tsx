"use client";

import { useState } from "react";
import { Icon } from "./icon";
import { IconButton } from "./icon-button";
import { Input, type InputProps } from "./input";

type PasswordInputProps = Omit<InputProps, "icon" | "trailingAction" | "type">;

export function PasswordInput({
  id,
  label,
  disabled,
  ...props
}: PasswordInputProps) {
  const [visible, setVisible] = useState(false);

  return (
    <Input
      {...props}
      id={id}
      label={label}
      autoCapitalize="none"
      autoCorrect="off"
      spellCheck={false}
      disabled={disabled}
      type={visible ? "text" : "password"}
      icon={<Icon name="lock" />}
      trailingAction={
        <IconButton
          icon={visible ? "eye-off" : "eye"}
          label={`${visible ? "Hide" : "Show"} ${label.toLowerCase()}`}
          aria-controls={id}
          disabled={disabled}
          onClick={() => setVisible((current) => !current)}
        />
      }
    />
  );
}
