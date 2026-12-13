import type { NextRequest } from "next/server";
import { getAuth, postAuth } from "@/features/auth/bff.server";

type Context = RouteContext<"/api/auth/[operation]">;

export async function GET(request: NextRequest, context: Context) {
  return getAuth(request, (await context.params).operation);
}

export async function POST(request: NextRequest, context: Context) {
  return postAuth(request, (await context.params).operation);
}
