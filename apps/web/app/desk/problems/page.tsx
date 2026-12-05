import { StubWorkspacePage } from "@/lib/stub-page";

export const dynamic = "force-dynamic";

export default function ProblemsStubPage() {
  return (
    <StubWorkspacePage
      title="Problems"
      task="a later desk slice"
      wallTitle="Sign in to problems"
      body="Problem records already exist on the API. UI-001 adds this sidebar slot only. The queue is not implemented here."
    />
  );
}
