"use client";

import { useState, type ReactNode } from "react";
import { Button, type ButtonProps } from "@/shared/ui/button";
import { Icon } from "@/shared/ui/icon";
import { endSession } from "./browser";
import styles from "./logout-button.module.css";

export function LogoutButton({
  label = "Sign out",
  disabled,
  fullWidth = false,
  icon,
  size,
}: {
  label?: string;
  disabled?: boolean;
  fullWidth?: boolean;
  icon?: ReactNode;
  size?: ButtonProps["size"];
}) {
  const [error, setError] = useState<string>();
  return (
    <div className={styles.action} data-full-width={fullWidth || undefined}>
      <Button
        variant="secondary"
        disabled={disabled}
        fullWidth={fullWidth}
        loadingLabel="Signing out…"
        icon={icon ?? <Icon name="arrow-right" />}
        size={size}
        onClick={async () => {
          setError(undefined);
          try {
            await endSession();
            window.location.replace("/login");
          } catch (error: unknown) {
            setError(
              error instanceof Error
                ? error.message
                : "We couldn't confirm sign-out. Please try again.",
            );
          }
        }}
      >
        {label}
      </Button>
      {error && (
        <p className={styles.error} role="alert">
          {error}
        </p>
      )}
    </div>
  );
}
