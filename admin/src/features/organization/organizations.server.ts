import "server-only";

import { redirect } from "next/navigation";
import { getSession, readOrganization } from "./access.server";
import type { OrganizationQuery } from "./contracts";
import {
  readOrganizationDetail,
  readOrganizationList,
  type OrganizationRead,
} from "./reader";

const services = {
  session: getSession,
  request: readOrganization,
};

function finish<T>(result: OrganizationRead<T>) {
  if (result.kind === "unauthenticated") redirect("/login?expired=1&next=%2F");
  return result;
}

export async function listOrganizations(query: OrganizationQuery) {
  return finish(await readOrganizationList(query, services));
}

export async function getOrganization(id: string) {
  return finish(await readOrganizationDetail(id, services));
}
