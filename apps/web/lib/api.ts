import { apiBaseUrl } from "@/lib/config";
import { type ProblemDoc, isProblemDoc, problemMessage } from "@/lib/problem";
import type { Me } from "@/lib/tenants";
import { restrictCatalogKnowledge, type CatalogKnowledgeHit } from "@/lib/catalog-knowledge";
import type {
  AgentRun,
  AgentSchedule,
  CmdbItem,
  CmdbItemList,
  CmdbItemWrite,
  CmdbRelationship,
  CmdbRelationshipList,
  EventGroup,
  EventGroupList,
  EventList,
  KnowledgeProposal,
  LabEvent,
  ReplayRun,
  RemediationSuggestion,
  EventWindow,
  EventWindowList,
  AuditEventList,
  ChangeRecord,
  ChangeRecordCreate,
  ChangeRecordList,
  ChangeRecordPatch,
  Connector,
  ConnectorDiagnostics,
  ConnectorList,
  ConnectorTestResult,
  FormRevision,
  FormRevisionList,
  FormRevisionTestResult,
  ImpactGraph,
  Incident,
  IncidentList,
  InvestigationList,
  KnowledgeArticle,
  KnowledgeArticleList,
  KnowledgeSearchList,
  LabTarget,
  LabTargetList,
  MajorIncident,
  MajorTimeline,
  Offering,
  OfferingList,
  PolicyEvaluationResult,
  ProblemList,
  ProblemRecord,
  RemediationPolicy,
  RemediationPolicyList,
  ServiceHealth,
  ServiceRequest,
  ServiceRequestList,
  SlaTimerList,
  Tenant,
  TenantList,
  TenantSetting,
  LabReport,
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

export async function listProblems(
  token: string,
  opts: { state?: string; cursor?: string } = {},
): Promise<ApiResult<ProblemList>> {
  return apiJson<ProblemList>(token, `/api/v1/problems${pageQuery(opts)}`);
}

export async function getProblem(token: string, id: string): Promise<ApiResult<ProblemRecord>> {
  return apiJson<ProblemRecord>(token, `/api/v1/problems/${id}`);
}

export async function createProblem(
  token: string,
  body: {
    summary: string;
    source?: string;
    description?: string;
    service_id?: string;
    configuration_item_id?: string;
    workaround?: string;
    evidence?: string[];
    hypotheses?: string[];
    incident_ids?: string[];
  },
): Promise<ApiResult<ProblemRecord>> {
  return apiJson<ProblemRecord>(token, "/api/v1/problems", {
    method: "POST",
    headers: { "Idempotency-Key": idempotencyKey() },
    body: JSON.stringify(body),
  });
}

export async function patchProblem(
  token: string,
  id: string,
  body: {
    summary?: string;
    description?: string | null;
    service_id?: string | null;
    configuration_item_id?: string | null;
    workaround?: string | null;
    confirmed_cause?: string | null;
    evidence?: string[];
    hypotheses?: string[];
  },
  recordVersion: number,
): Promise<ApiResult<ProblemRecord>> {
  return apiJson<ProblemRecord>(token, `/api/v1/problems/${id}`, {
    method: "PATCH",
    headers: { "If-Match": ifMatchHeader(recordVersion) },
    body: JSON.stringify(body),
  });
}

export async function transitionProblem(
  token: string,
  id: string,
  body: { to: string; reason?: string; confirmed_cause?: string },
): Promise<ApiResult<ProblemRecord>> {
  return apiJson<ProblemRecord>(token, `/api/v1/problems/${id}/transitions`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export async function linkProblemIncident(
  token: string,
  id: string,
  incidentId: string,
): Promise<ApiResult<ProblemRecord>> {
  return apiJson<ProblemRecord>(token, `/api/v1/problems/${id}/incidents`, {
    method: "POST",
    body: JSON.stringify({ incident_id: incidentId }),
  });
}

export async function searchKnowledge(
  token: string,
  query: string,
  opts: { platform?: string; errorCodes?: string[] } = {},
): Promise<ApiResult<KnowledgeSearchList>> {
  const body: Record<string, unknown> = { query };
  if (opts.platform) {
    body.platform = opts.platform;
  }
  if (opts.errorCodes?.length) {
    body.error_codes = opts.errorCodes;
  }
  return apiJson<KnowledgeSearchList>(token, "/api/v1/knowledge/search", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export async function listKnowledgeArticles(
  token: string,
  opts: { cursor?: string; size?: number } = {},
): Promise<ApiResult<KnowledgeArticleList>> {
  return apiJson<KnowledgeArticleList>(
    token,
    `/api/v1/knowledge/articles${pageQuery({ cursor: opts.cursor, size: opts.size })}`,
  );
}

export async function getKnowledgeArticle(
  token: string,
  id: string,
): Promise<ApiResult<KnowledgeArticle>> {
  return apiJson<KnowledgeArticle>(token, `/api/v1/knowledge/articles/${id}`);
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

export async function applyEventAction(
  token: string,
  id: string,
  action: "close" | "own" | "acknowledge" | "suppress",
  recordVersion: number,
): Promise<ApiResult<LabEvent>> {
  return apiJson<LabEvent>(token, `/api/v1/events/${id}/actions`, {
    method: "POST",
    headers: { "If-Match": ifMatchHeader(recordVersion) },
    body: JSON.stringify({ action }),
  });
}

export async function listEvents(
  token: string,
  cursor?: string,
  size?: number,
): Promise<ApiResult<EventList>> {
  const params = new URLSearchParams();
  if (cursor) {
    params.set("page[cursor]", cursor);
  }
  if (size) {
    params.set("page[size]", String(size));
  }
  const query = params.size ? `?${params.toString()}` : "";
  return apiJson<EventList>(token, `/api/v1/events${query}`);
}

export async function createLabEvent(
  token: string,
  body: {
    source: string;
    external_id: string;
    event_class: string;
    severity: string;
    status: string;
    summary: string;
    observed_at: string;
    resource: { identity: string; name: string };
    labels: Record<string, string>;
    metrics: { name: string; value: number };
    extensions: { error_code: string; ci_class: string };
  },
): Promise<ApiResult<LabEvent>> {
  return apiJson<LabEvent>(token, "/api/v1/events", {
    method: "POST",
    headers: { "Idempotency-Key": idempotencyKey() },
    body: JSON.stringify(body),
  });
}

export async function getEvent(
  token: string,
  id: string,
  opts: { includeGraph?: boolean; include?: string } = {},
): Promise<ApiResult<LabEvent>> {
  const tokens: string[] = [];
  if (opts.includeGraph) {
    tokens.push("graph");
  }
  if (opts.include) {
    for (const part of opts.include.split(",")) {
      const token = part.trim();
      if (token && !tokens.includes(token)) {
        tokens.push(token);
      }
    }
  }
  // Neighborhood still uses include=graph. RCA uses include=rca,impact,itsm.
  const query = tokens.length ? `?include=${tokens.join(",")}` : "";
  return apiJson<LabEvent>(token, `/api/v1/events/${id}${query}`);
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

export async function listCmdbItems(
  token: string,
  opts: { ciClass?: string; cursor?: string; size?: number } = {},
): Promise<ApiResult<CmdbItemList>> {
  const params = new URLSearchParams();
  if (opts.ciClass) {
    params.set("ci_class", opts.ciClass);
  }
  if (opts.cursor) {
    params.set("page[cursor]", opts.cursor);
  }
  if (opts.size) {
    params.set("page[size]", String(opts.size));
  }
  const query = params.toString();
  return apiJson<CmdbItemList>(token, `/api/v1/cmdb/items${query ? `?${query}` : ""}`);
}

export async function getCmdbItem(token: string, id: string): Promise<ApiResult<CmdbItem>> {
  return apiJson<CmdbItem>(token, `/api/v1/cmdb/items/${id}`);
}

export async function createCmdbItem(
  token: string,
  body: CmdbItemWrite,
): Promise<ApiResult<CmdbItem>> {
  return apiJson<CmdbItem>(token, "/api/v1/cmdb/items", {
    method: "POST",
    headers: { "Idempotency-Key": idempotencyKey() },
    body: JSON.stringify(body),
  });
}

export async function patchCmdbItem(
  token: string,
  id: string,
  body: Partial<CmdbItemWrite>,
  recordVersion: number,
): Promise<ApiResult<CmdbItem>> {
  return apiJson<CmdbItem>(token, `/api/v1/cmdb/items/${id}`, {
    method: "PATCH",
    headers: { "If-Match": ifMatchHeader(recordVersion) },
    body: JSON.stringify(body),
  });
}

export async function listCmdbRelationships(
  token: string,
  opts: { fromItemId?: string; cursor?: string; size?: number } = {},
): Promise<ApiResult<CmdbRelationshipList>> {
  const params = new URLSearchParams();
  if (opts.fromItemId) {
    params.set("from_item_id", opts.fromItemId);
  }
  if (opts.cursor) {
    params.set("page[cursor]", opts.cursor);
  }
  if (opts.size) {
    params.set("page[size]", String(opts.size));
  }
  const query = params.toString();
  return apiJson<CmdbRelationshipList>(
    token,
    `/api/v1/cmdb/relationships${query ? `?${query}` : ""}`,
  );
}

export async function createCmdbRelationship(
  token: string,
  body: { from_item_id: string; to_item_id: string; rel_type: string; source?: string },
): Promise<ApiResult<CmdbRelationship>> {
  return apiJson<CmdbRelationship>(token, "/api/v1/cmdb/relationships", {
    method: "POST",
    headers: { "Idempotency-Key": idempotencyKey() },
    body: JSON.stringify(body),
  });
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

function pageQuery(opts: { cursor?: string; state?: string; size?: number } = {}): string {
  const params = new URLSearchParams();
  if (opts.cursor) {
    params.set("page[cursor]", opts.cursor);
  }
  if (opts.state) {
    params.set("state", opts.state);
  }
  if (opts.size) {
    params.set("page[size]", String(opts.size));
  }
  const query = params.toString();
  return query ? `?${query}` : "";
}

export async function listOfferings(
  token: string,
  cursor?: string,
): Promise<ApiResult<OfferingList>> {
  return apiJson<OfferingList>(token, `/api/v1/catalog/offerings${pageQuery({ cursor })}`);
}

export async function getOffering(token: string, id: string): Promise<ApiResult<Offering>> {
  return apiJson<Offering>(token, `/api/v1/catalog/offerings/${id}`);
}

export async function listOfferingForms(
  token: string,
  offeringId: string,
): Promise<ApiResult<FormRevisionList>> {
  return apiJson<FormRevisionList>(token, `/api/v1/catalog/offerings/${offeringId}/forms`);
}

export async function getOfferingForm(
  token: string,
  offeringId: string,
  revision: number,
): Promise<ApiResult<FormRevision>> {
  return apiJson<FormRevision>(
    token,
    `/api/v1/catalog/offerings/${offeringId}/forms/${revision}`,
  );
}

export async function getPublishedOfferingForm(
  token: string,
  offeringId: string,
): Promise<ApiResult<FormRevision | null>> {
  const listed = await listOfferingForms(token, offeringId);
  if (!listed.ok) {
    return listed;
  }
  const published = listed.data.data.find((item) => item.lifecycle === "published");
  if (!published) {
    return { ok: true, data: null };
  }
  return getOfferingForm(token, offeringId, published.revision);
}

export async function createRequest(
  token: string,
  body: {
    summary: string;
    offering_id: string;
    form_values?: Record<string, unknown>;
    entitlement?: string;
  },
): Promise<ApiResult<ServiceRequest>> {
  return apiJson<ServiceRequest>(token, "/api/v1/requests", {
    method: "POST",
    headers: { "Idempotency-Key": idempotencyKey() },
    body: JSON.stringify(body),
  });
}

export async function listRequests(
  token: string,
  opts: { state?: string; cursor?: string } = {},
): Promise<ApiResult<ServiceRequestList>> {
  return apiJson<ServiceRequestList>(
    token,
    `/api/v1/requests${pageQuery({ cursor: opts.cursor, state: opts.state })}`,
  );
}

export async function getRequest(token: string, id: string): Promise<ApiResult<ServiceRequest>> {
  return apiJson<ServiceRequest>(token, `/api/v1/requests/${id}`);
}

export async function transitionRequest(
  token: string,
  id: string,
  body: { to: string; reason?: string },
): Promise<ApiResult<ServiceRequest>> {
  return apiJson<ServiceRequest>(token, `/api/v1/requests/${id}/transitions`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export async function searchCatalogKnowledge(
  token: string,
  query: string,
): Promise<ApiResult<{ data: CatalogKnowledgeHit[] }>> {
  const result = await searchKnowledge(token, query);
  if (!result.ok) {
    return result;
  }
  return { ok: true, data: { data: restrictCatalogKnowledge(result.data.data) } };
}

export async function listTenants(
  token: string,
  cursor?: string,
): Promise<ApiResult<TenantList>> {
  return apiJson<TenantList>(token, `/api/v1/tenants${pageQuery({ cursor })}`);
}

export async function getTenant(token: string, id: string): Promise<ApiResult<Tenant>> {
  return apiJson<Tenant>(token, `/api/v1/tenants/${id}`);
}

export async function putTenantSetting(
  token: string,
  key: string,
  value: Record<string, unknown>,
): Promise<ApiResult<TenantSetting>> {
  return apiJson<TenantSetting>(token, `/api/v1/tenants/settings/${encodeURIComponent(key)}`, {
    method: "PUT",
    body: JSON.stringify({ value }),
  });
}

export async function listConnectors(
  token: string,
  cursor?: string,
): Promise<ApiResult<ConnectorList>> {
  return apiJson<ConnectorList>(token, `/api/v1/connectors${pageQuery({ cursor })}`);
}

export async function getConnector(token: string, id: string): Promise<ApiResult<Connector>> {
  return apiJson<Connector>(token, `/api/v1/connectors/${id}`);
}

export async function testConnectorConnection(
  token: string,
  id: string,
): Promise<ApiResult<ConnectorTestResult>> {
  return apiJson<ConnectorTestResult>(token, `/api/v1/connectors/${id}/test-connection`, {
    method: "POST",
  });
}

export async function diagnoseConnector(
  token: string,
  id: string,
  targetId: string,
): Promise<ApiResult<ConnectorDiagnostics>> {
  return apiJson<ConnectorDiagnostics>(token, `/api/v1/connectors/${id}/diagnostics`, {
    method: "POST",
    body: JSON.stringify({ target_id: targetId }),
  });
}

export async function listTargets(
  token: string,
  cursor?: string,
): Promise<ApiResult<LabTargetList>> {
  return apiJson<LabTargetList>(token, `/api/v1/targets${pageQuery({ cursor })}`);
}

export async function getTarget(token: string, id: string): Promise<ApiResult<LabTarget>> {
  return apiJson<LabTarget>(token, `/api/v1/targets/${id}`);
}

export async function diagnoseTarget(
  token: string,
  id: string,
): Promise<ApiResult<ConnectorDiagnostics>> {
  return apiJson<ConnectorDiagnostics>(token, `/api/v1/targets/${id}/diagnostics`, {
    method: "POST",
  });
}

export async function listPolicies(
  token: string,
  cursor?: string,
): Promise<ApiResult<RemediationPolicyList>> {
  return apiJson<RemediationPolicyList>(token, `/api/v1/policies${pageQuery({ cursor })}`);
}

export async function getPolicy(token: string, id: string): Promise<ApiResult<RemediationPolicy>> {
  return apiJson<RemediationPolicy>(token, `/api/v1/policies/${id}`);
}

export async function evaluatePolicy(
  token: string,
  body: Record<string, unknown>,
): Promise<ApiResult<PolicyEvaluationResult>> {
  return apiJson<PolicyEvaluationResult>(token, "/api/v1/policies/evaluate", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export async function publishOfferingForm(
  token: string,
  offeringId: string,
  revision: number,
): Promise<ApiResult<FormRevision>> {
  return apiJson<FormRevision>(
    token,
    `/api/v1/catalog/offerings/${offeringId}/forms/${revision}/publish`,
    {
      method: "POST",
      body: JSON.stringify({}),
    },
  );
}

export async function testOfferingForm(
  token: string,
  offeringId: string,
  revision: number,
  formValues: Record<string, unknown>,
): Promise<ApiResult<FormRevisionTestResult>> {
  return apiJson<FormRevisionTestResult>(
    token,
    `/api/v1/catalog/offerings/${offeringId}/forms/${revision}/test`,
    {
      method: "POST",
      body: JSON.stringify({ form_values: formValues }),
    },
  );
}

export async function listAuditEvents(
  token: string,
  cursor?: string,
): Promise<ApiResult<AuditEventList>> {
  return apiJson<AuditEventList>(token, `/api/v1/audit/events${pageQuery({ cursor })}`);
}

export async function listAgentSchedules(
  token: string,
): Promise<ApiResult<{ data: AgentSchedule[] }>> {
  return apiJson<{ data: AgentSchedule[] }>(token, "/api/v1/agents/schedules");
}

export async function listAgentRuns(token: string): Promise<ApiResult<{ data: AgentRun[] }>> {
  return apiJson<{ data: AgentRun[] }>(token, "/api/v1/agents/runs");
}

export async function runAgentSchedule(
  token: string,
  scheduleId: string,
): Promise<ApiResult<AgentRun>> {
  return apiJson<AgentRun>(token, `/api/v1/agents/schedules/${scheduleId}/run`, {
    method: "POST",
    body: JSON.stringify({}),
  });
}

export async function cancelAgentRun(token: string, runId: string): Promise<ApiResult<AgentRun>> {
  return apiJson<AgentRun>(token, `/api/v1/agents/runs/${runId}/cancel`, {
    method: "POST",
    body: JSON.stringify({}),
  });
}

export async function listIntelligenceProposals(
  token: string,
): Promise<ApiResult<{ data: KnowledgeProposal[] }>> {
  return apiJson<{ data: KnowledgeProposal[] }>(token, "/api/v1/intelligence/proposals");
}

export async function reviewIntelligenceProposal(
  token: string,
  proposalId: string,
  action: "approve" | "reject" | "publish",
): Promise<ApiResult<KnowledgeProposal>> {
  return apiJson<KnowledgeProposal>(
    token,
    `/api/v1/intelligence/proposals/${proposalId}/${action}`,
    { method: "POST", body: JSON.stringify({}) },
  );
}

export async function listIntelligenceReplays(
  token: string,
): Promise<ApiResult<{ data: ReplayRun[] }>> {
  return apiJson<{ data: ReplayRun[] }>(token, "/api/v1/intelligence/replays");
}

export async function startIntelligenceReplay(token: string): Promise<ApiResult<ReplayRun>> {
  return apiJson<ReplayRun>(token, "/api/v1/intelligence/replays", {
    method: "POST",
    body: JSON.stringify({ mode: "SHADOW" }),
  });
}

export async function listIntelligenceRemediations(
  token: string,
): Promise<ApiResult<{ data: RemediationSuggestion[]; mocked: boolean; live_execute: boolean }>> {
  return apiJson<{ data: RemediationSuggestion[]; mocked: boolean; live_execute: boolean }>(
    token,
    "/api/v1/intelligence/remediations",
  );
}

export async function fetchLabReport(token: string): Promise<ApiResult<LabReport>> {
  return apiJson<LabReport>(token, "/api/v1/reports");
}

export async function listChanges(
  token: string,
  opts: { state?: string; cursor?: string } = {},
): Promise<ApiResult<ChangeRecordList>> {
  return apiJson<ChangeRecordList>(
    token,
    `/api/v1/changes${pageQuery({ cursor: opts.cursor, state: opts.state })}`,
  );
}

export async function getChange(token: string, id: string): Promise<ApiResult<ChangeRecord>> {
  return apiJson<ChangeRecord>(token, `/api/v1/changes/${id}`);
}

export async function createChange(
  token: string,
  body: ChangeRecordCreate,
): Promise<ApiResult<ChangeRecord>> {
  return apiJson<ChangeRecord>(token, "/api/v1/changes", {
    method: "POST",
    headers: { "Idempotency-Key": idempotencyKey() },
    body: JSON.stringify(body),
  });
}

export async function patchChange(
  token: string,
  id: string,
  body: ChangeRecordPatch,
  recordVersion: number,
): Promise<ApiResult<ChangeRecord>> {
  return apiJson<ChangeRecord>(token, `/api/v1/changes/${id}`, {
    method: "PATCH",
    headers: { "If-Match": ifMatchHeader(recordVersion) },
    body: JSON.stringify(body),
  });
}

export async function transitionChange(
  token: string,
  id: string,
  body: { to: string; reason?: string; post_implementation_review?: string },
): Promise<ApiResult<ChangeRecord>> {
  return apiJson<ChangeRecord>(token, `/api/v1/changes/${id}/transitions`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export async function linkChangeIncident(
  token: string,
  id: string,
  incidentId: string,
): Promise<ApiResult<ChangeRecord>> {
  return apiJson<ChangeRecord>(token, `/api/v1/changes/${id}/incidents`, {
    method: "POST",
    body: JSON.stringify({ incident_id: incidentId }),
  });
}
