"use client";

import { useId, useState } from "react";
import { Button } from "@/shared/ui/button";
import { Dialog } from "@/shared/ui/dialog";
import { Icon } from "@/shared/ui/icon";
import { SegmentedTabList } from "@/shared/ui/segmented-tab-list";
import { lifecycleAvailability } from "@/features/organization/lifecycle";
import { OWNER_PERMISSIONS } from "@/features/organization/owner-invitations";
import type { Organization } from "@/features/organization/contracts";
import { OrganizationOverview } from "./organization-overview";
import { OrganizationLifecycle } from "./organization-lifecycle";
import { OrganizationOwnerInvitations } from "./organization-owner-invitations";
import styles from "./organization-details.module.css";

export function OrganizationDetails({
  organization,
  returnFocus,
  onClose,
  onEdit,
  permissions,
  onRefresh,
}: {
  organization: Organization;
  returnFocus?: HTMLElement | null;
  onClose: () => void;
  onEdit?: () => void;
  permissions: string[];
  onRefresh: () => void;
}) {
  const id = useId();
  const [busy, setBusy] = useState(false);
  const [tab, setTab] = useState<"details" | "owner">("details");
  const canReadOwner = permissions.includes(OWNER_PERMISSIONS.read);
  const ownerSelected = canReadOwner && tab === "owner";
  const lifecycle = lifecycleAvailability(organization.status, permissions);
  const showLifecycle =
    !ownerSelected &&
    (lifecycle.canActivate || lifecycle.canSuspend || lifecycle.unavailable);
  const edit = onEdit ? (
    <Button
      size="sm"
      variant="secondary"
      icon={<Icon name="edit" />}
      aria-label="Edit organization"
      onClick={onEdit}
      disabled={busy}
    >
      Edit
    </Button>
  ) : null;

  return (
    <Dialog
      title={
        <span className={styles.title}>
          <span className={styles.titleIcon} aria-hidden="true">
            <Icon name="building" />
          </span>
          <span>{organization.name}</span>
        </span>
      }
      size="large"
      returnFocus={returnFocus}
      onClose={onClose}
      dismissible={!busy}
      footer={
        showLifecycle ? (
          <OrganizationLifecycle
            organization={organization}
            permissions={permissions}
            onRefresh={onRefresh}
            onInteractionChange={setBusy}
            inFooter
          >
            {edit}
          </OrganizationLifecycle>
        ) : edit ? (
          <div className={styles.edit}>{edit}</div>
        ) : undefined
      }
    >
      <div className={styles.details}>
        <SegmentedTabList<"details" | "owner">
          id={id}
          label="Organization views"
          active={ownerSelected ? "owner" : "details"}
          onSelect={setTab}
          autoFocus
          tabs={[
            {
              key: "details",
              label: "Organization details",
              icon: "building",
              disabled: busy,
            },
            {
              key: "owner",
              label: "Organization owner",
              icon: "users",
              disabled: busy || !canReadOwner,
              title: canReadOwner
                ? undefined
                : "You don't have permission to view owner invitations.",
            },
          ]}
        />
        <section
          id={`${id}-details`}
          role="tabpanel"
          aria-labelledby={`${id}-details-tab`}
          hidden={ownerSelected}
          tabIndex={0}
          className={styles.panel}
        >
          {!ownerSelected && (
            <OrganizationOverview organization={organization} />
          )}
        </section>
        <section
          id={`${id}-owner`}
          role="tabpanel"
          aria-labelledby={`${id}-owner-tab`}
          hidden={!ownerSelected}
          tabIndex={0}
          className={styles.panel}
        >
          {ownerSelected && (
            <OrganizationOwnerInvitations
              key={organization.id}
              organization={organization}
              permissions={permissions}
              onInteractionChange={setBusy}
            />
          )}
        </section>
      </div>
    </Dialog>
  );
}
