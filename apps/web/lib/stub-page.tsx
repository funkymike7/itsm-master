import { AppShell } from "@/components/app-shell";
import { DestinationStub } from "@/components/destination-stub";
import { SignInWall } from "@/components/sign-in-wall";
import { fetchMe } from "@/lib/api";
import { readSession } from "@/lib/cookies";
import { tenantNameFromMe } from "@/lib/tenants";

export async function StubWorkspacePage({
  title,
  task,
  body,
  wallTitle,
}: {
  title: string;
  task: string;
  body: string;
  wallTitle: string;
}) {
  const session = await readSession();
  if (!session) {
    return <SignInWall title={wallTitle} />;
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
      <DestinationStub title={title} task={task} body={body} />
    </AppShell>
  );
}
