"use server";

import { revalidatePath } from "next/cache";
import { getSession, requestAllowed, requestOrganizationApi, readOrganization } from "./access.server";
import { parseOrganizationUpdateTarget } from "./contracts";
import {
  changeOrganizationLifecycle,
  lifecycleRequest,
  type LifecycleAction,
  type LifecycleResult,
} from "./lifecycle";

export async function suspendOrganizationAction(
  input: unknown,
): Promise<LifecycleResult> {
  return organizationLifecycleAction("suspension", input);
}

export async function activateOrganizationAction(
  input: unknown,
): Promise<LifecycleResult> {
  return organizationLifecycleAction("activation", input);
}

async function organizationLifecycleAction(
  action: LifecycleAction,
  input: unknown,
): Promise<LifecycleResult> {
  try {
    const result = await changeOrganizationLifecycle(action, input, {
      session: getSession,
      verifyRequest: requestAllowed,
      read: (id) => readOrganization({ kind: "detail", id }),
      write: (id, updatedAt) =>
        requestOrganizationApi(lifecycleRequest(action, { id, updatedAt })),
    });
    const target = parseOrganizationUpdateTarget(input);
    if (target && result.kind !== "unauthenticated") {
      revalidatePath("/organizations");
      revalidatePath(`/organizations/${target.id}`);
    }
    return result;
  } catch {
    return {
      kind: "error",
      problem: {
        status: 503,
        code: "SERVICE_UNAVAILABLE",
        message:
          "We couldn't confirm the change. Refresh the organization to check its status before trying again.",
      },
      refreshRequired: true,
    };
  }
}
