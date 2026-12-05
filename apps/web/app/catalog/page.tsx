import { StubWorkspacePage } from "@/lib/stub-page";

export const dynamic = "force-dynamic";

export default function CatalogPage() {
  return (
    <StubWorkspacePage
      title="Offerings"
      task="ITSM-CAT-001"
      wallTitle="Sign in to the catalog"
      body="Published catalog offerings and request forms. Work orders stay linked from a request, not a separate console. This slice does not submit requests."
    />
  );
}
