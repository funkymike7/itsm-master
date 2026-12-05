export type Incident = {
  id: string;
  display_id: string;
  tenant_id: string;
  summary: string;
  description?: string | null;
  impact?: string | null;
  urgency?: string | null;
  priority: string;
  state: string;
  service_id?: string | null;
  configuration_item_id?: string | null;
  assignment_group?: string | null;
  assignee?: string | null;
  related_events?: unknown[];
  related_knowledge?: unknown[];
  activities?: IncidentActivity[];
  created_at?: string;
  updated_at?: string;
  record_version: number;
};

export type IncidentActivity = {
  id: string;
  kind: string;
  visibility: string;
  body?: string | null;
  actor: string;
  occurred_at: string;
};

export type IncidentList = {
  data: Incident[];
  next_cursor: string | null;
};

export type LinkedIncident = {
  id: string;
  display_id: string;
  summary: string;
  state: string;
};

export type ProblemRecord = {
  id: string;
  display_id: string;
  tenant_id: string;
  source?: string | null;
  summary: string;
  description?: string | null;
  state: string;
  service_id?: string | null;
  configuration_item_id?: string | null;
  evidence?: unknown[];
  hypotheses?: unknown[];
  confirmed_cause?: string | null;
  workaround?: string | null;
  recurrence_count: number;
  linked_changes?: unknown[];
  linked_incidents?: LinkedIncident[];
  activities?: IncidentActivity[];
  created_at?: string;
  updated_at?: string;
  record_version: number;
};

export type ProblemList = {
  data: ProblemRecord[];
  next_cursor: string | null;
};

export type SlaTimerList = {
  data: import("./sla").SlaTimer[];
  next_cursor: string | null;
};

export type KnowledgeHit = {
  id: string;
  display_id: string;
  title?: string;
  score: number;
  error_codes?: string[];
  platform?: string | null;
  symptoms?: string | null;
};

export type KnowledgeSearchList = {
  data: KnowledgeHit[];
};

export type KnowledgeArticle = {
  id: string;
  display_id: string;
  title?: string | null;
  symptoms?: string | null;
  keywords?: string | null;
  error_codes?: string[];
  platform?: string | null;
  version?: string | null;
  impact?: string | null;
  diagnostic_procedure?: string | null;
  proposed_resolution?: string | null;
  hypotheses?: string[];
  confirmed_cause?: string | null;
  prerequisites?: string | null;
  risks?: string | null;
  rollback_applicability?: string | null;
  validation_criteria?: string | null;
  lifecycle: string;
  visibility?: string;
  uncertainty?: string | null;
  expired?: boolean;
};

export type KnowledgeArticleList = {
  data: KnowledgeArticle[];
  next_cursor: string | null;
};

export type Investigation = {
  id: string;
  display_id: string;
  state: string;
  hypotheses?: string[];
  citation_revision_ids?: string[];
};

export type InvestigationList = {
  data: Investigation[];
  next_cursor?: string | null;
};

export type MajorIncident = {
  incident_id: string;
  display_id?: string;
  commander?: string | null;
  communications_cadence: string;
  status: string;
  priority?: string;
  state?: string;
};

export type EventGraphRelationship = {
  id: string;
  display_id: string;
  source_event_id: string;
  target_event_id: string;
  relationship_type: string;
  view_type?: string;
  derived_inverse?: boolean;
  direction: string;
  status: string;
  peer_event_id?: string;
  inverse_view_type?: string;
};

export type EventGraphNode = {
  id: string;
  display_id: string;
  summary?: string | null;
  severity?: string | null;
  status?: string | null;
};

export type EventGraphNeighborhood = {
  nodes: EventGraphNode[];
  edges: EventGraphRelationship[];
  truncated: boolean;
  max_depth: number;
};

export type EventGraphGroup = {
  id: string;
  display_id?: string | null;
  status?: string | null;
  label?: string | null;
  kind?: string;
};

export type EventGraph = {
  relationships: EventGraphRelationship[];
  neighborhood: EventGraphNeighborhood;
  correlation_groups: EventGraphGroup[];
};

export type RootCauseCandidate = {
  event_id: string;
  display_id?: string | null;
  summary?: string | null;
  role: string;
  score: number;
  coverage?: number;
  is_alternative?: boolean;
  evidence_for: string[];
  evidence_against: string[];
};

