"use client";

import { useRef, useState, useTransition, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import { Button } from "@/shared/ui/button";
import { Dialog } from "@/shared/ui/dialog";
import { Icon } from "@/shared/ui/icon";
import { useToast } from "@/shared/ui/toast";
import {
  activateOrganizationAction,
  suspendOrganizationAction,
} from "@/features/organization/lifecycle-actions";
import { lifecycleAvailability } from "@/features/organization/lifecycle";
import type { Organization } from "@/features/organization/contracts";
import styles from "./organization-lifecycle.module.css";

export function OrganizationLifecycle({
  organization,
  permissions,
  onRefresh,
  onInteractionChange,
  disabled = false,
  inFooter = false,
  children,
}: {
  organization: Organization;
  disabled?: boolean;
  permissions: string[];
  onRefresh?: () => void;
  onInteractionChange?: (open: boolean) => void;
  inFooter?: boolean;
  children?: ReactNode;
}) {
  const router = useRouter();
  const toast = useToast();
  const locked = useRef(false);
  const [pending, startTransition] = useTransition();
  const [trigger, setTrigger] = useState<{
    element: HTMLElement;
    activating: boolean;
    updatedAt: string;
  } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const availability = lifecycleAvailability(organization.status, permissions);
  const activating = trigger?.activating ?? availability.canActivate;
  const actionLabel = activating
    ? "Activate organization"
    : "Suspend organization";
  const actionVariant = activating ? "primary" : "danger";
  const actionIcon = <Icon name={activating ? "check" : "lock"} />;

  function close() {
    if (locked.current) return;
    setTrigger(null);
    onInteractionChange?.(false);
    if (error) refresh();
  }

  function refresh() {
    setTrigger(null);
    onInteractionChange?.(false);
    if (onRefresh) onRefresh();
    else startTransition(() => router.refresh());
  }

  function confirm() {
    if (!trigger || locked.current || error) return;
    locked.current = true;
    startTransition(async () => {
      try {
        const action = trigger.activating
          ? activateOrganizationAction
          : suspendOrganizationAction;
        const result = await action({
          id: organization.id,
          updatedAt: trigger.updatedAt,
        });
        if (result.kind === "unauthenticated") {
          router.replace("/login?expired=1&next=%2Forganizations");
          return;
        }
        if (result.kind === "success") {
          toast.success(
            trigger.activating
              ? "Organization activated."
              : "Organization suspended successfully.",
          );
          refresh();
        } else {
          setError(result.problem.message);
          toast.error(result.problem.message);
        }
      } catch {
        const message =
          "We couldn't confirm the change. Refresh the organization to check its status before trying again.";
        setError(message);
        toast.error(message);
      } finally {
        locked.current = false;
      }
    });
  }

  return (
    <section className={styles.lifecycle} aria-label="Organization lifecycle">
      {availability.unavailable && (
        <p className={styles.note}>{availability.unavailable}</p>
      )}
      {(availability.canActivate || availability.canSuspend || children) && (
        <div className={inFooter ? styles.footerActions : styles.trigger}>
          {(availability.canActivate || availability.canSuspend) && (
            <Button
              size={inFooter ? "sm" : "md"}
              variant={actionVariant}
              icon={actionIcon}
              disabled={pending || disabled}
              onClick={(event) => {
                setError(null);
                setTrigger({
                  element: event.currentTarget,
                  activating: availability.canActivate,
                  updatedAt: organization.updatedAt,
                });
                onInteractionChange?.(true);
              }}
            >
              {actionLabel}
            </Button>
          )}
          {children}
        </div>
      )}
      {trigger && (
        <Dialog
          title={`${activating ? "Activate" : "Suspend"} ${organization.name}?`}
          description={
            activating
              ? "Activate this organization after its owner has accepted the invitation and verified their email."
              : "Suspending this organization prevents ordinary organization access. Reactivation is currently unavailable."
          }
          returnFocus={trigger.element}
          dismissible={!pending}
          onClose={close}
          size="small"
        >
          <div className={styles.confirmation}>
            {!activating && <p>Organization data will be retained.</p>}
            {error && (
              <p className={styles.error} role="alert">
                {error}
              </p>
            )}
            <div className={styles.actions}>
              <Button
                variant="secondary"
                icon={<Icon name="close" />}
                disabled={pending || disabled}
                onClick={close}
                data-autofocus
              >
                {error ? "Close and refresh" : "Cancel"}
              </Button>
              {!error && (
                <Button
                  variant={actionVariant}
                  icon={actionIcon}
                  pending={pending}
                  loadingLabel={
                    activating
                      ? "Activating organization…"
                      : "Suspending organization…"
                  }
                  onClick={confirm}
                >
                  {actionLabel}
                </Button>
              )}
            </div>
          </div>
        </Dialog>
      )}
    </section>
  );
}
