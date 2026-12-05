import type { RootCauseAssessment } from "@/lib/types";

export function RcaList({ assessment }: { assessment: RootCauseAssessment | null }) {
  if (!assessment) {
    return (
      <p className="text-sm text-muted-foreground">
        No stored root-cause assessment on this event.
      </p>
    );
  }
  return (
    <div className="space-y-3 text-sm" data-rca-list>
      <p>
        <span className="font-mono">{assessment.display_id}</span> · {assessment.status}
        {assessment.confirmed ? " · confirmed" : " · not confirmed"}
      </p>
      <p className="text-muted-foreground">
        Problem Management owns confirmed root cause. Identification scorecards are not
        authority.
      </p>
      {assessment.score != null ? (
        <p>
          Score {assessment.score}
          {assessment.coverage != null ? ` · coverage ${assessment.coverage}` : ""}
        </p>
      ) : null}
      {assessment.explanation ? <p>{assessment.explanation}</p> : null}
      <section>
        <h3 className="font-medium">Candidates</h3>
        {assessment.candidates.length === 0 ? (
          <p className="text-muted-foreground">No candidates ranked.</p>
        ) : (
          <ul className="mt-1 space-y-2">
            {assessment.candidates.map((candidate) => (
              <li key={candidate.event_id} className="border-l border-primary pl-3">
                <p>
                  <span className="font-mono">{candidate.display_id}</span>{" "}
                  {candidate.summary || "candidate"} · {candidate.role}
                  {candidate.is_alternative ? " · alternative root" : ""}
                </p>
                <p className="text-muted-foreground">Score {candidate.score}</p>
                {candidate.evidence_for.length > 0 ? (
                  <ul className="mt-1 list-disc pl-4 text-muted-foreground">
                    {candidate.evidence_for.map((item) => (
                      <li key={`for-${item}`}>{item}</li>
                    ))}
                  </ul>
                ) : null}
                {candidate.evidence_against.length > 0 ? (
                  <ul className="mt-1 list-disc pl-4 text-muted-foreground">
                    {candidate.evidence_against.map((item) => (
                      <li key={`against-${item}`}>Against: {item}</li>
                    ))}
                  </ul>
                ) : null}
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
