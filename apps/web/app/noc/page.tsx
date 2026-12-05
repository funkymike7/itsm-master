import Link from "next/link";

import { AgentsList } from "@/app/noc/agents-list";
import { ArchitectureMap } from "@/app/noc/architecture-map";
import { EventGraphMap } from "@/app/noc/event-graph";
import { EventGraphList } from "@/app/noc/event-graph-list";
import { ImpactList } from "@/app/noc/impact-list";
import { ImpactTree } from "@/app/noc/impact-tree";
import { ItsmLinksList } from "@/app/noc/itsm-links-list";
import { KnowledgeConfidenceList } from "@/components/knowledge-confidence-list";
import { ProposalsList } from "@/app/noc/proposals-list";
import { RcaList } from "@/app/noc/rca-list";
import { RemediationsList } from "@/app/noc/remediations-list";
import { ReplayList } from "@/app/noc/replay-list";
import { EventTestForm } from "@/app/noc/event-test-form";
import { WindowForm } from "@/app/noc/window-form";
import {
  cancelRunAction,
  reviewProposalAction,
  runScheduleAction,
  startReplayAction,
} from "@/app/noc/actions";
import { AppShell } from "@/components/app-shell";
import { PageHeader } from "@/components/page-header";
import { ProblemAlert } from "@/components/problem-alert";
import { SignInWall } from "@/components/sign-in-wall";
import { SortHeader } from "@/components/sort-header";
import { StatusBadge } from "@/components/status-badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Select } from "@/components/ui/input";
import {
  fetchMe,
  formatApiError,
  getCmdbImpact,
  getEvent,
  getEventGroup,
  getServiceHealth,
  listAgentRuns,
  listAgentSchedules,
  listCmdbItems,
  listCmdbRelationships,
  listEventGroups,
  listEventWindows,
  listEvents,
  listIntelligenceProposals,
  listIntelligenceRemediations,
  listIntelligenceReplays,
  searchKnowledge,
} from "@/lib/api";
import { readSession } from "@/lib/cookies";
import { eventHost, type EventHostItem } from "@/lib/event-host";
import { eventIdHref } from "@/lib/event-href";
import { isEventTestClass } from "@/lib/event-test";
import { eventSeverityRowClass, eventStatusLabel } from "@/lib/event-status";
import { impactForest } from "@/lib/impact-tree";
import { canSeeNoc } from "@/lib/roles";
import { nextSortDirection, parseSortDirection, sortRows } from "@/lib/table-sort";
import { tenantNameFromMe } from "@/lib/tenants";
import { cn } from "@/lib/utils";

export const dynamic = "force-dynamic";

const VIEWS = [
  { id: "stream", label: "Event stream" },
  { id: "groups", label: "Groups" },
  { id: "windows", label: "Maintenance" },
  { id: "topology", label: "Topology" },
  { id: "graph", label: "Relationships" },
  { id: "rca", label: "Root Cause" },
  { id: "impact", label: "Impact" },
  { id: "itsm", label: "ITSM Records" },
  { id: "agents", label: "Agents" },
  { id: "proposals", label: "Proposals" },
  { id: "replay", label: "Replay" },
  { id: "remediation", label: "Remediation" },
  { id: "test", label: "Event test" },
] as const;

