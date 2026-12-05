import { PageHeader } from "@/components/page-header";

export function DestinationStub({
  title,
  task,
  body,
}: {
  title: string;
  task: string;
  body: string;
}) {
  return (
    <div className="space-y-6">
      <PageHeader
        title={title}
        description={`Lands in ${task}. Honest stub, not a disabled control.`}
      />
      <div className="rounded-md border border-border bg-card px-5 py-4">
        <p className="text-sm font-medium">Fills in {task}</p>
        <p className="mt-2 text-sm text-muted-foreground">{body}</p>
      </div>
    </div>
  );
}
