import "server-only";
import { randomBytes } from "node:crypto";
import { z } from "zod";
import { production } from "./config.server";
import { tokenPair } from "./contracts";
import { boundedJson } from "./http.server";

const memory = ((
  globalThis as typeof globalThis & {
    sautivaAdminSessions?: Map<string, { value: string; expires: number }>;
  }
).sautivaAdminSessions ??= new Map());
const keyPattern = /^[A-Za-z0-9_-]{43}$/u;
const storedRecord = z.discriminatedUnion("state", [
  z.object({
    state: z.literal("active"),
    tokens: tokenPair,
    accessExpires: z.number(),
    expires: z.number(),
  }),
  z.object({
    state: z.literal("refreshing"),
    nonce: z.string(),
    expires: z.number(),
  }),
]);
export type SessionRecord = z.infer<typeof storedRecord>;
export type StoredSession = { raw: string; record: SessionRecord };

function redisConfig() {
  const restUrl = process.env.SAUTIVA_SESSION_REDIS_URL;
  const token = process.env.SAUTIVA_SESSION_REDIS_TOKEN;
  if (!restUrl && !token && !production) return null;
  if (!restUrl || !token)
    throw new Error("Admin session store is not configured.");
  const url = new URL(restUrl);
  if (
    url.protocol !== "https:" ||
    url.username ||
    url.password ||
    url.search ||
    url.hash ||
    url.pathname !== "/"
  ) {
    throw new Error("Invalid admin session store URL.");
  }
  return { url, token };
}

async function redis(command: (string | number)[]) {
  const config = redisConfig();
  if (!config) throw new Error("Admin session store is not configured.");
  const response = await fetch(config.url, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${config.token}`,
    },
    body: JSON.stringify(command),
    signal: AbortSignal.timeout(3000),
    cache: "no-store",
    redirect: "error",
  });
  if (!response.ok) throw new Error("Admin session store is unavailable.");
  const value = z
    .object({ result: z.unknown(), error: z.string().optional() })
    .parse(await boundedJson(response.body, 8192));
  if (value.error) throw new Error("Admin session store is unavailable.");
  return value.result;
}

const swap = `
local current = redis.call('GET', KEYS[1])
if current ~= ARGV[1] then return 0 end
if ARGV[2] == '' then redis.call('DEL', KEYS[1])
else redis.call('SET', KEYS[1], ARGV[2], 'PX', ARGV[3]) end
return 1
`;

function memoryValue(key: string) {
  const entry = memory.get(key);
  if (entry && entry.expires <= Date.now()) {
    memory.delete(key);
    return null;
  }
  return entry?.value ?? null;
}

export function newSessionId() {
  return randomBytes(32).toString("base64url");
}

export async function readSession(id: string): Promise<StoredSession | null> {
  if (!keyPattern.test(id)) return null;
  const key = `sautiva:admin:session:${id}`;
  const raw = redisConfig() ? await redis(["GET", key]) : memoryValue(key);
  if (raw === null) return null;
  if (typeof raw !== "string") throw new Error("Invalid stored admin session.");
  const record = storedRecord.parse(JSON.parse(raw));
  return record.expires > Date.now() ? { raw, record } : null;
}

export async function createSession(id: string, record: SessionRecord) {
  const key = `sautiva:admin:session:${id}`;
  const raw = JSON.stringify(record);
  if (redisConfig()) {
    if (
      (await redis([
        "SET",
        key,
        raw,
        "PX",
        record.expires - Date.now(),
        "NX",
      ])) !== "OK"
    ) {
      throw new Error("Could not create an admin session.");
    }
  } else {
    for (const stored of memory.keys()) memoryValue(stored);
    if (memory.size >= 1024 || memory.has(key))
      throw new Error("Admin session store is full.");
    memory.set(key, { value: raw, expires: record.expires });
  }
}

export async function replaceSession(
  id: string,
  expected: string,
  replacement: SessionRecord | null,
) {
  const key = `sautiva:admin:session:${id}`;
  const raw = replacement ? JSON.stringify(replacement) : "";
  if (redisConfig()) {
    return (
      (await redis([
        "EVAL",
        swap,
        1,
        key,
        expected,
        raw,
        replacement ? Math.max(1, replacement.expires - Date.now()) : 1,
      ])) === 1
    );
  }
  if (memoryValue(key) !== expected) return false;
  if (replacement)
    memory.set(key, { value: raw, expires: replacement.expires });
  else memory.delete(key);
  return true;
}
