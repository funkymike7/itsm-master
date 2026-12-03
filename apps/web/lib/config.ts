/** Lab loopback defaults. Secrets stay in the environment, never in git. */

export function appBaseUrl(): string {
  return (process.env.APP_BASE_URL ?? "http://127.0.0.1:3000").replace(/\/$/, "");
}

export function apiBaseUrl(): string {
  return (process.env.API_BASE_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");
}

export function oidcIssuer(): string {
  return (process.env.OIDC_ISSUER ?? "http://127.0.0.1:8080/realms/itsm").replace(
    /\/$/,
    "",
  );
}

export function oidcClientId(): string {
  return process.env.OIDC_CLIENT_ID ?? "itsm-web";
}

/** Server-side Keycloak base when Compose DNS differs from the browser issuer. */
export function oidcInternalBase(): string {
  const internal = process.env.OIDC_INTERNAL_URL;
  if (internal) {
    return internal.replace(/\/$/, "");
  }
  return oidcIssuer();
}

export function authSecret(): string {
  return process.env.AUTH_SECRET ?? "";
}

export function rewriteOidcUrlForServer(url: string): string {
  const issuer = oidcIssuer();
  const internal = oidcInternalBase();
  if (issuer !== internal && url.startsWith(issuer)) {
    return internal + url.slice(issuer.length);
  }
  return url;
}
