"use client";

import {
  Alert02Icon,
  ArrowRight01Icon,
  Building02Icon,
  Cancel01Icon,
  DashboardSquare01Icon,
  LockPasswordIcon,
  Logout01Icon,
  Mail01Icon,
  Menu01Icon,
  Notification01Icon,
  Settings01Icon,
  TextAlignLeftIcon,
  Tick02Icon,
  ViewIcon,
  ViewOffSlashIcon,
} from "@hugeicons/core-free-icons";
import {
  HugeiconsIcon,
  type HugeiconsIconProps,
  type IconSvgElement,
} from "@hugeicons/react";
import styles from "./icon.module.css";

const icons = {
  "arrow-right": ArrowRight01Icon,
  branches: Building02Icon,
  check: Tick02Icon,
  close: Cancel01Icon,
  dashboard: DashboardSquare01Icon,
  email: Mail01Icon,
  eye: ViewIcon,
  "eye-off": ViewOffSlashIcon,
  list: Menu01Icon,
  lock: LockPasswordIcon,
  logout: Logout01Icon,
  notifications: Notification01Icon,
  settings: Settings01Icon,
  text: TextAlignLeftIcon,
  warning: Alert02Icon,
} satisfies Record<string, IconSvgElement>;

export type IconName = keyof typeof icons;

/** Decorative by default; put an accessible name on the enclosing control. */
export function Icon({
  name,
  className = "",
  ...props
}: Omit<
  HugeiconsIconProps,
  "icon" | "altIcon" | "showAlt" | "children" | "name"
> & {
  name: IconName;
}) {
  return (
    <HugeiconsIcon
      icon={icons[name]}
      size={20}
      strokeWidth={1.7}
      aria-hidden="true"
      focusable="false"
      {...props}
      className={`${styles.icon} ${className}`}
    />
  );
}
