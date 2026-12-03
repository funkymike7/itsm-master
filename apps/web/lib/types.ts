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
};

export type KnowledgeSearchList = {
  data: KnowledgeHit[];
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
