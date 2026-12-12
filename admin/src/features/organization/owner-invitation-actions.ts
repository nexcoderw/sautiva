"use server";

import { revalidatePath } from "next/cache";
import { getSession, requestAllowed, requestOrganizationApi, readOrganization } from "./access.server";
import {
  parseInvitationCommand,
  invitationRequest,
  ownerInvitationProblem,
} from "./owner-invitations";
import {
  runOwnerInvitation,
  type OwnerInvitationResult,
} from "./owner-invitation-service";

/** Reads also arrive via a POST server action and require the same browser request protections. */
export async function ownerInvitationAction(
  input: unknown,
): Promise<OwnerInvitationResult> {
  const command = parseInvitationCommand(input);
  try {
    const result = await runOwnerInvitation(input, {
      session: getSession,
      verifyRequest: requestAllowed,
      organization: (id) => readOrganization({ kind: "detail", id }),
      request: (operation) => requestOrganizationApi(invitationRequest(operation)),
    });
    if (
      command &&
      command.operation !== "list" &&
      result.kind !== "unauthenticated"
    ) {
      revalidatePath("/organizations");
      revalidatePath(`/organizations/${command.organizationId}`);
    }
    return result;
  } catch {
    return {
      kind: "error",
      problem: ownerInvitationProblem(503),
      refreshRequired: command?.operation !== "list",
    };
  }
}
