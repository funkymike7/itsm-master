import type { ImpactAssessment } from "@/lib/types";

export function ImpactList({ assessment }: { assessment: ImpactAssessment | null }) {
  if (!assessment) {
    return (
      <p className="text-sm text-muted-foreground">No stored impact assessment on this event.</p>
    );
  }
  const users =
    assessment.affected_user_count == null ? "unknown" : String(assessment.affected_user_count);
  return (
    <div className="space-y-3 text-sm" data-impact-list>
      <p>
        <span className="font-mono">{assessment.display_id}</span> · {assessment.health_status}
        {assessment.outage ? " · outage" : " · not an outage"}
      </p>
      <p className="text-muted-foreground">{assessment.business_impact_summary}</p>
      {assessment.redundancy_applied ? (
        <p>Redundant peer remains healthy, so a single failed member is not a service outage.</p>
      ) : null}
      <p>
        Users {users} · confidence {assessment.impact_confidence ?? "n/a"} (not magnitude) ·{" "}
        {assessment.observed_versus_inferred}
      </p>
      <section>
        <h3 className="font-medium">Affected services</h3>
        {assessment.affected_services.length === 0 ? (
          <p className="text-muted-foreground">No service CIs on the topology snapshot.</p>
        ) : (
          <ul className="mt-1 space-y-1">
            {assessment.affected_services.map((service) => (
              <li key={service.id} className="border-l border-primary pl-3">
                <span className="font-mono">{service.display_id}</span> {service.name} ·{" "}
                {service.ci_class}
              </li>
            ))}
          </ul>
        )}
      </section>
      <section>
        <h3 className="font-medium">Healthy redundant peers</h3>
        {assessment.healthy_redundant_peers.length === 0 ? (
          <p className="text-muted-foreground">No redundant peers on the snapshot.</p>
        ) : (
          <ul className="mt-1 space-y-1">
            {assessment.healthy_redundant_peers.map((peer) => (
              <li key={peer.id} className="border-l border-primary pl-3">
                <span className="font-mono">{peer.display_id}</span> {peer.name}
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
