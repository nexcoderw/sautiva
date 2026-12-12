"use client";

import {
  useCallback,
  useEffect,
  useId,
  useRef,
  useState,
  useTransition,
  type CSSProperties,
} from "react";
import { useRouter } from "next/navigation";
import { Button } from "@/shared/ui/button";
import { Dialog } from "@/shared/ui/dialog";
import { Icon } from "@/shared/ui/icon";
import { StatePanel } from "@/shared/ui/state-panel";
import { useToast } from "@/shared/ui/toast";
import { ownerInvitationAction } from "@/features/organization/owner-invitation-actions";
import {
  OWNER_PERMISSIONS,
  ownerInvitationAvailability,
  deliveryLabels,
  type InvitationCommand,
  type InvitationPage,
  type OwnerInvitation,
} from "@/features/organization/owner-invitations";
import type { OwnerInvitationResult } from "@/features/organization/owner-invitation-service";
import type { Organization } from "@/features/organization/contracts";
import { OrganizationOwnerInvitationCard } from "./organization-owner-invitation-card";
import { OrganizationOwnerInviteDialog } from "./organization-owner-invite-dialog";
import styles from "./organization-owner-invitations.module.css";

type Modal =
  | { kind: "create"; trigger: HTMLElement }
  | {
      kind: "revoke" | "delivery";
      invitation: OwnerInvitation;
      trigger: HTMLElement;
      cursor?: string;
    };

type LoadedPage = InvitationPage & { cursor?: string };
type ReadMode = "reset" | "append" | "update";
const MAX_LOADED_PAGES = 20;

function mergePages(
  pages: LoadedPage[],
  loaded: LoadedPage,
  mode: ReadMode,
): LoadedPage[] {
  if (mode === "append") return [...pages, loaded];
  if (mode === "reset") return [loaded];
  const index = pages.findIndex(({ cursor }) => cursor === loaded.cursor);
  const previous = pages[index];
  if (!previous) return [loaded];
  const tail =
    previous.nextCursor === loaded.nextCursor ? pages.slice(index + 1) : [];
  return [...pages.slice(0, index), loaded, ...tail];
}

