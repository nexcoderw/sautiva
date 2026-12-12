import {
  isRecord,
  safeProblem,
  type SafeProblem,
  type SessionResult,
} from "./problem";
import {
  ORGANIZATIONS_READ,
  organizationApiPath,
  parseOrganization,
  parseOrganizationUpdateTarget,
  type Organization,
  type OrganizationStatus,
} from "./contracts";

export const ORGANIZATIONS_SUSPEND = "platform.organizations.suspend";
export const ORGANIZATIONS_ACTIVATE = "platform.organizations.activate";

export type LifecycleAction = "activation" | "suspension";

export function lifecycleAvailability(
  status: OrganizationStatus,
  permissions: readonly string[],
) {
  return {
    canActivate:
      status === "PENDING" && permissions.includes(ORGANIZATIONS_ACTIVATE),
    canSuspend:
      status === "ACTIVE" && permissions.includes(ORGANIZATIONS_SUSPEND),
    unavailable:
      status === "SUSPENDED" && permissions.includes(ORGANIZATIONS_ACTIVATE)
        ? "Reactivation is currently unavailable."
        : null,
  };
}

export function suspensionRequest(input: unknown) {
  return lifecycleRequest("suspension", input);
}

export function lifecycleRequest(action: LifecycleAction, input: unknown) {
  const target = parseOrganizationUpdateTarget(input);
  if (!target) throw new Error("Invalid organization precondition.");
  return {
    path: `${organizationApiPath({ kind: "detail", id: target.id })}/${action}`,
    method: "POST" as const,
    body: { expectedUpdatedAt: target.updatedAt },
  };
}

export type LifecycleResult =
  | { kind: "success"; organization: Organization }
  | { kind: "unauthenticated" }
  | { kind: "error"; problem: SafeProblem; refreshRequired: boolean };

type Response = { status: number; body: unknown; cookieCount?: number };
interface LifecycleReadServices {
  session: () => Promise<SessionResult>;
  verifyRequest: () => Promise<boolean>;
  read: (id: string) => Promise<Response>;
}

type LifecycleWrite = (
  id: string,
  expectedUpdatedAt: string,
) => Promise<Response>;

export interface LifecycleServices extends LifecycleReadServices {
  suspend: LifecycleWrite;
}

function failure(status: number, body?: unknown): LifecycleResult {
  const messages: Record<number, string> = {
    400: "Refresh the organization and review the request before continuing.",
    403: "You don't have permission to perform this action.",
    404: "This organization is no longer available. Refresh to continue.",
    409: "Refresh the organization and check which actions are available.",
    412: "Someone else updated this organization. Refresh before continuing.",
    429: "Too many requests. Wait before refreshing and trying again.",
  };
  const safe = safeProblem(status, body);
  const knownCodes = new Set([
    "ORGANIZATION_NOT_FOUND",
    "ORGANIZATION_OWNER_ONBOARDING_REQUIRED",
    "ORGANIZATION_STALE",
    "ORGANIZATION_TRANSITION_CONFLICT",
    "ORGANIZATION_PRECONDITION_REQUIRED",
    "ORGANIZATION_INTEGRITY_REJECTED",
    "ORGANIZATION_PERSISTENCE_UNAVAILABLE",
  ]);
  const code =
    isRecord(body) && typeof body.code === "string" && knownCodes.has(body.code)
      ? body.code
      : status === 404
        ? "ORGANIZATION_NOT_FOUND"
        : status === 412
          ? "ORGANIZATION_STALE"
          : status === 409
            ? "ORGANIZATION_TRANSITION_CONFLICT"
            : safe.code;
  return {
    kind: "error",
    problem: {
      ...safe,
      code,
      message:
        code === "ORGANIZATION_OWNER_ONBOARDING_REQUIRED"
          ? "An active owner must accept the invitation and verify their email code before you can activate this organization."
          : (messages[status] ??
            "We couldn't confirm the change. Refresh the organization to check its current status before trying again."),
    },
    refreshRequired: true,
  };
}

/** Checks live state before the write; the API timestamp precondition closes the remaining race. */
export function suspendOrganization(
  input: unknown,
  services: LifecycleServices,
): Promise<LifecycleResult> {
  return changeOrganizationLifecycle("suspension", input, {
    ...services,
    write: services.suspend,
  });
}

export async function changeOrganizationLifecycle(
  action: LifecycleAction,
  input: unknown,
  services: LifecycleReadServices & { write: LifecycleWrite },
): Promise<LifecycleResult> {
  const activating = action === "activation";
  try {
    const target = parseOrganizationUpdateTarget(input);
    if (!target) return failure(400);
    if (!(await services.verifyRequest())) return failure(403);
    const session = await services.session();
    if (session.kind === "unauthenticated") return { kind: "unauthenticated" };
    if (session.kind !== "authenticated")
      return failure(session.kind === "denied" ? 403 : 503);
    if (
      ![
        ORGANIZATIONS_READ,
        activating ? ORGANIZATIONS_ACTIVATE : ORGANIZATIONS_SUSPEND,
      ].every((permission) => session.session.permissions.includes(permission))
    )
      return failure(403);

    const before = await services.read(target.id);
    if (before.status === 401) return { kind: "unauthenticated" };
    if (before.status !== 200) return failure(before.status, before.body);
    const current = parseOrganization(before.body);
    if (!current || current.id !== target.id || before.cookieCount)
      return failure(502);
    if (current.updatedAt !== target.updatedAt) return failure(412);
    if (current.status !== (activating ? "PENDING" : "ACTIVE"))
      return failure(409);

    const response = await services.write(target.id, target.updatedAt);
    if (response.status === 401) return { kind: "unauthenticated" };
    if (response.status !== 200) return failure(response.status, response.body);
    const organization = parseOrganization(response.body);
    const lifecycleTime = activating
      ? organization?.activatedAt
      : organization?.suspendedAt;
    if (
      !organization ||
      response.cookieCount ||
      organization.id !== target.id ||
      organization.slug !== current.slug ||
      organization.name !== current.name ||
      organization.status !== (activating ? "ACTIVE" : "SUSPENDED") ||
      organization.createdAt !== current.createdAt ||
      (activating
        ? organization.suspendedAt !== current.suspendedAt
        : organization.activatedAt !== current.activatedAt) ||
      organization.archivedAt !== current.archivedAt ||
      !lifecycleTime ||
      Date.parse(lifecycleTime) > Date.parse(organization.updatedAt) ||
      Date.parse(organization.updatedAt) <= Date.parse(target.updatedAt)
    )
      return failure(502);
    return { kind: "success", organization };
  } catch {
    return failure(503);
  }
}
