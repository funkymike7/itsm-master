import { apiBaseUrl } from "@/lib/config";
import { type ProblemDoc, isProblemDoc, problemMessage } from "@/lib/problem";
import type { Me } from "@/lib/tenants";
import type {
  CmdbItemList,
  EventGroup,
  EventGroupList,
  EventList,
  EventWindow,
  EventWindowList,
  ImpactGraph,
  Incident,
  IncidentList,
  InvestigationList,
  KnowledgeSearchList,
  MajorIncident,
  MajorTimeline,
  ServiceHealth,
  SlaTimerList,
} from "@/lib/types";

export type { Me } from "@/lib/tenants";
export type { ProblemDoc } from "@/lib/problem";

export type ApiResult<T> =
  | { ok: true; data: T; etag?: string }
  | { ok: false; status: number; problem: ProblemDoc };

function withoutTenantId<T extends Record<string, unknown>>(body: T): T {
  const copy = { ...body };
  delete copy.tenant_id;
  return copy;
}

export function idempotencyKey(): string {
  return crypto.randomUUID();
}

export function ifMatchHeader(recordVersion: number): string {
  return `"${recordVersion}"`;
}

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

async function parseProblem(response: Response): Promise<ProblemDoc> {
  try {
    const body: unknown = await response.json();
    if (isProblemDoc(body)) {
      return body;
    }
  } catch {
    /* empty */
  }
  return { status: response.status, title: response.statusText };
}

