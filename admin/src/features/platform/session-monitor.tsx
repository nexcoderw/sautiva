"use client";

import { useEffect } from "react";
import { browserSessionTimeout } from "@/features/auth/request-timeouts";

export function SessionMonitor() {
  useEffect(() => {
    let controller: AbortController | undefined;

    async function verify() {
      if (document.visibilityState !== "visible" || controller) return;
      const request = new AbortController();
      controller = request;
      try {
        const response = await fetch("/api/auth/session", {
          cache: "no-store",
          signal: AbortSignal.any([
            request.signal,
            AbortSignal.timeout(browserSessionTimeout),
          ]),
        });
        if (request.signal.aborted) return;
        if (response.status === 401) window.location.replace("/login");
        else if (!response.ok) window.location.reload();
      } catch {
        // The next protected navigation verifies the session on the server.
      } finally {
        if (controller === request) controller = undefined;
      }
    }

    function restore(event: PageTransitionEvent) {
      if (event.persisted) window.location.reload();
    }

    document.addEventListener("visibilitychange", verify);
    window.addEventListener("pageshow", restore);
    return () => {
      controller?.abort();
      document.removeEventListener("visibilitychange", verify);
      window.removeEventListener("pageshow", restore);
    };
  }, []);

  return null;
}
