import type { ReactNode } from "react";

import { SignInWall } from "@/components/sign-in-wall";
import { fetchMe } from "@/lib/api";
import { readSession } from "@/lib/cookies";
import { tenantNameFromMe, type Me } from "@/lib/tenants";

export type CmdbContext =
  | { ok: false; node: ReactNode }
  | { ok: true; token: string; me: Me; tenantName: string };

export async function loadCmdbPage(wallTitle: string): Promise<CmdbContext> {
  const session = await readSession();
  if (!session) {
    return {
      ok: false,
      node: (
        <SignInWall
          title={wallTitle}
          description="CMDB forms use GET/POST/PATCH /api/v1/cmdb/items. Tenant comes from the verified token via GET /me, never from the URL or a form field. This workspace is not Grafana. This UI does not call the executions API."
        />
      ),
    };
  }
  let me;
  try {
    me = await fetchMe(session.access_token);
  } catch {
    me = null;
  }
  if (!me) {
    return {
      ok: false,
      node: (
        <SignInWall title="Session unusable" description="GET /me returned 401. Sign in again." />
      ),
    };
  }
  return { ok: true, token: session.access_token, me, tenantName: tenantNameFromMe(me) };
}
