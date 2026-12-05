import { StubWorkspacePage } from "@/lib/stub-page";

export const dynamic = "force-dynamic";

export default function ChangesStubPage() {
  return (
    <StubWorkspacePage
      title="Changes"
      task="a later desk slice"
      wallTitle="Sign in to changes"
      body="Change records already exist on the API. UI-001 adds this sidebar slot only. The queue is not implemented here."
    />
  );
}