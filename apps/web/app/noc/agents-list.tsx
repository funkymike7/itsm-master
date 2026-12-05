import type { AgentRun, AgentSchedule } from "@/lib/types";

export function AgentsList({
  schedules,
  runs,
}: {
  schedules: AgentSchedule[];
  runs: AgentRun[];
}) {
  return (
    <div className="space-y-4 text-sm" data-agents-list>
      <p className="text-muted-foreground">
        Scheduled agents propose updates. They cannot publish, approve their own work, or
        execute remediation. Not Grafana.
      </p>
      <section>
        <h3 className="font-medium">Schedules</h3>
        {schedules.length === 0 ? (
          <p className="text-muted-foreground">No schedules for this tenant.</p>
        ) : (
          <ul className="mt-1 space-y-2">
            {schedules.map((schedule) => (
              <li key={schedule.id} className="border-l border-primary pl-3">
                <p>
                  <span className="font-mono">{schedule.display_id}</span> · {schedule.job_type}
                  {schedule.enabled ? " · enabled" : " · disabled"}
                </p>
                <p className="text-muted-foreground">
                  UTC cron {schedule.cron_utc} · budget {schedule.budget_used}/
                  {schedule.budget_units} · lease {schedule.lease_seconds}s
                </p>
              </li>
            ))}
          </ul>
        )}
      </section>
      <section>
        <h3 className="font-medium">Runs</h3>
        {runs.length === 0 ? (
          <p className="text-muted-foreground">No runs for this tenant.</p>
        ) : (
          <ul className="mt-1 space-y-2">
            {runs.map((run) => (
              <li key={run.id} className="border-l border-primary pl-3">
                <p>
                  <span className="font-mono">{run.display_id}</span> · {run.status}
                  {run.attempt ? ` · attempt ${run.attempt}` : ""}
                </p>
                {run.error_code ? (
                  <p className="text-muted-foreground">
                    {run.error_code}
                    {run.error_detail ? ` · ${run.error_detail}` : ""}
                  </p>
                ) : null}
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
