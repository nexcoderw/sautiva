"use server";

import { revalidatePath } from "next/cache";
import { getSession, requestAllowed, requestOrganizationApi } from "./access.server";
import {
  ORGANIZATIONS_CREATE,
  organizationApiPath,
  ORGANIZATIONS_UPDATE,
  parseOrganizationUpdateTarget,
  validateOrganizationName,
  normalizeOrganizationName,
  parseOrganizationSave,
  validateOrganizationRegistration,
} from "@/features/organization/contracts";

export type OrganizationSaveResult =
  | { ok: true; organizationId: string }
  | {
      ok: false;
      kind:
        | "validation"
        | "unauthenticated"
        | "forbidden"
        | "conflict"
        | "uncertain"
        | "unavailable";
      message: string;
      fieldErrors?: { name?: string; slug?: string };
    };

const messages = {
  unauthenticated: "Your session has expired. Sign in again.",
  forbidden: "You don't have permission to save this organization.",
  conflict: "This subdomain is already in use. Choose another.",
  uncertain:
    "We couldn't confirm whether the organization was saved. Check the organization directory before trying again.",
  unavailable:
    "We couldn't save the organization right now. Please try again later.",
};

export async function saveOrganizationAction(
  formData: FormData,
  requestedTarget?: unknown,
): Promise<OrganizationSaveResult> {
  try {
    const target =
      requestedTarget === undefined
        ? undefined
        : parseOrganizationUpdateTarget(requestedTarget);
    if (target === null)
      return {
        ok: false,
        kind: "validation",
        message: "Refresh the directory and reopen the organization.",
      };
    const values: Record<string, string> = {};
    for (const [key, value] of formData.entries()) {
      if (
        (key !== "name" && (target !== undefined || key !== "slug")) ||
        typeof value !== "string" ||
        Object.hasOwn(values, key)
      )
        return {
          ok: false,
          kind: "validation",
          message: "Review the highlighted fields.",
        };
      values[key] = value;
    }

    const name = values.name;
    const slug = values.slug;
    const fieldErrors = target
      ? validateOrganizationName(name)
      : validateOrganizationRegistration(name, slug);
    if (Object.keys(fieldErrors).length)
      return {
        ok: false,
        kind: "validation",
        message: "Review the highlighted fields.",
        fieldErrors,
      };
    if (typeof name !== "string" || (!target && typeof slug !== "string"))
      return {
        ok: false,
        kind: "validation",
        message: "Review the highlighted fields.",
      };

    if (!(await requestAllowed()))
      return {
        ok: false,
        kind: "forbidden",
        message: messages.forbidden,
      };

    const session = await getSession();
    if (session.kind === "unauthenticated")
      return {
        ok: false,
        kind: "unauthenticated",
        message: messages.unauthenticated,
      };
    if (session.kind === "denied")
      return { ok: false, kind: "forbidden", message: messages.forbidden };
    if (session.kind !== "authenticated")
      return {
        ok: false,
        kind: "unavailable",
        message: messages.unavailable,
      };
    if (
      !session.session.permissions.includes(
        target ? ORGANIZATIONS_UPDATE : ORGANIZATIONS_CREATE,
      )
    )
      return {
        ok: false,
        kind: "forbidden",
        message: messages.forbidden,
      };

    const response = target
      ? await requestOrganizationApi({
          path: organizationApiPath({ kind: "detail", id: target.id }),
          method: "PATCH",
          body: { name: normalizeOrganizationName(name) },
          updatedAt: target.updatedAt,
        })
      : await requestOrganizationApi({
          path: "/api/v1/platform/organizations",
          method: "POST",
          body: { name: normalizeOrganizationName(name), slug },
        });

    if (response.status === 401)
      return {
        ok: false,
        kind: "unauthenticated",
        message: messages.unauthenticated,
      };
    if (response.status === 403)
      return { ok: false, kind: "forbidden", message: messages.forbidden };
    if (target && [404, 409, 412].includes(response.status))
      return {
        ok: false,
        kind: "conflict",
        message:
          "This organization changed or is no longer available for editing. Close this dialog, reset the directory, and reopen the record before saving.",
      };
    if (response.status === 409)
      return { ok: false, kind: "conflict", message: messages.conflict };
    if (
      response.status !== (target ? 200 : 201) ||
      response.cookieCount !== 0
    ) {
      return {
        ok: false,
        kind:
          response.status === 400 || response.status === 422
            ? "validation"
            : "uncertain",
        message:
          response.status === 400 || response.status === 422
            ? "Review the organization name and subdomain format."
            : messages.uncertain,
        ...(response.status === 400 || response.status === 422
          ? {
              fieldErrors: {
                name: "Check the organization name and field requirements.",
              },
            }
          : {}),
      };
    }

    const organization = parseOrganizationSave(
      response.body,
      target
        ? { name, id: target.id, updatedAt: target.updatedAt }
        : { name, slug },
    );
    if (!organization)
      return {
        ok: false,
        kind: "uncertain",
        message: messages.uncertain,
      };
    revalidatePath("/organizations");
    revalidatePath(`/organizations/${organization.id}`);
    return { ok: true, organizationId: organization.id };
  } catch {
    return { ok: false, kind: "uncertain", message: messages.uncertain };
  }
}
