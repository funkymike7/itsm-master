import Link from "next/link";

import { NewProblemForm } from "@/app/desk/problems/new-form";
import { AppShell } from "@/components/app-shell";
import { SignInWall } from "@/components/sign-in-wall";
import { fetchMe } from "@/lib/api";
import { readSession } from "@/lib/cookies";
import { tenantNameFromMe } from "@/lib/tenants";

export const dynamic = "force-dynamic";

export default async function CreateProblemPage() {
  const session = await readSession();
  if (!session) {
    return (
      <SignInWall
        title="Sign in to create a problem"
        description="Create uses POST /api/v1/problems. Tenant is not a form field."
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

  return (
    <AppShell tenantName={tenantNameFromMe(me)} email={me.email} roles={me.roles}>
      <article className="overflow-hidden rounded-lg border border-border bg-card">
        <header className="flex flex-wrap items-start justify-between gap-3 bg-primary px-4 py-3 text-primary-foreground">
          <div>
            <h1 className="text-base font-semibold">Create problem</h1>
            <p className="text-xs text-primary-foreground/80">
              POST /api/v1/problems with an Idempotency-Key. Tenant is not a form field. This UI
              does not call the executions API.
            </p>
          </div>
          <Link
            href="/desk/problems"
            className="text-sm text-primary-foreground underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-foreground"
          >
            Back to queue
          </Link>
        </header>
        <div className="p-5">
          <NewProblemForm />
        </div>
      </article>
    </AppShell>
  );
}