export type RootCauseAssessment = {
  id: string;
  display_id: string;
  event_id: string;
  status: string;
  confirmed: boolean;
  confirmation_owner?: string;
  selected_event_id?: string | null;
  alternative_root_ids: string[];
  candidates: RootCauseCandidate[];
  score?: number | null;
  coverage?: number | null;
  explanation?: string | null;
};

export type RootCausePayload = {
  latest: RootCauseAssessment | null;
  identification_is_authority: boolean;
  confirmation_owner: string;
};

export type ImpactService = {
  id: string;
  display_id?: string | null;
  name?: string | null;
  ci_class?: string | null;
};

export type ImpactAssessment = {
  id: string;
  display_id: string;
  event_id: string;
  outage: boolean;
  redundancy_applied: boolean;
  observed_versus_inferred: string;
  affected_user_count?: number | null;
  affected_customer_count?: number | null;
  impact_confidence?: number | null;
  health_status: string;
  business_impact_summary?: string | null;
  affected_services: ImpactService[];
  healthy_redundant_peers: ImpactService[];
  topology_snapshot_id?: string | null;
};

export type ImpactPayload = {
  latest: ImpactAssessment | null;
  unknown_counts_are_null: boolean;
  redundancy_does_not_imply_outage: boolean;
};

export type EventRecordLink = {
  id: string;
  display_id: string;
  event_id: string;
  related_type: string;
  related_id?: string | null;
  related_display_id?: string | null;
  relationship_type: string;
  status: string;
};

export type ItsmLinksPayload = {
  event_id: string;
  event_status: string;
  links: EventRecordLink[];
  independent_lifecycle: boolean;
};

export type LabEvent = {
  id: string;
  display_id: string;
  source: string;
  event_class?: string;
  severity?: string;
  status?: string;
  summary?: string;
  labels?: Record<string, unknown>;
  resource?: Record<string, unknown>;
  fingerprint?: string;
  occurrence_count?: number;
  last_seen?: string;
  correlation_group_id?: string | null;
  suppressed?: boolean;
  extensions?: Record<string, unknown> | null;
  record_version?: number;
  maintenance_window_id?: string | null;
  graph?: EventGraph;
  root_cause?: RootCausePayload;
  impact?: ImpactPayload;
  itsm_links?: ItsmLinksPayload;
  proposals?: { items: KnowledgeProposal[]; unpublished_until_review: boolean };
  feedback?: FeedbackLabel[];
  remediation?: RemediationPayload;
};

export type AgentSchedule = {
  id: string;
  display_id: string;
  job_type: string;
  cron_utc: string;
  enabled: boolean;
  next_run_at?: string | null;
  last_run_at?: string | null;
  timeout_seconds: number;
  max_attempts: number;
  lease_seconds: number;
  budget_units: number;
  budget_used: number;
};

export type AgentRun = {
  id: string;
  display_id: string;
  schedule_id: string;
  status: string;
  attempt: number;
  lease_owner?: string | null;
  lease_expires_at?: string | null;
  error_code?: string | null;
  error_detail?: string | null;
  cancelled_at?: string | null;
  result?: Record<string, unknown>;
};

export type KnowledgeProposal = {
  id: string;
  display_id: string;
  status: string;
  target_kind: string;
  author_subject: string;
  reviewer_subject?: string | null;
  published_at?: string | null;
  regression_status: string;
  provenance?: Record<string, unknown>;
  unpublished?: boolean;
};

export type FeedbackLabel = {
  id: string;
  display_id: string;
  event_id: string;
  label: string;
  notes?: string | null;
};

export type ReplayRun = {
  id: string;
  display_id: string;
  mode: string;
  status: string;
  metrics?: Record<string, unknown>;
  calibration?: {
    display_id: string;
    brier_score?: number | null;
    sample_size: number;
    production_weights_changed: boolean;
  } | null;
};

export type RemediationSuggestion = {
  id: string;
  display_id: string;
  event_id: string;
  auto_remediation?: string | null;
  identification_score?: number | null;
  high_confidence: boolean;
  executable: boolean;
  status: string;
  approval_id?: string | null;
  execution_id?: string | null;
  attempt_count: number;
  max_attempts: number;
  last_error_code?: string | null;
  child_events_uncleared: boolean;
  mocked: boolean;
  live_execute: boolean;
};

export type RemediationPayload = {
  items: RemediationSuggestion[];
  mocked: boolean;
  live_execute: boolean;
  child_events_uncleared: boolean;
  auto_remediation_is_metadata: boolean;
};

export type EventList = {
  data: LabEvent[];
  next_cursor?: string | null;
};

