import { StubWorkspacePage } from "@/lib/stub-page";

export const dynamic = "force-dynamic";

export default function ReportingPage() {
  return (
    <StubWorkspacePage
      title="Tenant metrics"
      task="a later reporting UI"
      wallTitle="Sign in to reporting"
      body="GET /dashboards/executive as tables and text. This workspace is not Grafana. No chart library. Compose profile obs stays off. The later reporting slice replaces this body."
    />
  );
}
