import { z } from "zod";

export const ownerToken = z.string().regex(/^[A-Za-z0-9_-]{43}$/u);
export const ownerSlug = z
  .string()
  .min(3)
  .max(63)
  .regex(/^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$/u);

export const loginInput = z
  .object({
    email: z.string().trim().email().max(254),
    password: z.string().min(1).max(128),
    organizationSlug: ownerSlug.optional(),
  })
  .strict();
export const verifyInput = z
  .object({ code: z.string().regex(/^[0-9]{6}$/u) })
  .strict();

export const loginChallenge = z.object({
  status: z.literal("email_otp_required"),
  token: ownerToken,
  expiresAt: z.iso.datetime(),
});

export const issuedSession = loginChallenge.extend({
  status: z.literal("authenticated"),
});

export const organizationAccess = z.object({
  organizationId: z.uuid(),
  name: z.string().min(1).max(160),
  slug: ownerSlug,
  status: z.literal("ACTIVE"),
  membershipId: z.uuid(),
  roles: z.tuple([z.literal("owner")]),
});

export const ownerSession = z.object({
  userId: z.uuid(),
  displayName: z.string().min(1).max(201),
  email: z.string().max(254),
  assurance: z.literal("password_email_otp"),
  expiresAt: z.iso.datetime(),
  organizations: z.tuple([organizationAccess]),
});

export type OwnerSession = z.infer<typeof ownerSession>;
