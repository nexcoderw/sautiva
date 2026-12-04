import type { NextRequest } from "next/server";
import { mutateSession } from "@/features/auth/bff.server";

export function POST(request: NextRequest) {
  return mutateSession(request, "logout-all");
}
