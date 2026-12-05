import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

export function CatalogKnowledgeSearch({ query }: { query: string }) {
  return (
    <form method="get" className="flex flex-wrap items-end gap-3">
      <div className="min-w-56 flex-1 space-y-1">
        <label htmlFor="q" className="text-sm font-medium">
          Search published knowledge
        </label>
        <Input
          id="q"
          name="q"
          defaultValue={query}
          maxLength={200}
          autoComplete="off"
        />
      </div>
      <Button type="submit" variant="outline">
        Search
      </Button>
    </form>
  );
}
