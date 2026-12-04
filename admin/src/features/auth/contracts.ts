import { z } from "zod";

const password = z.string().min(1).max(128);

export const loginInput = z.strictObject({
  email: z.string().trim().email().max(254),
  password,
  totp_code: z.string().regex(/^[0-9]{6}$/u),
});

export const passwordInput = z.strictObject({
  current_password: password,
  new_password: z.string().min(8).max(128),
});

export const tokenPair = z.object({
  access_token: z.string().min(1).max(2048),
  refresh_token: z.string().length(80),
  token_type: z.literal("bearer"),
  expires_in: z.number().int().positive().max(1800),
});

export const profileInput = z.object({
  id: z.uuid(),
  first_name: z.string().min(1).max(100),
  last_name: z.string().min(1).max(100),
  email: z.string().email().max(254),
  status: z.literal("ACTIVE"),
  platform_role: z.literal("SUPER_ADMIN"),
});

export type LoginInput = z.infer<typeof loginInput>;
export type PasswordInput = z.infer<typeof passwordInput>;
export type TokenPair = z.infer<typeof tokenPair>;
export type PlatformProfile = {
  displayName: string;
  email: string;
  role: "SUPER_ADMIN";
};
