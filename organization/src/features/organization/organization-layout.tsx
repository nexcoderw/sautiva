"use client";

import { usePathname } from "next/navigation";
import { useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import type { OwnerSession } from "@/features/auth/contracts";
import { Navbar } from "./navbar";
import { Sidebar } from "./sidebar";
import styles from "./organization-layout.module.css";

export function OrganizationLayout({
  children,
  session,
}: {
  children: ReactNode;
  session: OwnerSession;
}) {
  const pathname = usePathname();
  const [openPath, setOpenPath] = useState<string | null>(null);
  const menuButton = useRef<HTMLButtonElement>(null);
  const main = useRef<HTMLElement>(null);
  const navigationOpen = openPath === pathname;

  function closeNavigation(restoreFocus = false) {
    setOpenPath(null);
    if (restoreFocus) {
      requestAnimationFrame(() => menuButton.current?.focus());
    }
  }

  function toggleNavigation() {
    if (navigationOpen) {
      closeNavigation();
      return;
    }
    setOpenPath(pathname);
    requestAnimationFrame(() => {
      document.querySelector<HTMLElement>("#organization-sidebar a")?.focus();
    });
  }

  function handleKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (event.key === "Escape" && navigationOpen) {
      event.preventDefault();
      closeNavigation(true);
    }
  }

  return (
    <div className={styles.shell} onKeyDown={handleKeyDown}>
      <Navbar
        displayName={session.displayName}
        email={session.email}
        navigationOpen={navigationOpen}
        menuButtonRef={menuButton}
        onToggleNavigation={toggleNavigation}
      />
      <div className={styles.body}>
        {navigationOpen && (
          <button
            className={styles.backdrop}
            type="button"
            tabIndex={-1}
            aria-label="Close navigation menu"
            onClick={() => closeNavigation(true)}
          />
        )}
        <Sidebar
          open={navigationOpen}
          onNavigate={() => {
            closeNavigation();
            requestAnimationFrame(() => main.current?.focus());
          }}
        />
        <main className={styles.content} ref={main} tabIndex={-1}>
          {children}
        </main>
      </div>
    </div>
  );
}
