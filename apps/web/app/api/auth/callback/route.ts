import { NextRequest, NextResponse } from "next/server";

import { appBaseUrl } from "@/lib/config";
import { LOGIN_COOKIE, readLoginStateFrom, setSessionCookie } from "@/lib/cookies";
import { exchangeCode } from "@/lib/oidc";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

function home(error?: string): URL {
  const url = new URL("/", appBaseUrl());
  if (error) {
    url.searchParams.set("error", error);
  }
  return url;
}

export async function GET(request: NextRequest) {
  const error = request.nextUrl.searchParams.get("error");
  if (error) {
    return NextResponse.redirect(home(error));
  }
  const code = request.nextUrl.searchParams.get("code");
  const state = request.nextUrl.searchParams.get("state");
  if (!code || !state) {
    return NextResponse.redirect(home("missing_code"));
  }
  const login = readLoginStateFrom(request.cookies);
  if (!login || login.state !== state) {
    return NextResponse.redirect(home("invalid_state"));
  }
  try {
    const tokens = await exchangeCode(code, login.verifier);
    const response = NextResponse.redirect(home());
    response.cookies.delete(LOGIN_COOKIE);
    setSessionCookie(response, {
      access_token: tokens.access_token,
      id_token: tokens.id_token,
      expires_at: Math.floor(Date.now() / 1000) + (tokens.expires_in ?? 300),
    });
    return response;
  } catch {
    return NextResponse.redirect(home("token_exchange_failed"));
  }
}
