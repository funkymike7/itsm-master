import { Button } from "@/components/ui/button";
import { Input, Select } from "@/components/ui/input";

export function KnowledgeSearchForm({
  query,
  platform,
}: {
  query: string;
  platform: string;
}) {
  return (
    <form method="get" className="flex flex-wrap items-end gap-3">
      <div className="min-w-56 flex-1 space-y-1">
        <label htmlFor="q" className="text-sm font-medium">
          Search published articles
        </label>
        <Input
          id="q"
          name="q"
          defaultValue={query}
          maxLength={200}
          autoComplete="off"
        />
      </div>
      <div className="space-y-1">
        <label htmlFor="platform" className="text-sm font-medium">
          Platform
        </label>
        <Select id="platform" name="platform" defaultValue={platform} className="w-56">
          <option value="">All platforms</option>
          <option value="windows">Windows (lab)</option>
          <option value="linux">Linux (lab)</option>
          <option value="kubernetes">Kubernetes (lab)</option>
          <option value="network">Network (lab)</option>
          <option value="database">Database (lab)</option>
          <option value="iseries">iSeries (lab)</option>
          <option value="middleware">Middleware (lab)</option>
          <option value="application">Application (lab)</option>
          <option value="azure">Azure (lab)</option>
          <option value="aws">AWS (lab)</option>
        </Select>
      </div>
      <Button type="submit" variant="outline">
        Search
      </Button>
    </form>
  );
}