async function apiJson<T>(
  accessToken: string,
  path: string,
  init: RequestInit = {},
): Promise<ApiResult<T>> {
  const headers = new Headers(init.headers);
  headers.set("Authorization", `Bearer ${accessToken}`);
  if (init.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  let body = init.body;
  if (typeof body === "string") {
    try {
      const parsed = JSON.parse(body) as Record<string, unknown>;
      body = JSON.stringify(withoutTenantId(parsed));
    } catch {
      /* keep original */
    }
  }
  const response = await fetch(`${apiBaseUrl()}${path}`, {
    ...init,
    headers,
    body,
    cache: "no-store",
  });
  if (!response.ok) {
    return { ok: false, status: response.status, problem: await parseProblem(response) };
  }
  if (response.status === 204) {
    return { ok: true, data: undefined as T, etag: response.headers.get("etag") ?? undefined };
  }
  return {
    ok: true,
    data: (await response.json()) as T,
    etag: response.headers.get("etag") ?? undefined,
  };
}

export async function listIncidents(
  token: string,
  opts: { state?: string; cursor?: string } = {},
): Promise<ApiResult<IncidentList>> {
  const params = new URLSearchParams();
  if (opts.state) {
    params.set("state", opts.state);
  }
  if (opts.cursor) {
    params.set("cursor", opts.cursor);
  }
  const query = params.toString();
  return apiJson<IncidentList>(token, `/api/v1/incidents${query ? `?${query}` : ""}`);
}

export async function listSlaTimers(token: string): Promise<ApiResult<SlaTimerList>> {
  return apiJson<SlaTimerList>(token, "/api/v1/sla/timers");
}

export async function getIncident(token: string, id: string): Promise<ApiResult<Incident>> {
  return apiJson<Incident>(token, `/api/v1/incidents/${id}`);
}

export async function createIncident(
  token: string,
  body: { summary: string; impact: string; urgency: string; description?: string },
): Promise<ApiResult<Incident>> {
  return apiJson<Incident>(token, "/api/v1/incidents", {
    method: "POST",
    headers: { "Idempotency-Key": idempotencyKey() },
    body: JSON.stringify(body),
  });
}

export async function transitionIncident(
  token: string,
  id: string,
  body: { to: string; reason?: string },
  recordVersion: number,
): Promise<ApiResult<Incident>> {
  return apiJson<Incident>(token, `/api/v1/incidents/${id}/transitions`, {
    method: "POST",
    headers: { "If-Match": ifMatchHeader(recordVersion) },
    body: JSON.stringify(body),
  });
}

export async function patchIncident(
  token: string,
  id: string,
  body: { assignee?: string; assignment_group?: string },
  recordVersion: number,
): Promise<ApiResult<Incident>> {
  return apiJson<Incident>(token, `/api/v1/incidents/${id}`, {
    method: "PATCH",
    headers: { "If-Match": ifMatchHeader(recordVersion) },
    body: JSON.stringify(body),
  });
}

export async function searchKnowledge(
  token: string,
  query: string,
): Promise<ApiResult<KnowledgeSearchList>> {
  return apiJson<KnowledgeSearchList>(token, "/api/v1/knowledge/search", {
    method: "POST",
    body: JSON.stringify({ query }),
  });
}

export async function listInvestigations(
  token: string,
  incidentId: string,
): Promise<ApiResult<InvestigationList>> {
  return apiJson<InvestigationList>(token, `/api/v1/incidents/${incidentId}/investigations`);
}

export async function getMajorIncident(
  token: string,
  incidentId: string,
): Promise<ApiResult<MajorIncident> | { ok: true; data: null }> {
  const result = await apiJson<MajorIncident>(token, `/api/v1/incidents/${incidentId}/major`);
  if (!result.ok && result.status === 404) {
    return { ok: true, data: null };
  }
  return result;
}

export async function declareMajorIncident(
  token: string,
  incidentId: string,
  body: { communications_cadence: string; commander?: string },
): Promise<ApiResult<MajorIncident>> {
  return apiJson<MajorIncident>(token, `/api/v1/incidents/${incidentId}/major`, {
    method: "POST",
    headers: { "Idempotency-Key": idempotencyKey() },
    body: JSON.stringify(body),
  });
}

export async function standDownMajorIncident(
  token: string,
  incidentId: string,
  reason: string,
): Promise<ApiResult<MajorIncident>> {
  return apiJson<MajorIncident>(token, `/api/v1/incidents/${incidentId}/major/stand-down`, {
    method: "POST",
    body: JSON.stringify({ reason }),
  });
}

export async function getMajorTimeline(
  token: string,
  incidentId: string,
): Promise<ApiResult<MajorTimeline>> {
  return apiJson<MajorTimeline>(token, `/api/v1/incidents/${incidentId}/timeline`);
}

export function formatApiError(result: { ok: false; problem: ProblemDoc; status: number }): string {
  return problemMessage(result.problem, `HTTP ${result.status}`);
}

export async function listEvents(token: string, cursor?: string): Promise<ApiResult<EventList>> {
  const query = cursor ? `?cursor=${encodeURIComponent(cursor)}` : "";
  return apiJson<EventList>(token, `/api/v1/events${query}`);
}

export async function listEventGroups(
  token: string,
  cursor?: string,
): Promise<ApiResult<EventGroupList>> {
  const query = cursor ? `?cursor=${encodeURIComponent(cursor)}` : "";
  return apiJson<EventGroupList>(token, `/api/v1/events/groups${query}`);
}

export async function getEventGroup(token: string, id: string): Promise<ApiResult<EventGroup>> {
  return apiJson<EventGroup>(token, `/api/v1/events/groups/${id}`);
}

export async function listEventWindows(token: string): Promise<ApiResult<EventWindowList>> {
  return apiJson<EventWindowList>(token, "/api/v1/events/windows");
}

export async function createEventWindow(
  token: string,
  body: {
    scope_type: string;
    scope_id: string;
    starts_at: string;
    ends_at: string;
    reason?: string;
  },
): Promise<ApiResult<EventWindow>> {
  return apiJson<EventWindow>(token, "/api/v1/events/windows", {
    method: "POST",
    headers: { "Idempotency-Key": idempotencyKey() },
    body: JSON.stringify(body),
  });
}

export async function listCmdbItems(token: string): Promise<ApiResult<CmdbItemList>> {
  return apiJson<CmdbItemList>(token, "/api/v1/cmdb/items");
}

export async function getCmdbImpact(token: string, id: string): Promise<ApiResult<ImpactGraph>> {
  return apiJson<ImpactGraph>(token, `/api/v1/cmdb/items/${id}/impact`);
}

export async function getServiceHealth(
  token: string,
  id: string,
): Promise<ApiResult<ServiceHealth> | { ok: true; data: null }> {
  const result = await apiJson<ServiceHealth>(token, `/api/v1/services/${id}/health`);
  if (!result.ok && result.status === 404) {
    return { ok: true, data: null };
  }
  return result;
}