export type EventGroup = {
  id: string;
  display_id: string;
  status: string;
  rule: string;
  flap_count: number;
  flapping?: boolean;
  incident_id?: string | null;
  member_ids?: string[];
};

export type EventGroupList = {
  data: EventGroup[];
  next_cursor?: string | null;
};

export type EventWindow = {
  id: string;
  display_id: string;
  scope_type: string;
  scope_id: string;
  starts_at: string;
  ends_at: string;
  reason?: string | null;
};

export type EventWindowList = {
  data: EventWindow[];
  next_cursor?: string | null;
};

export type CmdbItem = {
  id: string;
  display_id: string;
  name: string;
  ci_class: string;
  source?: string;
  external_id?: string;
  environment?: string | null;
  owner?: string | null;
  lifecycle?: string;
  version?: string | null;
  last_seen?: string | null;
  confidence?: number;
  reconciliation_status?: string;
  attributes?: Record<string, unknown>;
  record_version: number;
  created_at?: string;
  updated_at?: string;
};

export type CmdbItemList = {
  data: CmdbItem[];
  next_cursor?: string | null;
};

export type CmdbItemWrite = {
  name: string;
  ci_class: string;
  external_id: string;
  source?: string;
  environment?: string | null;
  owner?: string | null;
  lifecycle?: string;
  version?: string | null;
  confidence?: number;
  reconciliation_status?: string;
};

export type CmdbRelationship = {
  id: string;
  display_id: string;
  from_item_id: string;
  to_item_id: string;
  rel_type: string;
  source?: string;
  ended_at?: string | null;
  record_version: number;
};

export type CmdbRelationshipList = {
  data: CmdbRelationship[];
  next_cursor?: string | null;
};

export type ImpactNode = {
  id: string;
  display_id?: string;
  name?: string;
  ci_class?: string;
  depth?: number;
};

export type ImpactEdge = {
  from_id: string;
  to_id: string;
  rel_type?: string;
};

export type ImpactGraph = {
  root_id: string;
  max_depth: number;
  truncated: boolean;
  nodes: ImpactNode[];
  edges: ImpactEdge[];
};

export type ServiceHealth = {
  id: string;
  status: string;
  basis: string;
  detail?: string;
  open_event_count?: number;
};

export type MajorTimeline = {
  incident_id: string;
  data: Array<{
    id: string;
    kind: string;
    summary: string;
    actor?: string;
    occurred_at?: string;
  }>;
};

export type Offering = {
  id: string;
  display_id: string;
  tenant_id: string;
  name: string;
  description?: string | null;
  owner?: string | null;
  sla_target?: string | null;
  requires_approval?: boolean;
  requires_entitlement?: boolean;
  schema_version?: number;
  state?: string;
  record_version: number;
};

export type OfferingList = {
  data: Offering[];
  next_cursor: string | null;
};

export type FormRevision = {
  id: string;
  offering_id: string;
  tenant_id: string;
  revision: number;
  digest_sha256: string;
  document: Record<string, unknown>;
  lifecycle: "draft" | "published" | "retired" | string;
  record_version: number;
};

export type FormRevisionList = {
  offering_id: string;
  data: FormRevision[];
};

export type WorkOrder = {
  id: string;
  display_id: string;
  tenant_id: string;
  request_id: string;
  state: string;
  summary: string;
  assignee?: string | null;
  depends_on_id?: string | null;
  record_version: number;
};

export type ServiceRequest = {
  id: string;
  display_id: string;
  tenant_id: string;
  offering_id?: string;
  state: string;
  summary: string;
  form_values?: Record<string, unknown>;
  requester?: string | null;
  work_orders?: WorkOrder[];
  record_version: number;
  created_at?: string;
  updated_at?: string;
};

export type ServiceRequestList = {
  data: ServiceRequest[];
  next_cursor: string | null;
};

export type ChangeLinkedIncident = {
  id: string;
  display_id: string;
  summary?: string | null;
  state?: string | null;
};

export type ChangeRecord = {
  id: string;
  display_id: string;
  tenant_id: string;
  change_type: string;
  summary: string;
  description?: string | null;
  state: string;
  risk?: string | null;
  impact?: string | null;
  urgency?: string | null;
  change_model?: string | null;
  service_id?: string | null;
  affected_services?: string[];
  affected_cis?: string[];
  window_start?: string | null;
  window_end?: string | null;
  conflict_check_status?: string | null;
  implementation_plan?: string | null;
  test_plan?: string | null;
  recovery_plan?: string | null;
  authorization_kind?: string | null;
  authorized_by?: string | null;
  authorized_at?: string | null;
  post_implementation_review?: string | null;
  record_version: number;
  created_at?: string;
  updated_at?: string;
  activities?: IncidentActivity[];
  linked_incidents?: ChangeLinkedIncident[];
};

