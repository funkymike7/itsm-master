import { cookies } from "next/headers";
import type { NextResponse } from "next/server";

import { authSecret } from "@/lib/config";
import {
  seal,
  unseal,
  type LoginStatePayload,
  type SessionPayload,
} from "@/lib/session";

export const SESSION_COOKIE = "itsm_session";
export const LOGIN_COOKIE = "itsm_login";

const cookieBase = {
  httpOnly: true,
  sameSite: "lax" as const,
  path: "/",
  secure: false,
};

export async function readSession(): Promise<SessionPayload | null> {
  if (!authSecret()) {
    return null;
  }
  const store = await cookies();
  const raw = store.get(SESSION_COOKIE)?.value;
  if (!raw) {
    return null;
  }
  const session = unseal<SessionPayload>(raw);
  if (!session?.access_token) {
    return null;
  }
  if (session.expires_at && session.expires_at * 1000 < Date.now()) {
    return null;
  }
  return session;
}

export function setSessionCookie(response: NextResponse, session: SessionPayload): void {
  response.cookies.set(SESSION_COOKIE, seal(session), {
    ...cookieBase,
    maxAge: 60 * 60,
  });
}

export function setLoginCookie(response: NextResponse, payload: LoginStatePayload): void {
  response.cookies.set(LOGIN_COOKIE, seal(payload), {
    ...cookieBase,
    maxAge: 10 * 60,
  });
}

export function readLoginStateFrom(requestCookies: {
  get: (name: string) => { value: string } | undefined;
}): LoginStatePayload | null {
  const raw = requestCookies.get(LOGIN_COOKIE)?.value;
  if (!raw) {
    return null;
  }
  return unseal<LoginStatePayload>(raw);
}

export function clearAuthCookies(response: NextResponse, idToken?: string): string | undefined {
  const implied = idToken;
  response.cookies.delete(SESSION_COOKIE);
  response.cookies.delete(LOGIN_COOKIE);
  return implied;
}
