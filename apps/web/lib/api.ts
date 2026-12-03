import { apiBaseUrl } from "@/lib/config";
import type { Me } from "@/lib/tenants";

export async function fetchMe(accessToken: string): Promise<Me | null> {
  const response = await fetch(`${apiBaseUrl()}/api/v1/me`, {
    headers: { Authorization: `Bearer ${accessToken}` },
    cache: "no-store",
  });
  if (response.status === 401) {
    return null;
  }
  if (!response.ok) {
    throw new Error(`GET /me failed: ${response.status}`);
  }
  return (await response.json()) as Me;
}

export type Probe = {
  ok: boolean;
  status: number;
  body: unknown;
};

export async function fetchProbe(path: "/health" | "/ready"): Promise<Probe> {
  try {
    const response = await fetch(`${apiBaseUrl()}${path}`, {
      cache: "no-store",
      signal: AbortSignal.timeout(3000),
    });
    let body: unknown = null;
    try {
      body = await response.json();
    } catch {
      body = await response.text();
    }
    return { ok: response.ok, status: response.status, body };
  } catch (error) {
    return {
      ok: false,
      status: 0,
      body: { error: error instanceof Error ? error.message : "unreachable" },
    };
  }
}
