import { StubWorkspacePage } from "@/lib/stub-page";

export const dynamic = "force-dynamic";

export default function KnowledgePage() {
  return (
    <StubWorkspacePage
      title="Articles"
      task="a later knowledge UI"
      wallTitle="Sign in to knowledge"
      body="Read-only published article search. Desk incident suggestions stay. No authoring in this slice."
    />
  );
}