export default async function NocPage({
  searchParams,
}: {
  searchParams: Promise<{
    view?: string;
    group?: string;
    ci?: string;
    event?: string;
    class?: string;
    sort?: string;
    dir?: string;
  }>;
}) {
  const session = await readSession();
  if (!session) {
    return (
      <SignInWall
        title="Sign in to the NOC"
        description="Event stream, groups, maintenance, impact, and relationships use the existing API. This is not Grafana."
      />
    );
  }
  let me;
  try {
    me = await fetchMe(session.access_token);
  } catch {
    me = null;
  }
  if (!me) {
    return (
      <SignInWall title="Session unusable" description="GET /me returned 401. Sign in again." />
    );
  }

  const params = await searchParams;
  const view = VIEWS.some((item) => item.id === params.view) ? params.view : "stream";
  const sort = params.sort?.trim() ?? "";
  const direction = parseSortDirection(params.dir);
  const tenantName = tenantNameFromMe(me);

  if (!canSeeNoc(me.roles)) {
    return (
      <AppShell tenantName={tenantName} email={me.email} roles={me.roles}>
        <Card>
          <CardHeader>
            <CardTitle>NOC</CardTitle>
            <CardDescription>
              Presentation-only: noc, engineer, or tenant_admin. Tenant isolation still comes from
              RLS, not this message.
            </CardDescription>
          </CardHeader>
        </Card>
      </AppShell>
    );
  }

  return (
    <AppShell tenantName={tenantName} email={me.email} roles={me.roles}>
      <div className="space-y-6">
        <PageHeader
          title="NOC"
          description="Event stream, correlation, relationships, root cause, impact, agents, proposals, and mocked remediation. Tenant Alpha device signals cover Linux, Windows, AWS, and Azure. Root cause stays a hypothesis until Problem Management confirms it. Not Grafana."
          action={
            <Link
              href={`/noc?view=${view}`}
              className="text-sm text-muted-foreground underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
            >
              Refresh
            </Link>
          }
        />
      <Card>
        <CardHeader>
          <CardDescription>
            Polls GET /events, /events/groups, /events/windows, CMDB impact, and event graph on
            GET /events/{"{id}"}?include=graph. Root cause, impact, and ITSM records use
            include=rca,impact,itsm. Agents, proposals, replay, and remediations use lab
            collection paths that are not in the frozen OpenAPI file. Not a websocket.
            GET /metrics stays loopback Prometheus text.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <nav aria-label="NOC views" className="flex flex-wrap gap-2">
            {VIEWS.map((item) => (
              <Link
                key={item.id}
                href={`/noc?view=${item.id}`}
                className={cn(
                  "rounded-md border px-3 py-1 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                  view === item.id
                    ? "border-primary bg-primary text-primary-foreground"
                    : "border-border text-muted-foreground",
                )}
                aria-current={view === item.id ? "page" : undefined}
              >
                {item.label}
              </Link>
            ))}
          </nav>
          {view === "stream" ? (
            <StreamPanel
              token={session.access_token}
              eventId={params.event}
              sort={sort}
              direction={direction}
            />
          ) : null}
          {view === "groups" ? (
            <GroupsPanel token={session.access_token} groupId={params.group} />
          ) : null}
          {view === "windows" ? <WindowsPanel token={session.access_token} /> : null}
          {view === "topology" ? (
            <TopologyPanel token={session.access_token} ciId={params.ci} />
          ) : null}
          {view === "graph" ? (
            <GraphPanel token={session.access_token} eventId={params.event} />
          ) : null}
          {view === "rca" ? (
            <RcaPanel token={session.access_token} eventId={params.event} />
          ) : null}
          {view === "impact" ? (
            <ImpactPanel token={session.access_token} eventId={params.event} />
          ) : null}
          {view === "itsm" ? (
            <ItsmPanel token={session.access_token} eventId={params.event} />
          ) : null}
          {view === "agents" ? <AgentsPanel token={session.access_token} /> : null}
          {view === "proposals" ? <ProposalsPanel token={session.access_token} /> : null}
          {view === "replay" ? <ReplayPanel token={session.access_token} /> : null}
          {view === "remediation" ? <RemediationPanel token={session.access_token} /> : null}
          {view === "test" ? (
            <EventTestPanel
              token={session.access_token}
              eventId={params.event}
              ciClass={params.class}
            />
          ) : null}
        </CardContent>
      </Card>
      </div>
    </AppShell>
  );
}

const linkClass =
  "text-primary underline underline-offset-2 hover:text-primary-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";

async function EventTestPanel({
  token,
  eventId,
  ciClass,
}: {
  token: string;
  eventId?: string;
  ciClass?: string;
}) {
  const eventResult = eventId ? await getEvent(token, eventId) : null;
  const event = eventResult && eventResult.ok ? eventResult.data : null;
  return (
    <div className="space-y-4">
      <p className="text-sm text-muted-foreground">
        Choose a class and post one open lab alert with POST /api/v1/events. When Tenant Alpha
        has an in-service item of that class, the event uses that item. Tenant comes from the
        token. This posts an alert only. This UI does not call the executions API.
      </p>
      <EventTestForm
        defaultClass={ciClass && isEventTestClass(ciClass) ? ciClass : "linux_virtual_machine"}
      />
      {eventResult && !eventResult.ok ? <ProblemAlert problem={eventResult.problem} /> : null}
      {event ? (
        <div className="space-y-2 text-sm" data-testid="event-test-result">
          <p>
            Created <span className="font-mono">{event.display_id}</span>
          </p>
          <p>{event.summary || "—"}</p>
          <p className="text-muted-foreground">Technology {technologyLabel(event)}</p>
          <p>
            <Link className={linkClass} href={`/noc?view=stream&event=${event.id}`}>
              Event
            </Link>
            {" · "}
            <Link className={linkClass} href={`/noc?view=rca&event=${event.id}`}>
              Root Cause
            </Link>
            {" · "}
            <Link className={linkClass} href={`/noc?view=impact&event=${event.id}`}>
              Impact
            </Link>
          </p>
        </div>
      ) : null}
    </div>
  );
}

