"use client";

import { useLayoutEffect, useRef, type KeyboardEvent } from "react";
import { Icon, type IconName } from "./icon";
import styles from "./segmented-tab-list.module.css";

type Tab<Key extends string> = {
  key: Key;
  label: string;
  icon: IconName;
  disabled?: boolean;
  title?: string;
};

export function SegmentedTabList<Key extends string>({
  id,
  label,
  tabs,
  active,
  onSelect,
  autoFocus = false,
  activeTone = "surface",
}: {
  id: string;
  label: string;
  tabs: readonly Tab<Key>[];
  active: Key;
  onSelect: (key: Key) => void;
  autoFocus?: boolean;
  activeTone?: "surface" | "primary";
}) {
  const navigationRef = useRef<HTMLDivElement>(null);

  useLayoutEffect(() => {
    const navigation = navigationRef.current;
    if (!navigation) return;
    const tab = navigation.querySelector<HTMLElement>('[aria-selected="true"]');
    if (!tab) return;

    const place = () => {
      navigation.style.setProperty("--pill-x", `${tab.offsetLeft}px`);
      navigation.style.setProperty("--pill-y", `${tab.offsetTop}px`);
      navigation.style.setProperty("--pill-w", `${tab.offsetWidth}px`);
      navigation.style.setProperty("--pill-h", `${tab.offsetHeight}px`);
      navigation.setAttribute("data-placed", "");
    };

    place();
    const frame = requestAnimationFrame(() => {
      navigation.setAttribute("data-ready", "");
    });
    const observer = new ResizeObserver(place);
    observer.observe(navigation);
    for (const button of navigation.querySelectorAll("button")) {
      observer.observe(button);
    }
    return () => {
      cancelAnimationFrame(frame);
      observer.disconnect();
    };
  }, [active, tabs.length]);

  function move(event: KeyboardEvent<HTMLButtonElement>) {
    if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) {
      return;
    }

    const buttons = Array.from(
      navigationRef.current?.querySelectorAll<HTMLButtonElement>(
        '[role="tab"]:not(:disabled)',
      ) ?? [],
    );
    if (!buttons.length) return;
    const index = buttons.indexOf(event.currentTarget);
    let target: number;
    switch (event.key) {
      case "Home":
        target = 0;
        break;
      case "End":
        target = buttons.length - 1;
        break;
      case "ArrowLeft":
        target = (index - 1 + buttons.length) % buttons.length;
        break;
      case "ArrowRight":
        target = (index + 1) % buttons.length;
        break;
      default:
        return;
    }
    event.preventDefault();
    buttons[target]?.focus();
  }

  return (
    <div
      ref={navigationRef}
      className={styles.navigation}
      data-active-tone={activeTone}
      role="tablist"
      aria-label={label}
    >
      <span className={styles.pill} aria-hidden="true" />
      {tabs.map(({ key, label, icon, disabled, title }) => (
        <button
          key={key}
          id={`${id}-${key}-tab`}
          type="button"
          className={styles.tab}
          role="tab"
          aria-selected={active === key}
          aria-controls={`${id}-${key}`}
          tabIndex={active === key ? 0 : -1}
          disabled={disabled}
          title={title}
          onClick={() => onSelect(key)}
          onKeyDown={move}
          data-autofocus={autoFocus && active === key ? "" : undefined}
        >
          <Icon name={icon} size={18} />
          <span>{label}</span>
        </button>
      ))}
    </div>
  );
}
