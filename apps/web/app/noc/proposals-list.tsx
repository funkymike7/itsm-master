import type { KnowledgeProposal } from "@/lib/types";

export function ProposalsList({ proposals }: { proposals: KnowledgeProposal[] }) {
  return (
    <div className="space-y-3 text-sm" data-proposals-list>
      <p className="text-muted-foreground">
        Proposals stay unpublished until a human reviewer who is not the author approves,
        then a separate publish step. Agents cannot self-approve. Provenance is required.
      </p>
      {proposals.length === 0 ? (
        <p className="text-muted-foreground">No proposals for this tenant.</p>
      ) : (
        <ul className="space-y-2">
          {proposals.map((proposal) => {
            const provenance = proposal.provenance ?? {};
            const url = typeof provenance.url === "string" ? provenance.url : null;
            return (
              <li key={proposal.id} className="border-l border-primary pl-3">
                <p>
                  <span className="font-mono">{proposal.display_id}</span> · {proposal.status}
                  {proposal.unpublished === false ? "" : " · unpublished"}
                </p>
                <p className="text-muted-foreground">
                  {proposal.target_kind} · author {proposal.author_subject}
                  {proposal.reviewer_subject ? ` · reviewer ${proposal.reviewer_subject}` : ""}
                  {` · regression ${proposal.regression_status}`}
                </p>
                {url ? (
                  <p className="break-all text-muted-foreground">Source {url}</p>
                ) : (
                  <p className="text-muted-foreground">No source URL on this row.</p>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
