"use client";

import { useEffect } from "react";
import { usePathname } from "next/navigation";

export function SessionMonitor() {
  const path = usePathname();

  useEffect(() => {
    const controller = new AbortController();
    let checking = false;

    async function check() {
      if (checking || document.visibilityState !== "visible") return;
      checking = true;
      try {
        const result = await fetch("/api/auth/session", {
          cache: "no-store",
          signal: controller.signal,
        });
        if (!controller.signal.aborted && [401, 403].includes(result.status))
          window.location.replace("/login");
      } catch {
        // The next check can recover from an interrupted connection.
      } finally {
        checking = false;
      }
    }

    void check();
    const poll = window.setInterval(check, 60_000);
    document.addEventListener("visibilitychange", check);
    window.addEventListener("focus", check);
    return () => {
      controller.abort();
      window.clearInterval(poll);
      document.removeEventListener("visibilitychange", check);
      window.removeEventListener("focus", check);
    };
  }, [path]);

  return null;
}
