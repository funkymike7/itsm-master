import Link from "next/link";

import { CmdbItemForm } from "@/app/cmdb/item-form";
import { AppShell } from "@/components/app-shell";
import { ProblemAlert } from "@/components/problem-alert";
import { getCmdbItem } from "@/lib/api";
import { loadCmdbPage } from "@/lib/cmdb-session";

export const dynamic = "force-dynamic";

export default async function EditCmdbItemPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const ctx = await loadCmdbPage("Sign in to edit a configuration item");
  if (!ctx.ok) {
    return ctx.node;
  }

  const { id } = await params;
  const itemResult = await getCmdbItem(ctx.token, id);
  if (!itemResult.ok) {
    return (
      <AppShell tenantName={ctx.tenantName} email={ctx.me.email} roles={ctx.me.roles}>
        <ProblemAlert
          problem={itemResult.problem}
          fallback="Configuration item not found for this tenant."
        />
      </AppShell>
    );
  }

  const item = itemResult.data;

  return (
    <AppShell tenantName={ctx.tenantName} email={ctx.me.email} roles={ctx.me.roles}>
      <div className="space-y-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="space-y-1 border-l-[3px] border-l-primary pl-3">
            <h1 className="text-xl font-semibold tracking-tight">Edit {item.display_id}</h1>
            <p className="text-sm text-muted-foreground">
              PATCH /api/v1/cmdb/items/{"{id}"} with If-Match. Tenant is not a form field. This UI
              does not call the executions API.
            </p>
          </div>
          <Link
            href={`/cmdb/${item.id}`}
            className="text-sm text-muted-foreground underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            Back to item
          </Link>
        </div>
        <article className="overflow-hidden rounded-lg border border-border bg-card">
          <header className="bg-primary px-4 py-2 text-primary-foreground">
            <h2 className="text-sm font-semibold">{item.name}</h2>
          </header>
          <div className="px-4 py-4">
            <CmdbItemForm item={item} />
          </div>
        </article>
      </div>
    </AppShell>
  );
}
