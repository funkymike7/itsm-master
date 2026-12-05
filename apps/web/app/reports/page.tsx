import { AppShell } from "@/components/app-shell";
import { PageHeader } from "@/components/page-header";
import { ProblemAlert } from "@/components/problem-alert";
import { SignInWall } from "@/components/sign-in-wall";
import { fetchLabReport, fetchMe, formatApiError } from "@/lib/api";
import { readSession } from "@/lib/cookies";
import { tenantNameFromMe } from "@/lib/tenants";
import type { LabReportCard, LabReportTrend } from "@/lib/types";

export const dynamic = "force-dynamic";

function MetricCard({ card }: { card: LabReportCard }) {
  return (
    <article
      className="overflow-hidden rounded-lg border border-border bg-card"
      data-testid={`report-card-${card.key}`}
    >
      <header className="bg-primary px-4 py-2 text-primary-foreground">
        <p className="text-xs font-semibold uppercase tracking-wide">{card.label}</p>
      </header>
      <div className="space-y-1 px-4 py-4">
        <p className="font-mono text-3xl font-semibold text-primary">{card.value}</p>
        <p className="text-xs text-muted-foreground">{card.denominator}</p>
      </div>
    </article>
  );
}

function TrendPanel({ trend }: { trend: LabReportTrend }) {
  const max = Math.max(1, ...trend.points.map((point) => point.value));
  const plotPx = 128;
  return (
    <section
      className="overflow-hidden rounded-lg border border-border bg-card"
      data-testid="report-trend"
    >
      <header className="bg-primary px-4 py-2 text-primary-foreground">
        <h2 className="text-sm font-semibold">{trend.label}</h2>
      </header>
      <div className="space-y-4 px-4 py-4">
        <p className="text-xs text-muted-foreground">{trend.denominator}</p>
        <div className="space-y-1">
          <div className="flex gap-2">
            {trend.points.map((point) => (
              <span
                key={point.date}
                className="min-w-0 flex-1 text-center font-mono text-[11px] text-primary"
              >
                {point.value}
              </span>
            ))}
          </div>
          <div
            className="flex items-end gap-2"
            style={{ height: plotPx }}
            role="img"
            aria-label={`${trend.label}. Values: ${trend.points
              .map((point) => `${point.date} ${point.value}`)
              .join(", ")}`}
          >
            {trend.points.map((point) => {
              const heightPx = Math.max(8, Math.round((point.value / max) * plotPx));
              return (
                <div
                  key={point.date}
                  data-testid={`report-trend-bar-${point.date}`}
                  className="min-w-0 flex-1 rounded-sm bg-primary"
                  style={{ height: `${heightPx}px` }}
                  title={`${point.date}: ${point.value}`}
                />
              );
            })}
          </div>
          <div className="flex gap-2">
            {trend.points.map((point) => (
              <span
                key={point.date}
                className="min-w-0 flex-1 text-center font-mono text-[10px] text-muted-foreground"
              >
                {point.date.slice(5)}
              </span>
            ))}
          </div>
        </div>
        <div className="overflow-x-auto rounded-md border border-border">
          <table className="data-table w-full min-w-[20rem] text-left">
            <caption className="sr-only">{trend.label}</caption>
            <thead>
              <tr>
                <th scope="col" className="px-3 py-2 font-medium">
                  UTC day
                </th>
                <th scope="col" className="px-3 py-2 font-medium">
                  Open events
                </th>
              </tr>
            </thead>
            <tbody>
              {trend.points.map((point) => (
                <tr key={point.date} className="border-t border-border">
                  <td className="px-3 py-2 font-mono text-xs">{point.date}</td>
                  <td className="px-3 py-2 font-mono">{point.value}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}

export default async function ReportsPage() {
  const session = await readSession();
  if (!session) {
    return (
      <SignInWall
        title="Sign in to reports"
        description="Read-only tenant metric cards and one trend from stored incidents, SLA timers, events, and Operational Intelligence. Tenant comes from the verified token. This workspace is not Grafana. This UI does not call the executions API."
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

  const result = await fetchLabReport(session.access_token);

  return (
    <AppShell tenantName={tenantNameFromMe(me)} email={me.email} roles={me.roles}>
      <div className="space-y-6">
        <PageHeader
          title="Tenant metrics"
          description="Read-only lab reports from incidents, SLA timers, events, and Operational Intelligence already stored for this tenant. Seeded from Tenant Alpha. Distinctive ITSM Master ink-navy chrome. Not Grafana. No graph vendor. Compose profile obs stays off. Scores are not authorization. This UI does not call the executions API."
        />
        {!result.ok ? (
          <>
            <ProblemAlert problem={result.problem} />
            <p className="text-xs text-muted-foreground">{formatApiError(result)}</p>
          </>
        ) : (
          <>
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-5" data-testid="report-cards">
              {result.data.cards.map((card) => (
                <MetricCard key={card.key} card={card} />
              ))}
            </div>
            <TrendPanel trend={result.data.trend} />
          </>
        )}
      </div>
    </AppShell>
  );
}
