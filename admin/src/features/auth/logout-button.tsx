"use client";

import { useState } from "react";
import { Button, type ButtonProps } from "@/shared/ui/button";
import { Icon } from "@/shared/ui/icon";
import { postAuth } from "./browser";
import styles from "./logout-button.module.css";

export function LogoutButton({
  label = "Sign out",
  icon = <Icon name="logout" />,
  size,
  allSessions = false,
}: Pick<ButtonProps, "icon" | "size"> & {
  label?: string;
  allSessions?: boolean;
}) {
  const [error, setError] = useState<string>();

  return (
    <div className={styles.action}>
      <Button
        variant="secondary"
        size={size}
        icon={icon}
        loadingLabel="Signing out…"
        onClick={async () => {
          setError(undefined);
          const result = await postAuth(allSessions ? "logout-all" : "logout");
          if (result.ok) window.location.replace("/login");
          else setError(result.message);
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