export function OrganizationOwnerInvitations({
  organization,
  permissions,
  disabled = false,
  headingLevel = 3,
  onInteractionChange,
}: {
  organization: Organization;
  permissions: string[];
  disabled?: boolean;
  headingLevel?: 2 | 3;
  onInteractionChange?: (open: boolean) => void;
}) {
  const router = useRouter();
  const toast = useToast();
  const Heading = headingLevel === 2 ? "h2" : "h3";
  const id = useId();
  const sequence = useRef(0);
  const locked = useRef(false);
  const continuing = useRef(false);
  const continuation = useRef<HTMLDivElement>(null);
  const [pending, startTransition] = useTransition();
  const [loadingMore, startLoadingMore] = useTransition();
  const [data, setData] = useState<{
    organizationId: string;
    pages: LoadedPage[];
    error?: string;
  } | null>(null);
  const [checkedAt, setCheckedAt] = useState<number | null>(null);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [modal, setModal] = useState<Modal | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [refreshRequired, setRefreshRequired] = useState(false);
  const canRead = permissions.includes(OWNER_PERMISSIONS.read);
  const eligible =
    organization.status === "PENDING" || organization.status === "ACTIVE";
  const view = data?.organizationId === organization.id ? data : null;
  const pages = view?.pages ?? [];
  const nextCursor = pages.at(-1)?.nextCursor;
  const hasMore =
    !!nextCursor &&
    pages.length < MAX_LOADED_PAGES &&
    !pages.some(({ cursor }) => cursor === nextCursor);
  const seen = new Set<string>();
  const rows = pages.flatMap(({ items, cursor }) =>
    items.flatMap((invitation) => {
      if (seen.has(invitation.id)) return [];
      seen.add(invitation.id);
      return [{ invitation, cursor }];
    }),
  );

  useEffect(() => {
    return () => {
      onInteractionChange?.(false);
    };
  }, [canRead, onInteractionChange]);

  useEffect(() => {
    if (loadingMore || !continuing.current) return;
    continuing.current = false;
    if (document.activeElement !== document.body) return;
    const target = continuation.current;
    (target?.querySelector("button") ?? target)?.focus();
  }, [loadingMore]);

  const applyRead = useCallback(
    (
      result: OwnerInvitationResult,
      cursor?: string,
      mode: ReadMode = "reset",
    ) => {
      if (result.kind === "unauthenticated") {
        router.replace("/login?expired=1&next=%2Forganizations");
      } else if (result.kind === "page") {
        const loaded = { ...result.page, cursor };
        setData((current) => ({
          organizationId: organization.id,
          pages: mergePages(
            current?.organizationId === organization.id ? current.pages : [],
            loaded,
            mode,
          ),
        }));
        setCheckedAt(Date.now());
      } else {
        const message =
          result.kind === "error"
            ? result.problem.message
            : "We couldn't load invitation information.";
        if (
          mode === "append" &&
          (result.kind !== "error" || result.problem.status !== 403)
        ) {
          setLoadError(message);
        } else {
          setData({
            organizationId: organization.id,
            pages: [],
            error: message,
          });
        }
      }
    },
    [organization.id, router],
  );

  useEffect(() => {
    if (!canRead) return;
    const request = ++sequence.current;
    let cancelled = false;
    startTransition(async () => {
      try {
        const result = await ownerInvitationAction({
          operation: "list",
          organizationId: organization.id,
        });
        if (!cancelled && sequence.current === request) applyRead(result);
      } catch {
        if (!cancelled && sequence.current === request)
          setData({
            organizationId: organization.id,
            pages: [],
            error:
              "We couldn't load invitations. Check your connection and refresh.",
          });
      }
    });
    return () => {
      cancelled = true;
    };
  }, [organization.id, canRead, applyRead, startTransition]);

  async function read(cursor?: string, mode: ReadMode = "reset") {
    const request = ++sequence.current;
    setLoadError(null);
    try {
      const result = await ownerInvitationAction({
        operation: "list",
        organizationId: organization.id,
        cursor,
      });
      if (sequence.current !== request) return;
      applyRead(result, cursor, mode);
      if (result.kind === "page") {
        if (mode === "reset") setExpandedId(null);
        setRefreshRequired(false);
      }
    } catch {
      if (sequence.current !== request) return;
      const message =
        "We couldn't load invitations. Check your connection and try again.";
      if (mode === "append") setLoadError(message);
      else
        setData({
          organizationId: organization.id,
          pages: [],
          error: message,
        });
    }
  }

  function refresh() {
    if (locked.current || loadingMore) return;
    startTransition(() => read());
  }

  function toggleInvitation(cardId: string) {
    setExpandedId((currentId) => (currentId === cardId ? null : cardId));
  }

  function open(next: Modal) {
    if (
      pending ||
      loadingMore ||
      locked.current ||
      disabled ||
      refreshRequired ||
      !pages.length
    )
      return;
    setModal(next);
    setError(null);
    onInteractionChange?.(true);
  }

  function close() {
    if (locked.current) return;
    setModal(null);
    onInteractionChange?.(false);
    if (refreshRequired) refresh();
  }

  async function mutate(command: InvitationCommand) {
    if (locked.current || refreshRequired) return;
    locked.current = true;
    const mutationSequence = sequence.current;
    try {
      const result = await ownerInvitationAction(command);
      if (sequence.current !== mutationSequence) return;
      if (result.kind === "unauthenticated") {
        router.replace("/login?expired=1&next=%2Forganizations");
        return;
      }
      if (result.kind === "error") {
        setError(result.problem.message);
        setRefreshRequired(result.refreshRequired);
        toast.error(result.problem.message);
        return;
      }
      if (result.kind === "invitation") {
        toast.success(
          command.operation === "create"
            ? "Owner invitation created. Email delivery has not been requested."
            : "Owner invitation revoked.",
        );
      } else if (result.kind === "delivery") {
        const message = deliveryLabels[result.status];
        if (result.status === "FAILED" || result.status === "UNCERTAIN")
          toast.warning(message);
        else
          toast.info(
            result.status === "CONFIRMED"
              ? message
              : `${message}. This does not confirm inbox receipt.`,
          );
      } else throw new Error("Unexpected invitation outcome.");
      setModal(null);
      onInteractionChange?.(false);
      const update =
        command.operation === "revoke" || command.operation === "delivery"
          ? read(command.cursor, "update")
          : read();
      const readSequence = sequence.current;
      await update;
      if (sequence.current !== readSequence) return;
      router.refresh();
      requestAnimationFrame(() =>
        document.getElementById(`${id}-title`)?.focus(),
      );
    } catch {
      if (sequence.current !== mutationSequence) return;
      const message =
        "We couldn't confirm this request. Refresh invitation status before trying again.";
      setError(message);
      setRefreshRequired(true);
      toast.error(message);
    } finally {
      locked.current = false;
    }
  }

  function confirmSelected() {
    if (!modal || modal.kind === "create") return;
    const command: InvitationCommand = {
      operation: modal.kind,
      organizationId: organization.id,
      invitationId: modal.invitation.id,
      cursor: modal.cursor,
    };
    startTransition(() => mutate(command));
  }

  function submitCreate(displayName: string, email: string): Promise<void> {
    return new Promise<void>((resolve, reject) => {
      startTransition(async () => {
        try {
          await mutate({
            operation: "create",
            organizationId: organization.id,
            displayName,
            email,
          });
          resolve();
        } catch (cause) {
          reject(cause);
        }
      });
    });
  }

  if (!canRead)
    return (
      <p className={styles.note}>
        You don&apos;t have permission to view owner invitations.
      </p>
    );
  const canCreate =
    pages.length > 0 &&
    ownerInvitationAvailability(organization.status, permissions).create;
  const actionsDisabled =
    pending || loadingMore || disabled || refreshRequired || modal !== null;
  const inviteButton = canCreate && (
    <Button
      size="sm"
      icon={<Icon name="email" />}
      aria-haspopup="dialog"
      disabled={actionsDisabled}
      onClick={(event) => {
        open({ kind: "create", trigger: event.currentTarget });
      }}
    >
      Invite initial owner
    </Button>
  );
  return (
    <section className={styles.section} aria-labelledby={`${id}-title`}>
      <header className={styles.header}>
        <div className={styles.heading}>
          <span className={styles.headingIcon} aria-hidden="true">
            <Icon name="users" />
          </span>
          <div className={styles.headingCopy}>
            <Heading
              id={`${id}-title`}
              className={styles.headingTitle}
              tabIndex={-1}
            >
              Owner invitations
            </Heading>
            <p className={styles.note}>
              Invitation records show the intended recipient. Verified owner
              identity, enrollment progress and MFA readiness are not available
              here.
            </p>
          </div>
        </div>
        <div className={styles.headerActions}>
          <Button
            className={styles.iconButton}
            variant="secondary"
            size="sm"
            icon={<Icon name="refresh" />}
            aria-label="Refresh owner invitations"
            title="Refresh"
            pending={pending}
            disabled={disabled || loadingMore || modal !== null}
            loadingLabel="Refreshing owner invitations…"
            onClick={refresh}
          />
          {rows.length > 0 && inviteButton}
        </div>
      </header>
      {!eligible && (
        <p className={styles.notice}>
          <Icon name="warning" />
          <span>
            New invitations and delivery requests are unavailable while this
            organization is suspended or archived.
          </span>
        </p>
      )}
      {view === null ? (
        <StatePanel
          kind="loading"
          layout="compact"
          headingLevel={3}
          title="Loading owner invitations…"
        />
      ) : view.error ? (
        <p className={styles.error} role="alert">
          <Icon name="error" />
          <span>{view.error}</span>
        </p>
      ) : rows.length === 0 ? (
        <div className={styles.empty}>
          <span className={styles.emptyIcon} aria-hidden="true">
            <Icon name="email" size={26} />
          </span>
          <div>
            <p className={styles.emptyTitle}>No owner invitations yet</p>
            <p className={styles.note}>
              {canCreate
                ? "Invite the person who will set up this workspace."
                : "Owner invitations will appear here when they are created."}
            </p>
          </div>
          {inviteButton}
        </div>
      ) : (
        <>
          <p className={styles.count} role="status">
            {rows.length === 1
              ? "1 invitation shown"
              : `${rows.length} invitations shown`}
          </p>
          <ul className={styles.list} aria-busy={loadingMore}>
            {rows.map(({ invitation, cursor }, index) => {
              const availability = ownerInvitationAvailability(
                organization.status,
                permissions,
                invitation,
              );
              return (
                <li
                  key={invitation.id}
                  style={{ "--i": Math.min(index, 5) } as CSSProperties}
                >
                  <OrganizationOwnerInvitationCard
                    invitation={invitation}
                    checkedAt={checkedAt}
                    disabled={actionsDisabled}
                    expanded={expandedId === invitation.id}
                    onToggle={() => toggleInvitation(invitation.id)}
                    onDelivery={
                      availability.delivery
                        ? (trigger) =>
                            open({
                              kind: "delivery",
                              invitation,
                              trigger,
                              cursor,
                            })
                        : undefined
                    }
                    onRevoke={
                      availability.revoke
                        ? (trigger) =>
                            open({
                              kind: "revoke",
                              invitation,
                              trigger,
                              cursor,
                            })
                        : undefined
                    }
                  />
                </li>
              );
            })}
          </ul>
          <p className={styles.fine}>
            Dates use Kigali time. Email delivery may be unavailable. Resend and
            reissue are not supported; failed or uncertain delivery needs
            operator review. Accepted invitations do not prove owner MFA or
            organization readiness.
          </p>
          {loadError && (
            <p className={styles.error} role="alert">
              <Icon name="error" />
              <span>{loadError}</span>
            </p>
          )}
          {(nextCursor || pages.length > 1) && (
            <div className={styles.loadMore} ref={continuation} tabIndex={-1}>
              {hasMore && nextCursor ? (
                <Button
                  size="sm"
                  variant="secondary"
                  icon={<Icon name="chevron-down" />}
                  pending={loadingMore}
                  disabled={actionsDisabled}
                  loadingLabel="Loading more invitations…"
                  onClick={() => {
                    if (continuing.current) return;
                    continuing.current = true;
                    startLoadingMore(() => read(nextCursor, "append"));
                  }}
                >
                  Load more
                </Button>
              ) : (
                <p className={styles.note}>
                  {nextCursor
                    ? "Refresh to restart the invitation list."
                    : "All invitations shown."}
                </p>
              )}
            </div>
          )}
        </>
      )}
      {modal?.kind === "create" && (
        <OrganizationOwnerInviteDialog
          returnFocus={modal.trigger}
          pending={pending}
          error={error}
          refreshRequired={refreshRequired}
          onClose={close}
          onSubmit={submitCreate}
          onError={() => {
            const message =
              "We couldn't confirm the request. Close and refresh before trying again.";
            setRefreshRequired(true);
            setError(message);
            toast.error(message);
          }}
        />
      )}
      {modal && modal.kind !== "create" && (
        <Dialog
          title={
            modal.kind === "revoke"
              ? "Revoke this owner invitation?"
              : "Request invitation delivery?"
          }
          description={
            modal.kind === "revoke"
              ? "The recipient will no longer be able to use this invitation to complete enrollment. Existing memberships are not changed."
              : "Reserve delivery to the recorded recipient. This does not resend an existing proof or confirm inbox receipt."
          }
          returnFocus={modal.trigger}
          dismissible={!pending}
          onClose={close}
        >
          <div className={styles.form}>
            <p className={styles.email}>
              <Icon name="email" />
              <span>{modal.invitation.email}</span>
            </p>
            {error && (
              <p className={styles.error} role="alert">
                <Icon name="error" />
                <span>{error}</span>
              </p>
            )}
            <div className={styles.actions}>
              <Button
                variant="secondary"
                icon={<Icon name="close" />}
                disabled={pending}
                onClick={close}
                data-autofocus
              >
                {refreshRequired ? "Close and refresh" : "Cancel"}
              </Button>
              <Button
                variant={modal.kind === "revoke" ? "danger" : "primary"}
                icon={
                  <Icon name={modal.kind === "revoke" ? "close" : "email"} />
                }
                pending={pending}
                disabled={refreshRequired}
                loadingLabel={
                  modal.kind === "revoke"
                    ? "Revoking invitation…"
                    : "Requesting delivery…"
                }
                onClick={confirmSelected}
              >
                {modal.kind === "revoke"
                  ? "Revoke invitation"
                  : "Request delivery"}
              </Button>
            </div>
          </div>
        </Dialog>
      )}
    </section>
  );
}