export type ChangeRecordList = {
  data: ChangeRecord[];
  next_cursor: string | null;
};

export type ChangeRecordCreate = {
  summary: string;
  change_type: string;
  description?: string;
  risk?: string;
  impact?: string;
  urgency?: string;
  change_model?: string;
  service_id?: string;
  affected_services?: string[];
  affected_cis?: string[];
  window_start?: string | null;
  window_end?: string | null;
  implementation_plan?: string;
  test_plan?: string;
  recovery_plan?: string;
  incident_ids?: string[];
};

export type ChangeRecordPatch = {
  summary?: string;
  description?: string | null;
  risk?: string;
  impact?: string;
  urgency?: string;
  change_model?: string | null;
  service_id?: string | null;
  affected_services?: string[];
  affected_cis?: string[];
  window_start?: string | null;
  window_end?: string | null;
  implementation_plan?: string | null;
  test_plan?: string | null;
  recovery_plan?: string | null;
  post_implementation_review?: string | null;
};

export type Tenant = {
  id: string;
  slug: string;
  name: string;
  record_version: number;
};

export type TenantList = {
  data: Tenant[];
  next_cursor: string | null;
};

export type TenantSetting = {
  id?: string;
  tenant_id?: string;
  key: string;
  value: Record<string, unknown>;
  record_version: number;
};

export type Connector = {
  id: string;
  display_id: string;
  tenant_id?: string;
  platform: string;
  mode: string;
  enabled?: boolean;
  capability_document?: Record<string, unknown>;
  credential_ref?: string | null;
  record_version: number;
  created_at?: string | null;
  updated_at?: string | null;
};

export type ConnectorList = {
  data: Connector[];
  next_cursor?: string | null;
};

export type ConnectorTestResult = {
  ok: boolean;
  mutated: boolean;
  connector_id?: string;
  record_version: number;
};

export type ConnectorDiagnostics = {
  target_id: string;
  status: string;
  memory_bytes?: number;
  events?: unknown[];
  mutated: boolean;
  connector_id?: string;
  record_version: number;
};

export type LabTarget = {
  id: string;
  display_id: string;
  tenant_id?: string;
  target_id: string;
  platform?: string;
  environment: string;
  connector_id: string;
  configuration_item_id?: string | null;
  labels?: Record<string, unknown>;
  record_version: number;
  created_at?: string | null;
  updated_at?: string | null;
};

export type LabTargetList = {
  data: LabTarget[];
  next_cursor?: string | null;
};

export type RemediationPolicy = {
  id: string;
  display_id: string;
  tenant_id: string;
  policy_key: string;
  lifecycle: string;
  current_revision_id?: string | null;
  revision?: number | null;
  digest_sha256?: string | null;
  document?: Record<string, unknown>;
  record_version: number;
  created_at?: string | null;
  updated_at?: string | null;
};

export type RemediationPolicyList = {
  data: RemediationPolicy[];
  next_cursor?: string | null;
};

export type PolicyEvaluationResult = {
  decision: "allow" | "deny" | string;
  reasons: string[];
  policy_key?: string | null;
  policy_version?: number | null;
  policy_digest?: string | null;
  record_version?: number;
};

export type FormRevisionTestResult = {
  valid: boolean;
  offering_id: string;
  revision: number;
  lifecycle?: string;
};

export type AuditEvent = {
  id: string;
  tenant_id: string;
  actor: string;
  action: string;
  resource_type: string;
  resource_id?: string | null;
  correlation_id?: string | null;
  occurred_at: string;
  summary?: string | null;
};

export type AuditEventList = {
  data: AuditEvent[];
  next_cursor?: string | null;
};

export type LabReportCard = {
  key: string;
  label: string;
  value: number;
  source: string;
  denominator: string;
};

export type LabReportTrendPoint = {
  date: string;
  value: number;
};

export type LabReportTrend = {
  key: string;
  label: string;
  unit: string;
  source: string;
  denominator: string;
  points: LabReportTrendPoint[];
};

export type LabReport = {
  id: string;
  tenant_id: string;
  generated_at: string;
  source: string;
  cards: LabReportCard[];
  trend: LabReportTrend;
  denominators: Record<string, string>;
  grafana: boolean;
  execute: boolean;
};
