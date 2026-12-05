import { StubWorkspacePage } from "@/lib/stub-page";

export const dynamic = "force-dynamic";

export default function CatalogRequestsPage() {
  return (
    <StubWorkspacePage
      title="Requests"
      task="ITSM-CAT-001"
      wallTitle="Sign in to track requests"
      body="Submit and track requests with Idempotency-Key. Restricted knowledge search stays on the catalog page. This slice does not post requests."
    />
  );
}
