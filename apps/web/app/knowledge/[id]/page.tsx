import Link from "next/link";

import { AppShell } from "@/components/app-shell";
import { ProblemAlert } from "@/components/problem-alert";
import { SignInWall } from "@/components/sign-in-wall";
import { StatusBadge } from "@/components/status-badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { fetchMe, getKnowledgeArticle } from "@/lib/api";
import { readSession } from "@/lib/cookies";
import { tenantNameFromMe } from "@/lib/tenants";

export const dynamic = "force-dynamic";

function Field({ label, value }: { label: string; value: string | null | undefined }) {
  const text = value?.trim() ? value : "—";
  return (
    <div>
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="whitespace-pre-wrap">{text}</dd>
    </div>
  );
}

export default async function KnowledgeArticlePage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const session = await readSession();
  if (!session) {
    return (
      <SignInWall
        title="Sign in to knowledge"
        description="Article detail uses GET /api/v1/knowledge/articles/{id}. Tenant comes from the verified token."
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

  const { id } = await params;
  const result = await getKnowledgeArticle(session.access_token, id);
  if (!result.ok) {
    return (
      <AppShell tenantName={tenantNameFromMe(me)} email={me.email} roles={me.roles}>
        <ProblemAlert
          problem={result.problem}
          fallback="Article not found for this tenant."
        />
      </AppShell>
    );
  }

  const article = result.data;
  const codes = article.error_codes?.length ? article.error_codes.join(", ") : "—";

  return (
    <AppShell tenantName={tenantNameFromMe(me)} email={me.email} roles={me.roles}>
      <div className="space-y-6">
        <header className="rounded-lg border border-border bg-card p-6">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <p className="font-mono text-sm text-muted-foreground">{article.display_id}</p>
              <h1 className="mt-1 text-2xl font-semibold">{article.title || "Untitled"}</h1>
            </div>
            <Link
              href="/knowledge"
              className="text-sm text-muted-foreground underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              Back to articles
            </Link>
          </div>
          <dl className="mt-4 grid gap-3 text-sm sm:grid-cols-3">
            <div>
              <dt className="text-muted-foreground">Lifecycle</dt>
              <dd>
                <StatusBadge label={article.lifecycle} />
              </dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Platform</dt>
              <dd>{article.platform || "—"}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Version</dt>
              <dd className="font-mono">{article.version || "—"}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Error codes</dt>
              <dd className="font-mono text-xs">{codes}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Visibility</dt>
              <dd>{article.visibility || "—"}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Expired</dt>
              <dd>{article.expired ? "yes" : "no"}</dd>
            </div>
          </dl>
        </header>
        <Card>
          <CardHeader>
            <CardTitle>Diagnostic record</CardTitle>
            <CardDescription>
              Synthetic lab knowledge. Not a certified Microsoft runbook. Publication is not
              execution authorization. This screen does not call the executions API.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <p className="mb-4 text-sm text-muted-foreground" data-testid="knowledge-uncertainty">
              {article.uncertainty || "Uncertainty not recorded."}
            </p>
            <dl className="grid gap-4 text-sm">
              <Field label="Symptoms" value={article.symptoms} />
              <Field label="Impact" value={article.impact} />
              <Field label="Keywords" value={article.keywords} />
              <Field label="Prerequisites" value={article.prerequisites} />
              <Field label="Diagnostic procedure" value={article.diagnostic_procedure} />
              <Field label="Proposed resolution" value={article.proposed_resolution} />
              <Field label="Confirmed cause" value={article.confirmed_cause} />
              <Field
                label="Hypotheses"
                value={article.hypotheses?.length ? article.hypotheses.join("\n") : null}
              />
              <Field label="Risks" value={article.risks} />
              <Field label="Rollback" value={article.rollback_applicability} />
              <Field label="Validation" value={article.validation_criteria} />
            </dl>
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
