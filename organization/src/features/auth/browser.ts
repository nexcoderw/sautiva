import { z, type ZodType } from "zod";

export class OwnerRequestError extends Error {
  constructor(
    message: string,
    readonly code?: string,
  ) {
    super(message);
  }
}

const problem = z.object({ message: z.string(), code: z.string().optional() });

export async function authRequest<T>(
  operation: "login" | "verify" | "logout",
  responseSchema: ZodType<T>,
  body: object = {},
) {
  const reply = await fetch(`/api/auth/${operation}`, {
    method: "POST",
    cache: "no-store",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const payload: unknown = await reply.json();
  if (!reply.ok) {
    const detail = problem.safeParse(payload).data;
    throw new OwnerRequestError(
      detail?.message ?? "We couldn’t complete this step.",
      detail?.code,
    );
  }
  return responseSchema.parse(payload);
}

export async function endSession() {
  await authRequest("logout", z.object({ status: z.literal("signed_out") }));
}
