import type { IconName } from "@/shared/ui/icon";

export const navigationGroups: readonly {
  label: string;
  links: readonly { label: string; href: string; icon: IconName }[];
}[] = [
  {
    label: "Workspace",
    links: [{ label: "Dashboard", href: "/", icon: "dashboard" }],
  },
];
