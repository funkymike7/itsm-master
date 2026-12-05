import type { RemediationSuggestion } from "@/lib/types";

export function RemediationsList({
  suggestions,
}: {
  suggestions: RemediationSuggestion[];
}) {
  return (
    <div className="space-y-3 text-sm" data-remediations-list>
      <p className="text-muted-foreground">
        AUTO_REMEDIATION is triage metadata. High confidence still needs a bound lab
        approval, a lab target, and independent verification. Mocked path only. Child
        events stay open. Not Grafana.
      </p>
      {suggestions.length === 0 ? (
        <p className="text-muted-foreground">No remediation suggestions for this tenant.</p>
      ) : (
        <ul className="space-y-2">
          {suggestions.map((item) => (
            <li key={item.id} className="border-l border-primary pl-3">
              <p>
                <span className="font-mono">{item.display_id}</span> · {item.status}
                {item.high_confidence ? " · high confidence" : " · not high confidence"}
              </p>
              <p className="text-muted-foreground">
                AUTO_REMEDIATION {item.auto_remediation || "none"}
                {item.identification_score != null
                  ? ` · score ${item.identification_score}`
                  : ""}
                {` · attempts ${item.attempt_count}/${item.max_attempts}`}
                {item.approval_id ? " · approval bound" : " · approval absent"}
              </p>
              {item.last_error_code ? (
                <p className="text-muted-foreground">{item.last_error_code}</p>
              ) : null}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
