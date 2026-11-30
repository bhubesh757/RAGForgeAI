import { Pencil, Plus, Trash2 } from "lucide-react";
import { useState, type FormEvent } from "react";

import { ConfirmDialog } from "@/components/ConfirmDialog";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field } from "@/components/ui/field";
import { Input, Textarea } from "@/components/ui/input";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import { MAX_QUESTION_CHARS, parseSourcesField } from "@/features/evaluation/importParse";
import {
  useCreateEvalCase,
  useDeleteEvalCase,
  useEvalCases,
  useUpdateEvalCase,
} from "@/hooks/useEvaluations";
import { truncate } from "@/lib/format";
import { errorMessage } from "@/services/http";
import type { EvalCase, EvalCaseInput } from "@/types/evaluation";

const QUESTION_PREVIEW_CHARS = 160;

/** Cases table with add / edit / delete. */
export function CasesPanel({
  projectId,
  datasetId,
  onImport,
}: {
  projectId: string;
  datasetId: string;
  onImport: () => void;
}) {
  const cases = useEvalCases(projectId, datasetId);
  const deleteCase = useDeleteEvalCase(projectId, datasetId);
  const [editing, setEditing] = useState<EvalCase | "new" | null>(null);
  const [deleting, setDeleting] = useState<EvalCase | null>(null);

  if (cases.isLoading) return <LoadingState label="Loading cases" />;
  if (cases.error) return <ErrorState error={cases.error} onRetry={() => void cases.refetch()} />;
  const items = cases.data ?? [];

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm text-muted-foreground">
          Each case is a question, optionally with the expected answer and the documents that should
          be retrieved for it.
        </p>
        <Button size="sm" onClick={() => setEditing("new")}>
          <Plus aria-hidden /> Add case
        </Button>
      </div>

      {items.length === 0 ? (
        <EmptyState
          title="No cases yet"
          description="Add questions one by one, or import a JSON, JSONL or CSV file."
          action={
            <Button variant="secondary" size="sm" onClick={onImport}>
              Import file
            </Button>
          }
        />
      ) : (
        <div className="overflow-x-auto rounded-lg border border-border bg-surface">
          <table className="w-full text-sm" aria-label="Cases">
            <thead className="border-b border-border text-left text-xs text-muted-foreground">
              <tr>
                <th scope="col" className="w-10 px-3 py-2 font-medium">
                  #
                </th>
                <th scope="col" className="px-3 py-2 font-medium">
                  Question
                </th>
                <th scope="col" className="px-3 py-2 font-medium">
                  Expected answer
                </th>
                <th scope="col" className="px-3 py-2 font-medium">
                  Expected sources
                </th>
                <th scope="col" className="px-3 py-2 text-right font-medium">
                  <span className="sr-only">Actions</span>
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {items.map((item, index) => (
                <tr key={item.id} className="align-top hover:bg-muted/50">
                  <td className="px-3 py-2 text-muted-foreground tabular-nums">{index + 1}</td>
                  <td className="min-w-48 px-3 py-2">
                    {truncate(item.question, QUESTION_PREVIEW_CHARS)}
                  </td>
                  <td className="min-w-32 px-3 py-2 text-muted-foreground">
                    {item.expected_answer ? truncate(item.expected_answer, 120) : "—"}
                  </td>
                  <td className="px-3 py-2">
                    {item.expected_sources.length > 0 ? (
                      <span className="font-mono text-xs break-all">
                        {item.expected_sources.join(", ")}
                      </span>
                    ) : (
                      <span className="text-muted-foreground">—</span>
                    )}
                  </td>
                  <td className="px-3 py-2">
                    <div className="flex justify-end gap-1">
                      <Button
                        variant="ghost"
                        size="icon"
                        aria-label={`Edit case ${index + 1}`}
                        onClick={() => setEditing(item)}
                      >
                        <Pencil aria-hidden />
                      </Button>
                      <Button
                        variant="ghost"
                        size="icon"
                        aria-label={`Delete case ${index + 1}`}
                        onClick={() => setDeleting(item)}
                      >
                        <Trash2 aria-hidden />
                      </Button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <CaseDialog
        projectId={projectId}
        datasetId={datasetId}
        editing={editing}
        onClose={() => setEditing(null)}
      />
      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(open) => {
          if (!open) {
            setDeleting(null);
            deleteCase.reset();
          }
        }}
        title="Delete case"
        description={deleting ? `Delete “${truncate(deleting.question, 80)}”?` : ""}
        confirmLabel="Delete"
        pending={deleteCase.isPending}
        error={deleteCase.error}
        onConfirm={() =>
          deleting && deleteCase.mutate(deleting.id, { onSuccess: () => setDeleting(null) })
        }
      />
    </div>
  );
}

function CaseDialog({
  projectId,
  datasetId,
  editing,
  onClose,
}: {
  projectId: string;
  datasetId: string;
  editing: EvalCase | "new" | null;
  onClose: () => void;
}) {
  return (
    <Dialog
      open={editing !== null}
      onOpenChange={(open) => !open && onClose()}
      title={editing === "new" ? "Add case" : "Edit case"}
      className="max-w-xl"
    >
      {editing !== null ? (
        <CaseForm
          key={editing === "new" ? "new" : editing.id}
          projectId={projectId}
          datasetId={datasetId}
          initial={editing === "new" ? null : editing}
          onDone={onClose}
        />
      ) : null}
    </Dialog>
  );
}

function CaseForm({
  projectId,
  datasetId,
  initial,
  onDone,
}: {
  projectId: string;
  datasetId: string;
  initial: EvalCase | null;
  onDone: () => void;
}) {
  const createCase = useCreateEvalCase(projectId, datasetId);
  const updateCase = useUpdateEvalCase(projectId, datasetId);
  const [question, setQuestion] = useState(initial?.question ?? "");
  const [answer, setAnswer] = useState(initial?.expected_answer ?? "");
  const [sources, setSources] = useState((initial?.expected_sources ?? []).join(", "));
  const [metadata, setMetadata] = useState(
    initial && Object.keys(initial.metadata).length > 0
      ? JSON.stringify(initial.metadata, null, 2)
      : "",
  );
  const [metadataError, setMetadataError] = useState<string | null>(null);
  const mutation = initial ? updateCase : createCase;

  const submit = (event: FormEvent) => {
    event.preventDefault();
    let parsedMetadata: Record<string, unknown> = {};
    if (metadata.trim() !== "") {
      try {
        const value: unknown = JSON.parse(metadata);
        if (typeof value !== "object" || value === null || Array.isArray(value)) throw new Error();
        parsedMetadata = value as Record<string, unknown>;
      } catch {
        setMetadataError('Metadata must be a JSON object, e.g. {"topic": "leave"}.');
        return;
      }
    }
    const input: EvalCaseInput = {
      question: question.trim(),
      expected_answer: answer.trim() === "" ? null : answer.trim(),
      expected_sources: parseSourcesField(sources),
      metadata: parsedMetadata,
    };
    if (initial) updateCase.mutate({ caseId: initial.id, input }, { onSuccess: onDone });
    else createCase.mutate(input, { onSuccess: onDone });
  };

  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      <Field id="eval-case-question" label="Question">
        <Textarea
          id="eval-case-question"
          required
          maxLength={MAX_QUESTION_CHARS}
          rows={3}
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          autoFocus
        />
      </Field>
      <Field
        id="eval-case-answer"
        label="Expected answer"
        hint="Optional. Enables exact match, contains answer and token F1."
      >
        <Textarea
          id="eval-case-answer"
          rows={3}
          aria-describedby="eval-case-answer-desc"
          value={answer}
          onChange={(e) => setAnswer(e.target.value)}
        />
      </Field>
      <Field
        id="eval-case-sources"
        label="Expected sources"
        hint="Optional. Document filenames separated by commas (case-insensitive). Enables hit rate, precision, recall and MRR."
      >
        <Input
          id="eval-case-sources"
          aria-describedby="eval-case-sources-desc"
          placeholder="handbook.pdf, leave-policy.md"
          value={sources}
          onChange={(e) => setSources(e.target.value)}
        />
      </Field>
      <Field
        id="eval-case-metadata"
        label="Metadata (JSON)"
        hint="Optional tags for your own reference."
        error={metadataError}
      >
        <Textarea
          id="eval-case-metadata"
          rows={2}
          className="font-mono text-xs"
          aria-describedby="eval-case-metadata-desc"
          aria-invalid={metadataError !== null}
          value={metadata}
          onChange={(e) => {
            setMetadata(e.target.value);
            setMetadataError(null);
          }}
        />
      </Field>
      {mutation.error ? (
        <p role="alert" className="text-sm text-danger">
          {errorMessage(mutation.error)}
        </p>
      ) : null}
      <div className="flex justify-end gap-2">
        <Button variant="secondary" onClick={onDone}>
          Cancel
        </Button>
        <Button type="submit" disabled={mutation.isPending || question.trim() === ""}>
          {mutation.isPending ? "Saving…" : initial ? "Save case" : "Add case"}
        </Button>
      </div>
    </form>
  );
}
