import { ChevronLeft } from "lucide-react";
import { Link, useParams } from "react-router-dom";

import { PageHeader } from "@/components/PageHeader";
import { Badge } from "@/components/ui/badge";
import { ErrorState, LoadingState } from "@/components/ui/states";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { DocumentsPanel } from "@/features/knowledge/DocumentsPanel";
import { SearchPanel } from "@/features/knowledge/SearchPanel";
import { SourcesPanel } from "@/features/sources/SourcesPanel";
import { useKnowledgeBase } from "@/hooks/useKnowledgeBases";

/** Knowledge base detail: documents (upload/status/chunks), website sources and search. */
export function KnowledgeBaseDetailPage() {
  const { projectId = "", kbId = "" } = useParams();
  const kb = useKnowledgeBase(projectId, kbId);

  if (kb.isLoading) return <LoadingState label="Loading knowledge base" />;
  if (kb.error)
    return (
      <div className="p-6">
        <ErrorState error={kb.error} onRetry={() => void kb.refetch()} />
      </div>
    );
  const data = kb.data;
  if (!data) return null;

  return (
    <div className="mx-auto max-w-6xl p-4 sm:p-6">
      <Link
        to=".."
        relative="path"
        className="mb-3 inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
      >
        <ChevronLeft className="size-4" aria-hidden /> Knowledge bases
      </Link>
      <PageHeader title={data.name} description={data.description || undefined} />
      <div className="mb-4 flex flex-wrap gap-2">
        <Badge tone="info">
          {data.embedding_provider} · {data.embedding_model} · {data.embedding_dimension}d
        </Badge>
        <Badge>
          chunk {data.chunk_size} / overlap {data.chunk_overlap}
        </Badge>
        <Badge>{data.document_count} documents</Badge>
        <Badge>{data.chunk_count} chunks</Badge>
      </div>
      <Tabs defaultValue="documents" className="flex flex-col">
        <TabsList>
          <TabsTrigger value="documents">Documents</TabsTrigger>
          <TabsTrigger value="sources">Website sources</TabsTrigger>
          <TabsTrigger value="search">Search</TabsTrigger>
        </TabsList>
        <TabsContent value="documents" className="pt-4">
          <DocumentsPanel projectId={projectId} kbId={kbId} />
        </TabsContent>
        <TabsContent value="sources" className="pt-4">
          <SourcesPanel projectId={projectId} kbId={kbId} />
        </TabsContent>
        <TabsContent value="search" className="pt-4">
          <SearchPanel projectId={projectId} kbId={kbId} />
        </TabsContent>
      </Tabs>
    </div>
  );
}
