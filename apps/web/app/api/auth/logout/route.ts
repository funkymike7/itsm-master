import { NextRequest, NextResponse } from "next/server";

import { appBaseUrl } from "@/lib/config";
import { SESSION_COOKIE, clearAuthCookies } from "@/lib/cookies";
import { unseal, type SessionPayload } from "@/lib/session";
import { logoutRedirect } from "@/lib/oidc";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET(request: NextRequest) {
  const raw = request.cookies.get(SESSION_COOKIE)?.value;
  const session = raw ? unseal<SessionPayload>(raw) : null;
  let response: NextResponse;
  try {
    response = NextResponse.redirect(logoutRedirect(session?.id_token));
  } catch {
    response = NextResponse.redirect(new URL("/", appBaseUrl()));
  }
  clearAuthCookies(response, session?.id_token);
  return response;
}
