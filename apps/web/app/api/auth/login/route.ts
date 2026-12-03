import { NextResponse } from "next/server";

import { authSecret } from "@/lib/config";
import { setLoginCookie } from "@/lib/cookies";
import { authorizationRedirect, randomUrlSafe } from "@/lib/oidc";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET() {
  if (!authSecret()) {
    return NextResponse.json(
      { error: "AUTH_SECRET is not configured" },
      { status: 503 },
    );
  }
  const state = randomUrlSafe(24);
  const nonce = randomUrlSafe(24);
  const verifier = randomUrlSafe(32);
  const response = NextResponse.redirect(authorizationRedirect({ state, nonce, verifier }));
  setLoginCookie(response, { state, nonce, verifier });
  return response;
}