function technologyLabel(event: { labels?: Record<string, unknown> }): string {
  const value = event.labels?.technology_label;
  return typeof value === "string" && value.trim() ? value : "—";
}

function HostLink({
  event,
  items,
  edges,
}: {
  event: { resource?: Record<string, unknown> | null };
  items: EventHostItem[];
  edges: { fromId: string; toId: string; relType: string }[];
}) {
  const host = eventHost(event, items, edges);
  if (!host) {
    return "—";
  }
  return (
    <Link className={linkClass} href={`/cmdb/${host.cmdbId}`}>
      {host.name}
    </Link>
  );
}

const STREAM_COLUMNS = ["id", "status", "severity", "technology", "host", "summary", "group"] as const;

function cmdbHostItems(
  items: { id: string; name: string; display_id: string; ci_class: string; external_id?: string }[],
): EventHostItem[] {
  return items.map((item) => ({
    id: item.id,
    name: item.name,
    displayId: item.display_id,
    ciClass: item.ci_class,
    externalId: item.external_id,
  }));
}

function leavesOpenStream(status: string | undefined): boolean {
  const raw = (status ?? "").trim().toLowerCase();
  return raw === "cleared" || raw === "closed";
}

function streamSortHref(column: string, sort: string, direction: "asc" | "desc"): string {
  const params = new URLSearchParams({
    view: "stream",
    sort: column,
    dir: nextSortDirection(sort, direction, column),
  });
  return `/noc?${params.toString()}`;
}

