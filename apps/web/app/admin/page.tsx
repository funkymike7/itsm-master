import { StubWorkspacePage } from "@/lib/stub-page";

export const dynamic = "force-dynamic";

export default function AdminPage() {
  return (
    <StubWorkspacePage
      title="Admin"
      task="ITSM-ADM-001"
      wallTitle="Sign in to admin"
      body="Tenants, connectors, policies, form revisions, and audit. Hidden from anyone without tenant_admin. This UI does not call the executions API."
    />
  );
}
