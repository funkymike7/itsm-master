import { createHash, randomBytes } from "node:crypto";

import {
  appBaseUrl,
  oidcClientId,
  oidcIssuer,
  rewriteOidcUrlForServer,
} from "@/lib/config";

export type OidcDiscovery = {
  authorization_endpoint: string;
  token_endpoint: string;
  end_session_endpoint?: string;
};

let discoveryCache: OidcDiscovery | null = null;

export function callbackUrl(): string {
  return `${appBaseUrl()}/api/auth/callback`;
}

export function postLogoutRedirectUrl(): string {
  return `${appBaseUrl()}/`;
}

export async function discover(): Promise<OidcDiscovery> {
  if (discoveryCache) {
    return discoveryCache;
  }
  const url = rewriteOidcUrlForServer(
    `${oidcIssuer()}/.well-known/openid-configuration`,
  );
  const response = await fetch(url, { cache: "no-store" });
  if (!response.ok) {
    throw new Error(`OIDC discovery failed: ${response.status}`);
  }
  const body = (await response.json()) as Record<string, unknown>;
  const authorization_endpoint = body.authorization_endpoint;
  const token_endpoint = body.token_endpoint;
  if (typeof authorization_endpoint !== "string" || typeof token_endpoint !== "string") {
    throw new Error("OIDC discovery is missing endpoints");
  }
  const end_session_endpoint =
    typeof body.end_session_endpoint === "string" ? body.end_session_endpoint : undefined;
  discoveryCache = { authorization_endpoint, token_endpoint, end_session_endpoint };
  return discoveryCache;
}

export function randomUrlSafe(bytes = 32): string {
  return randomBytes(bytes).toString("base64url");
}

export function pkceChallenge(verifier: string): string {
  return createHash("sha256").update(verifier).digest("base64url");
}

export function authorizationRedirect(params: {
  state: string;
  nonce: string;
  verifier: string;
}): string {
  const issuer = oidcIssuer();
  const url = new URL(`${issuer}/protocol/openid-connect/auth`);
  url.searchParams.set("client_id", oidcClientId());
  url.searchParams.set("response_type", "code");
  url.searchParams.set("scope", "openid");
  url.searchParams.set("redirect_uri", callbackUrl());
  url.searchParams.set("state", params.state);
  url.searchParams.set("nonce", params.nonce);
  url.searchParams.set("code_challenge", pkceChallenge(params.verifier));
  url.searchParams.set("code_challenge_method", "S256");
  return url.toString();
}

export type TokenResponse = {
  access_token: string;
  id_token?: string;
  expires_in?: number;
  token_type?: string;
};

export async function exchangeCode(code: string, verifier: string): Promise<TokenResponse> {
  const discovered = await discover();
  const tokenUrl = rewriteOidcUrlForServer(discovered.token_endpoint);
  const body = new URLSearchParams({
    grant_type: "authorization_code",
    client_id: oidcClientId(),
    code,
    redirect_uri: callbackUrl(),
    code_verifier: verifier,
  });
  const response = await fetch(tokenUrl, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body,
    cache: "no-store",
  });
  if (!response.ok) {
    const detail = await response.text();
    throw new Error(`OIDC token exchange failed: ${response.status} ${detail}`);
  }
  const payload = (await response.json()) as TokenResponse;
  if (!payload.access_token) {
    throw new Error("OIDC token response missing access_token");
  }
  return payload;
}

export function logoutRedirect(idToken?: string): string {
  const issuer = oidcIssuer();
  const url = new URL(`${issuer}/protocol/openid-connect/logout`);
  url.searchParams.set("client_id", oidcClientId());
  url.searchParams.set("post_logout_redirect_uri", postLogoutRedirectUrl());
  if (idToken) {
    url.searchParams.set("id_token_hint", idToken);
  }
  return url.toString();
}
