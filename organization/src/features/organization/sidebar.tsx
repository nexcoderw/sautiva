"use client";

import { useLayoutEffect, useRef, type CSSProperties } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { navigationGroups } from "./navigation-links";
import { Icon } from "@/shared/ui/icon";
import styles from "./sidebar.module.css";

export function Sidebar({
  open,
  onNavigate,
}: {
  open: boolean;
  onNavigate: () => void;
}) {
  const pathname = usePathname();
  const panelRef = useRef<HTMLDivElement>(null);
  const trackRef = useRef<HTMLDivElement>(null);

  // Slides one shared highlight to the active link. Positions go straight to CSS
  // variables on the track, so there is no extra render and no layout flash.
  useLayoutEffect(() => {
    const track = trackRef.current;
    if (!track) return;
    const panel = panelRef.current;
    const active = track.querySelector<HTMLElement>("[data-active]");
    const item = active?.closest("li");

    function place() {
      if (!track) return;
      if (!active || !item) {
        track.removeAttribute("data-has-active");
        return;
      }
      track.style.setProperty(
        "--indicator-y",
        `${item.offsetTop + active.offsetTop}px`,
      );
      track.style.setProperty("--indicator-h", `${active.offsetHeight}px`);
      track.setAttribute("data-has-active", "");
    }

    place();
    if (active && panel) {
      const link = active.getBoundingClientRect();
      const viewport = panel.getBoundingClientRect();
      if (link.top < viewport.top) panel.scrollTop += link.top - viewport.top;
      else if (link.bottom > viewport.bottom)
        panel.scrollTop += link.bottom - viewport.bottom;
    }
    // Enable the slide transition only after the first placement, so it doesn't animate in from 0.
    const frame = requestAnimationFrame(() =>
      track.setAttribute("data-ready", ""),
    );
    const observer = new ResizeObserver(place);
    observer.observe(track);
    return () => {
      cancelAnimationFrame(frame);
      observer.disconnect();
    };
  }, [pathname, open]);

  return (
    <aside
      className={styles.sidebar}
      id="organization-sidebar"
      data-open={open || undefined}
      aria-label="Organization sidebar"
    >
      <div className={styles.panel} ref={panelRef}>
        <nav aria-label="Organization navigation">
          <div className={styles.track} ref={trackRef}>
            <span className={styles.indicator} aria-hidden="true" />
            {navigationGroups.map((group, groupIndex) => (
              <div className={styles.group} key={group.label}>
                <p
                  className={styles.heading}
                  id={`organization-nav-${groupIndex}`}
                >
                  {group.label}
                </p>
                <ul
                  className={styles.links}
                  role="list"
                  aria-labelledby={`organization-nav-${groupIndex}`}
                >
                  {group.links.map(({ href, icon, label }, index) => {
                    const active =
                      pathname === href ||
                      (href !== "/" && pathname.startsWith(`${href}/`));

                    return (
                      <li
                        key={href}
                        className={styles.item}
                        style={{ "--i": index } as CSSProperties}
                      >
                        <Link
                          className={styles.link}
                          href={href}
                          prefetch={false}
                          aria-current={active ? "page" : undefined}
                          data-active={active || undefined}
                          onNavigate={onNavigate}
                        >
                          <span className={styles.icon} aria-hidden="true">
                            <Icon name={icon} />
                          </span>
                          <span className={styles.label}>{label}</span>
                        </Link>
                      </li>
                    );
                  })}
                </ul>
              </div>
            ))}
          </div>
        </nav>
      </div>
    </aside>
  );
}