async function StreamPanel({
  token,
  eventId,
  sort,
  direction,
}: {
  token: string;
  eventId?: string;
  sort: string;
  direction: "asc" | "desc";
}) {
  if (eventId) {
    return <EventReadPanel token={token} eventId={eventId} />;
  }
  const [result, groupsResult, itemsResult, relsResult] = await Promise.all([
    listEvents(token, undefined, 200),
    listEventGroups(token),
    listCmdbItems(token, { size: 200 }),
    listCmdbRelationships(token, { size: 200 }),
  ]);
  if (!result.ok) {
    return <ProblemAlert problem={result.problem} />;
  }
  const groupsById = new Map(
    groupsResult.ok ? groupsResult.data.data.map((group) => [group.id, group]) : [],
  );
  const hostItems = cmdbHostItems(itemsResult.ok ? itemsResult.data.data : []);
  const hostEdges = (relsResult.ok ? relsResult.data.data : []).map((edge) => ({
    fromId: edge.from_item_id,
    toId: edge.to_item_id,
    relType: edge.rel_type,
  }));
  const requested = STREAM_COLUMNS.includes(sort as (typeof STREAM_COLUMNS)[number]) ? sort : "";
  const column = requested || "severity";
  const activeDirection = requested ? direction : "asc";
  const openEvents = result.data.data.filter((event) => !leavesOpenStream(event.status));
  const events = sortRows(openEvents, (event) => {
    if (column === "id") return event.display_id;
    if (column === "status") return eventStatusLabel(event.status, event.suppressed);
    if (column === "severity") return (event.severity || "unknown").toLowerCase();
    if (column === "technology") return technologyLabel(event);
    if (column === "host") return eventHost(event, hostItems, hostEdges)?.name || "—";
    if (column === "summary") return event.summary || "—";
    const group = event.correlation_group_id
      ? groupsById.get(event.correlation_group_id)
      : undefined;
    return group?.display_id || "—";
  }, activeDirection);
  if (events.length === 0) {
    return <p className="text-sm text-muted-foreground">No open events for this tenant.</p>;
  }
  return (
    <div className="overflow-x-auto rounded-md border border-border">
      <table className="data-table w-full min-w-[40rem] text-left">
        <caption className="sr-only">Open event stream for the signed-in tenant</caption>
        <thead className="bg-muted">
          <tr>
            {(
              [
                ["id", "ID"],
                ["status", "Status"],
                ["severity", "Severity"],
                ["technology", "Technology"],
                ["host", "Host"],
                ["summary", "Summary"],
                ["group", "Group"],
              ] as const
            ).map(([key, label]) => (
              <SortHeader
                key={key}
                label={label}
                active={column === key}
                direction={activeDirection}
                href={streamSortHref(key, column, activeDirection)}
              />
            ))}
          </tr>
        </thead>
        <tbody>
          {events.map((event) => (
            <tr
              key={event.id}
              data-severity={event.severity || "unknown"}
              className={cn(
                "border-t border-border",
                eventSeverityRowClass(event.severity),
              )}
            >
              <td className="px-3 py-2 font-mono">
                <Link
                  className={linkClass}
                  href={eventIdHref(event)}
                >
                  {event.display_id}
                </Link>
              </td>
              <td className="px-3 py-2">
                <StatusBadge label={eventStatusLabel(event.status, event.suppressed)} />
              </td>
              <td className="px-3 py-2">
                <StatusBadge label={event.severity || "unknown"} />
              </td>
              <td className="px-3 py-2" data-testid="noc-technology">
                {technologyLabel(event)}
              </td>
              <td className="px-3 py-2" data-testid="noc-host">
                <HostLink event={event} items={hostItems} edges={hostEdges} />
              </td>
              <td className="px-3 py-2">{event.summary || "—"}</td>
              <td className="px-3 py-2">
                {event.correlation_group_id ? (
                  <Link
                    className={linkClass}
                    href={`/noc?view=groups&group=${event.correlation_group_id}`}
                  >
                    Group
                  </Link>
                ) : (
                  "—"
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

async function EventReadPanel({ token, eventId }: { token: string; eventId: string }) {
  const result = await getEvent(token, eventId);
  if (!result.ok) {
    return <ProblemAlert problem={result.problem} />;
  }
  const event = result.data;
  const summary = event.summary?.trim() ?? "";
  const [knowledgeResult, itemsResult, relsResult] = await Promise.all([
    summary ? searchKnowledge(token, summary) : Promise.resolve(null),
    listCmdbItems(token, { size: 200 }),
    listCmdbRelationships(token, { size: 200 }),
  ]);
  const knowledge = knowledgeResult?.ok ? knowledgeResult.data.data : [];
  const hostItems = cmdbHostItems(itemsResult.ok ? itemsResult.data.data : []);
  const hostEdges = (relsResult.ok ? relsResult.data.data : []).map((edge) => ({
    fromId: edge.from_item_id,
    toId: edge.to_item_id,
    relType: edge.rel_type,
  }));
  return (
    <div className="space-y-3 text-sm">
      <p className="font-mono">{event.display_id}</p>
      <p>
        Status <StatusBadge label={eventStatusLabel(event.status, event.suppressed)} /> · Severity{" "}
        <StatusBadge label={event.severity || "unknown"} />
      </p>
      <p>{event.summary || "—"}</p>
      <p>
        Host <HostLink event={event} items={hostItems} edges={hostEdges} />
      </p>
      <div className="space-y-2">
        <p className="font-medium">Knowledge</p>
        {knowledgeResult && !knowledgeResult.ok ? (
          <ProblemAlert problem={knowledgeResult.problem} />
        ) : (
          <KnowledgeConfidenceList hits={knowledge} />
        )}
      </div>
      <p className="text-muted-foreground">
        Source {event.source}
        {event.occurrence_count != null ? ` · occurrences ${event.occurrence_count}` : ""}
        {event.last_seen ? ` · last_seen ${event.last_seen}` : ""}
      </p>
      {event.correlation_group_id ? (
        <p>
          <Link className={linkClass} href={`/noc?view=groups&group=${event.correlation_group_id}`}>
            Group
          </Link>
        </p>
      ) : (
        <p className="text-muted-foreground">No correlation group.</p>
      )}
      <p>
        <Link className={linkClass} href={`/noc?view=graph&event=${event.id}`}>
          Relationships
        </Link>
        {" · "}
        <Link className={linkClass} href={`/noc?view=rca&event=${event.id}`}>
          Root Cause
        </Link>
        {" · "}
        <Link className={linkClass} href={`/noc?view=impact&event=${event.id}`}>
          Impact
        </Link>
        {" · "}
        <Link className={linkClass} href={`/noc?view=itsm&event=${event.id}`}>
          ITSM Records
        </Link>
        {" · "}
        <Link className={linkClass} href={`/noc?view=remediation`}>
          Remediation
        </Link>
      </p>
      <p className="text-muted-foreground">GET /events/{"{id}"}. Not an incident record.</p>
      <Link className={`${linkClass} text-muted-foreground`} href="/noc?view=stream">
        Event stream
      </Link>
    </div>
  );
}

async function GroupsPanel({ token, groupId }: { token: string; groupId?: string }) {
  if (groupId) {
    const result = await getEventGroup(token, groupId);
    if (!result.ok) {
      return <ProblemAlert problem={result.problem} />;
    }
    const group = result.data;
    return (
      <div className="space-y-3 text-sm">
        <p className="font-mono">{group.display_id}</p>
        <p>
          Status <StatusBadge label={eventStatusLabel(group.status)} />
          {group.flapping ? " · flapping" : ""} · flap_count {group.flap_count}
        </p>
        <p>Rule: {group.rule}</p>
        <p>Members: {group.member_ids?.length ?? 0}</p>
        {group.incident_id ? (
          <p>
            Incident:{" "}
            <Link
              className="underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              href={`/desk/${group.incident_id}`}
            >
              Open in desk
            </Link>
          </p>
        ) : (
          <p className="text-muted-foreground">No linked incident.</p>
        )}
        <Link
          href="/noc?view=groups"
          className="text-muted-foreground underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          All groups
        </Link>
      </div>
    );
  }

  const result = await listEventGroups(token);
  if (!result.ok) {
    return <ProblemAlert problem={result.problem} />;
  }
  if (result.data.data.length === 0) {
    return <p className="text-sm text-muted-foreground">No correlation groups.</p>;
  }
  return (
    <ul className="space-y-2 text-sm">
      {result.data.data.map((group) => (
        <li key={group.id} className="rounded-md border border-border p-3">
          <Link
            href={`/noc?view=groups&group=${group.id}`}
            className="font-mono underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            {group.display_id}
          </Link>{" "}
          <StatusBadge label={eventStatusLabel(group.status)} />
          {group.incident_id ? (
            <>
              {" "}
              <Link
                href={`/desk/${group.incident_id}`}
                className="underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                Desk
              </Link>
            </>
          ) : null}
        </li>
      ))}
    </ul>
  );
}

async function WindowsPanel({ token }: { token: string }) {
  const result = await listEventWindows(token);
  return (
    <div className="space-y-6">
      <WindowForm />
      {!result.ok ? (
        <ProblemAlert problem={result.problem} />
      ) : result.data.data.length === 0 ? (
        <p className="text-sm text-muted-foreground">No maintenance windows.</p>
      ) : (
        <ul className="space-y-2 text-sm">
          {result.data.data.map((window) => (
            <li key={window.id} className="rounded-md border border-border p-3">
              <p className="font-mono">{window.display_id}</p>
              <p>
                {window.scope_type}:{window.scope_id}
              </p>
              <p>
                {window.starts_at} → {window.ends_at}
              </p>
              <p className="text-muted-foreground">{window.reason || "No reason"}</p>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

async function TopologyPanel({ token, ciId }: { token: string; ciId?: string }) {
  const itemsResult = await listCmdbItems(token);
  if (!itemsResult.ok) {
    return <ProblemAlert problem={itemsResult.problem} />;
  }
  const items = itemsResult.data.data;
  const selected = ciId && items.some((item) => item.id === ciId) ? ciId : items[0]?.id;
  const impactResult = selected ? await getCmdbImpact(token, selected) : null;
  const healthResult = selected ? await getServiceHealth(token, selected) : null;
  const forest =
    impactResult && impactResult.ok
      ? impactForest(
          impactResult.data.root_id,
          impactResult.data.nodes,
          impactResult.data.edges,
        )
      : [];

  return (
    <div className="space-y-4">
      <form method="get" className="flex flex-wrap items-end gap-3">
        <input type="hidden" name="view" value="topology" />
        <div className="space-y-1">
          <label htmlFor="ci" className="text-sm font-medium">
            Configuration item
          </label>
          <Select id="ci" name="ci" defaultValue={selected ?? ""} className="w-72">
            {items.map((item) => (
              <option key={item.id} value={item.id}>
                {item.display_id} · {item.name}
              </option>
            ))}
          </Select>
        </div>
        <button
          type="submit"
          className="inline-flex h-9 items-center rounded-md border border-border px-3 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          Load impact
        </button>
      </form>
      {healthResult && healthResult.ok && healthResult.data ? (
        <p className="text-sm">
          Service health{" "}
          <StatusBadge label={eventStatusLabel(healthResult.data.status)} /> · basis{" "}
          {healthResult.data.basis}
          {typeof healthResult.data.open_event_count === "number"
            ? ` · open events ${healthResult.data.open_event_count}`
            : ""}
        </p>
      ) : null}
      {healthResult && !healthResult.ok ? (
        <p className="text-xs text-muted-foreground">
          Service health unavailable: {formatApiError(healthResult)}
        </p>
      ) : null}
      {!selected ? (
        <p className="text-sm text-muted-foreground">No configuration items for this tenant.</p>
      ) : !impactResult || !impactResult.ok ? (
        <ProblemAlert
          problem={impactResult && !impactResult.ok ? impactResult.problem : { title: "No impact" }}
        />
      ) : (
        <div className="space-y-3">
          {impactResult.data.truncated ? (
            <p className="text-sm text-muted-foreground">
              Traversal truncated at depth {impactResult.data.max_depth}.
            </p>
          ) : null}
          <ArchitectureMap nodes={forest} />
          <details>
            <summary className="cursor-pointer text-sm text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
              List view
            </summary>
            <div className="mt-2">
              <ImpactTree nodes={forest} />
            </div>
          </details>
        </div>
      )}
    </div>
  );
}

async function GraphPanel({ token, eventId }: { token: string; eventId?: string }) {
  const listResult = await listEvents(token, undefined, 200);
  if (!listResult.ok) {
    return <ProblemAlert problem={listResult.problem} />;
  }
  const events = listResult.data.data;
  const selected = eventId && events.some((item) => item.id === eventId) ? eventId : events[0]?.id;
  const graphResult = selected ? await getEvent(token, selected, { includeGraph: true }) : null;
  const graph = graphResult && graphResult.ok ? graphResult.data.graph : null;

  return (
    <div className="space-y-4">
      <form method="get" className="flex flex-wrap items-end gap-3">
        <input type="hidden" name="view" value="graph" />
        <div className="space-y-1">
          <label htmlFor="event" className="text-sm font-medium">
            Event
          </label>
          <Select id="event" name="event" defaultValue={selected ?? ""} className="w-72">
            {events.map((item) => (
              <option key={item.id} value={item.id}>
                {item.display_id} · {item.summary || "event"}
              </option>
            ))}
          </Select>
        </div>
        <button
          type="submit"
          className="inline-flex h-9 items-center rounded-md border border-border px-3 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          Load graph
        </button>
      </form>
      {!selected ? (
        <p className="text-sm text-muted-foreground">No events for this tenant.</p>
      ) : !graphResult || !graphResult.ok ? (
        <ProblemAlert
          problem={graphResult && !graphResult.ok ? graphResult.problem : { title: "No graph" }}
        />
      ) : !graph ? (
        <p className="text-sm text-muted-foreground">No graph payload on this event.</p>
      ) : (
        <div className="space-y-3">
          {graph.neighborhood.truncated ? (
            <p className="text-sm text-muted-foreground">
              Traversal truncated at depth {graph.neighborhood.max_depth}.
            </p>
          ) : null}
          {graph.correlation_groups.length > 0 ? (
            <ul className="flex flex-wrap gap-2 text-xs text-muted-foreground">
              {graph.correlation_groups.map((group) => (
                <li key={`${group.kind}-${group.id}`}>
                  {group.kind === "legacy" ? "Legacy group" : group.display_id || group.id}
                  {group.label ? ` · ${group.label}` : ""}
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-xs text-muted-foreground">
              No graph correlation groups. An event may belong to more than one.
            </p>
          )}
          <EventGraphMap neighborhood={graph.neighborhood} focusId={selected} />
          <details>
            <summary className="cursor-pointer text-sm text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
              List view
            </summary>
            <div className="mt-2">
              <EventGraphList neighborhood={graph.neighborhood} focusId={selected} />
            </div>
          </details>
        </div>
      )}
    </div>
  );
}

async function RcaPanel({ token, eventId }: { token: string; eventId?: string }) {
  const listResult = await listEvents(token, undefined, 200);
  if (!listResult.ok) {
    return <ProblemAlert problem={listResult.problem} />;
  }
  const events = listResult.data.data;
  const selected = eventId && events.some((item) => item.id === eventId) ? eventId : events[0]?.id;
  const result = selected ? await getEvent(token, selected, { include: "rca" }) : null;
  const assessment = result && result.ok ? result.data.root_cause?.latest ?? null : null;
  return (
    <div className="space-y-4">
      <form method="get" className="flex flex-wrap items-end gap-3">
        <input type="hidden" name="view" value="rca" />
        <div className="space-y-1">
          <label htmlFor="event" className="text-sm font-medium">
            Event
          </label>
          <Select id="event" name="event" defaultValue={selected ?? ""} className="w-72">
            {events.map((item) => (
              <option key={item.id} value={item.id}>
                {item.display_id} · {item.summary || "event"}
              </option>
            ))}
          </Select>
        </div>
        <button
          type="submit"
          className="inline-flex h-9 items-center rounded-md border border-border px-3 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          Load root cause
        </button>
      </form>
      {!selected ? (
        <p className="text-sm text-muted-foreground">No events for this tenant.</p>
      ) : !result || !result.ok ? (
        <ProblemAlert
          problem={result && !result.ok ? result.problem : { title: "No root cause" }}
        />
      ) : (
        <div className="space-y-3">
          <RcaList assessment={assessment} />
          <details>
            <summary className="cursor-pointer text-sm text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
              List view
            </summary>
            <div className="mt-2">
              <RcaList assessment={assessment} />
            </div>
          </details>
        </div>
      )}
    </div>
  );
}

async function ImpactPanel({ token, eventId }: { token: string; eventId?: string }) {
  const listResult = await listEvents(token, undefined, 200);
  if (!listResult.ok) {
    return <ProblemAlert problem={listResult.problem} />;
  }
  const events = listResult.data.data;
  const selected = eventId && events.some((item) => item.id === eventId) ? eventId : events[0]?.id;
  const result = selected ? await getEvent(token, selected, { include: "impact" }) : null;
  const assessment = result && result.ok ? result.data.impact?.latest ?? null : null;
  return (
    <div className="space-y-4">
      <form method="get" className="flex flex-wrap items-end gap-3">
        <input type="hidden" name="view" value="impact" />
        <div className="space-y-1">
          <label htmlFor="event" className="text-sm font-medium">
            Event
          </label>
          <Select id="event" name="event" defaultValue={selected ?? ""} className="w-72">
            {events.map((item) => (
              <option key={item.id} value={item.id}>
                {item.display_id} · {item.summary || "event"}
              </option>
            ))}
          </Select>
        </div>
        <button
          type="submit"
          className="inline-flex h-9 items-center rounded-md border border-border px-3 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          Load impact
        </button>
      </form>
      {!selected ? (
        <p className="text-sm text-muted-foreground">No events for this tenant.</p>
      ) : !result || !result.ok ? (
        <ProblemAlert
          problem={result && !result.ok ? result.problem : { title: "No impact" }}
        />
      ) : (
        <div className="space-y-3">
          <ImpactList assessment={assessment} />
          <details>
            <summary className="cursor-pointer text-sm text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
              List view
            </summary>
            <div className="mt-2">
              <ImpactList assessment={assessment} />
            </div>
          </details>
        </div>
      )}
    </div>
  );
}

async function ItsmPanel({ token, eventId }: { token: string; eventId?: string }) {
  const listResult = await listEvents(token, undefined, 200);
  if (!listResult.ok) {
    return <ProblemAlert problem={listResult.problem} />;
  }
  const events = listResult.data.data;
  const selected = eventId && events.some((item) => item.id === eventId) ? eventId : events[0]?.id;
  const result = selected ? await getEvent(token, selected, { include: "itsm" }) : null;
  const links = result && result.ok ? result.data.itsm_links?.links ?? [] : [];
  return (
    <div className="space-y-4">
      <form method="get" className="flex flex-wrap items-end gap-3">
        <input type="hidden" name="view" value="itsm" />
        <div className="space-y-1">
          <label htmlFor="event" className="text-sm font-medium">
            Event
          </label>
          <Select id="event" name="event" defaultValue={selected ?? ""} className="w-72">
            {events.map((item) => (
              <option key={item.id} value={item.id}>
                {item.display_id} · {item.summary || "event"}
              </option>
            ))}
          </Select>
        </div>
        <button
          type="submit"
          className="inline-flex h-9 items-center rounded-md border border-border px-3 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          Load ITSM records
        </button>
      </form>
      {!selected ? (
        <p className="text-sm text-muted-foreground">No events for this tenant.</p>
      ) : !result || !result.ok ? (
        <ProblemAlert
          problem={result && !result.ok ? result.problem : { title: "No ITSM records" }}
        />
      ) : (
        <div className="space-y-3">
          <ItsmLinksList links={links} />
          <details>
            <summary className="cursor-pointer text-sm text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
              List view
            </summary>
            <div className="mt-2">
              <ItsmLinksList links={links} />
            </div>
          </details>
        </div>
      )}
    </div>
  );
}

async function AgentsPanel({ token }: { token: string }) {
  const [schedulesResult, runsResult] = await Promise.all([
    listAgentSchedules(token),
    listAgentRuns(token),
  ]);
  if (!schedulesResult.ok) {
    return <ProblemAlert problem={schedulesResult.problem} />;
  }
  if (!runsResult.ok) {
    return <ProblemAlert problem={runsResult.problem} />;
  }
  const schedules = schedulesResult.data.data;
  const runs = runsResult.data.data;
  const active = runs.filter((run) =>
    ["PENDING", "LEASED", "RUNNING"].includes(run.status),
  );
  return (
    <div className="space-y-4">
      <AgentsList schedules={schedules} runs={runs} />
      {schedules[0] ? (
        <form action={runScheduleAction} className="flex flex-wrap gap-2">
          <input type="hidden" name="schedule_id" value={schedules[0].id} />
          <button
            type="submit"
            className="inline-flex h-9 items-center rounded-md border border-border px-3 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            Run {schedules[0].display_id}
          </button>
        </form>
      ) : null}
      {active[0] ? (
        <form action={cancelRunAction} className="flex flex-wrap gap-2">
          <input type="hidden" name="run_id" value={active[0].id} />
          <button
            type="submit"
            className="inline-flex h-9 items-center rounded-md border border-border px-3 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            Cancel {active[0].display_id}
          </button>
        </form>
      ) : null}
      <details>
        <summary className="cursor-pointer text-sm text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
          List view
        </summary>
        <div className="mt-2">
          <AgentsList schedules={schedules} runs={runs} />
        </div>
      </details>
    </div>
  );
}

async function ProposalsPanel({ token }: { token: string }) {
  const result = await listIntelligenceProposals(token);
  if (!result.ok) {
    return <ProblemAlert problem={result.problem} />;
  }
  const proposals = result.data.data;
  const reviewable = proposals.find((item) => item.status === "IN_REVIEW");
  const publishable = proposals.find((item) => item.status === "APPROVED");
  return (
    <div className="space-y-4">
      <ProposalsList proposals={proposals} />
      {reviewable ? (
        <div className="flex flex-wrap gap-2">
          <form action={reviewProposalAction}>
            <input type="hidden" name="proposal_id" value={reviewable.id} />
            <input type="hidden" name="action" value="approve" />
            <button
              type="submit"
              className="inline-flex h-9 items-center rounded-md border border-border px-3 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              Approve {reviewable.display_id}
            </button>
          </form>
          <form action={reviewProposalAction}>
            <input type="hidden" name="proposal_id" value={reviewable.id} />
            <input type="hidden" name="action" value="reject" />
            <button
              type="submit"
              className="inline-flex h-9 items-center rounded-md border border-border px-3 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              Reject
            </button>
          </form>
        </div>
      ) : null}
      {publishable ? (
        <form action={reviewProposalAction}>
          <input type="hidden" name="proposal_id" value={publishable.id} />
          <input type="hidden" name="action" value="publish" />
          <button
            type="submit"
            className="inline-flex h-9 items-center rounded-md border border-border px-3 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            Publish {publishable.display_id} (separate from approve)
          </button>
        </form>
      ) : null}
      <details>
        <summary className="cursor-pointer text-sm text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
          List view
        </summary>
        <div className="mt-2">
          <ProposalsList proposals={proposals} />
        </div>
      </details>
    </div>
  );
}

async function ReplayPanel({ token }: { token: string }) {
  const result = await listIntelligenceReplays(token);
  if (!result.ok) {
    return <ProblemAlert problem={result.problem} />;
  }
  return (
    <div className="space-y-4">
      <ReplayList replays={result.data.data} />
      <form action={startReplayAction}>
        <button
          type="submit"
          className="inline-flex h-9 items-center rounded-md border border-border px-3 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          Run shadow replay
        </button>
      </form>
      <details>
        <summary className="cursor-pointer text-sm text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
          List view
        </summary>
        <div className="mt-2">
          <ReplayList replays={result.data.data} />
        </div>
      </details>
    </div>
  );
}

async function RemediationPanel({ token }: { token: string }) {
  const result = await listIntelligenceRemediations(token);
  if (!result.ok) {
    return <ProblemAlert problem={result.problem} />;
  }
  const suggestions = result.data.data;
  return (
    <div className="space-y-4">
      <RemediationsList suggestions={suggestions} />
      <p className="text-sm text-muted-foreground">
        Lab mocked path only. This view does not send a live host and does not clear
        child events.
      </p>
      <details>
        <summary className="cursor-pointer text-sm text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
          List view
        </summary>
        <div className="mt-2">
          <RemediationsList suggestions={suggestions} />
        </div>
      </details>
    </div>
  );
}
