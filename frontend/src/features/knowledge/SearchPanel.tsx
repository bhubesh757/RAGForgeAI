import { Search } from "lucide-react";
import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Input, Textarea } from "@/components/ui/input";
import { DEFAULT_SCORE_THRESHOLD, DEFAULT_TOP_K, MAX_TOP_K } from "@/config/constants";
import { parseMetadataFilter } from "@/features/knowledge/metadataFilter";
import { RetrievedChunkList } from "@/features/knowledge/RetrievedChunkList";
import { useSearchKnowledgeBase } from "@/hooks/useKnowledgeBases";
import { errorMessage } from "@/services/http";

/** Direct vector search against a knowledge base (top-k, threshold, metadata filter). */
export function SearchPanel({ projectId, kbId }: { projectId: string; kbId: string }) {
  const search = useSearchKnowledgeBase(projectId, kbId);
  const [query, setQuery] = useState("");
  const [topK, setTopK] = useState(DEFAULT_TOP_K);
  const [threshold, setThreshold] = useState(DEFAULT_SCORE_THRESHOLD);
  const [filterText, setFilterText] = useState("");
  const filter = parseMetadataFilter(filterText);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!filter.ok) return;
    search.mutate({
      query,
      top_k: topK,
      score_threshold: threshold,
      metadata_filter: filter.value,
    });
  };

  return (
    <div className="space-y-4">
      <form onSubmit={submit} className="space-y-3">
        <Field id="search-query" label="Query">
          <Input
            id="search-query"
            required
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="What does the document say about…"
          />
        </Field>
        <div className="grid gap-3 sm:grid-cols-3">
          <Field id="search-top-k" label="Top K">
            <Input
              id="search-top-k"
              type="number"
              min={1}
              max={MAX_TOP_K}
              value={topK}
              onChange={(e) => setTopK(Number(e.target.value))}
            />
          </Field>
          <Field id="search-threshold" label="Score threshold">
            <Input
              id="search-threshold"
              type="number"
              step="0.01"
              min={-1}
              max={1}
              value={threshold}
              onChange={(e) => setThreshold(Number(e.target.value))}
            />
          </Field>
          <Field
            id="search-filter"
            label="Metadata filter (JSON)"
            error={filter.ok ? null : filter.error}
          >
            <Textarea
              id="search-filter"
              rows={1}
              className="min-h-9 font-mono text-xs"
              aria-invalid={filter.ok ? undefined : true}
              aria-describedby="search-filter-desc"
              value={filterText}
              onChange={(e) => setFilterText(e.target.value)}
              placeholder='{"source": "handbook"}'
            />
          </Field>
        </div>
        <Button type="submit" disabled={search.isPending || !filter.ok}>
          <Search /> {search.isPending ? "Searching…" : "Search"}
        </Button>
      </form>
      {search.error ? (
        <p role="alert" className="text-sm text-danger">
          {errorMessage(search.error)}
        </p>
      ) : null}
      {search.data ? <RetrievedChunkList chunks={search.data.chunks} /> : null}
    </div>
  );
}
