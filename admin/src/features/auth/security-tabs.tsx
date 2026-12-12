"use client";

import { useId, useState, type ReactNode } from "react";
import { SegmentedTabList } from "@/shared/ui/segmented-tab-list";

const tabs = [
  { key: "password", label: "Password", icon: "key" },
  { key: "authenticator", label: "Authenticator app", icon: "security" },
  { key: "sessions", label: "Active sessions", icon: "logout" },
] as const;

type SecurityTab = (typeof tabs)[number]["key"];

export function SecurityTabs({
  panels,
}: {
  panels: Record<SecurityTab, ReactNode>;
}) {
  const id = useId();
  const [active, setActive] = useState<SecurityTab>("password");

  return (
    <>
      <SegmentedTabList<SecurityTab>
        id={id}
        label="Security settings"
        tabs={tabs}
        active={active}
        onSelect={setActive}
        activeTone="primary"
      />
      {tabs.map(({ key }) => (
        <div
          key={key}
          id={`${id}-${key}`}
          role="tabpanel"
          aria-labelledby={`${id}-${key}-tab`}
          hidden={key !== active}
          tabIndex={0}
        >
          {panels[key]}
        </div>
      ))}
    </>
  );
}
