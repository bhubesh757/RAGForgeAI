import { useState, type ChangeEvent } from "react";

import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import {
  canImport,
  MAX_IMPORT_CASES,
  parseImportFile,
  type ImportParseResult,
} from "@/features/evaluation/importParse";
import { useImportEvalCases } from "@/hooks/useEvaluations";
import { errorMessage } from "@/services/http";

const MAX_SHOWN_PROBLEMS = 20;

interface ImportDialogProps {
  projectId: string;
  datasetId: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

/** Import cases from a JSON / JSONL / CSV file, parsed and validated in the browser. */
export function ImportDialog({ projectId, datasetId, open, onOpenChange }: ImportDialogProps) {
  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title="Import cases"
      description="Upload a .json, .jsonl or .csv file. Each case needs a question; expected_answer, expected_sources (filenames) and metadata are optional."
      className="max-w-xl"
    >
      {open ? (
        <ImportForm
          projectId={projectId}
          datasetId={datasetId}
          onDone={() => onOpenChange(false)}
        />
      ) : null}
    </Dialog>
  );
}

function ImportForm({
  projectId,
  datasetId,
  onDone,
}: {
  projectId: string;
  datasetId: string;
  onDone: () => void;
}) {
  const importCases = useImportEvalCases(projectId, datasetId);
  const [parsed, setParsed] = useState<(ImportParseResult & { filename: string }) | null>(null);
  const [replace, setReplace] = useState(false);
  const [readError, setReadError] = useState<string | null>(null);

  const onFile = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    setParsed(null);
    setReadError(null);
    importCases.reset();
    if (!file) return;
    try {
      const text = await file.text();
      setParsed({ ...parseImportFile(file.name, text), filename: file.name });
    } catch {
      setReadError("Could not read the file.");
    }
  };

  const submit = () => {
    if (!parsed || !canImport(parsed)) return;
    importCases.mutate({ cases: parsed.cases, replace }, { onSuccess: onDone });
  };

  return (
    <div className="flex flex-col gap-4">
      <details className="rounded-md border border-border p-3 text-xs">
        <summary className="cursor-pointer text-sm font-medium">File format examples</summary>
        <div className="mt-2 flex flex-col gap-2 text-muted-foreground">
          <p>JSON — an array, or the exported {"{ name, cases: [...] }"} file:</p>
          <pre className="overflow-x-auto rounded bg-muted p-2 font-mono">
            {`[{"question": "How many vacation days?", "expected_answer": "25 days",
  "expected_sources": ["handbook.pdf"]}]`}
          </pre>
          <p>JSONL — one case object per line.</p>
          <p>
            CSV — a header row with <code>question</code> and optional <code>expected_answer</code>,{" "}
            <code>expected_sources</code> (separate several files with <code>;</code>) and{" "}
            <code>metadata</code> (JSON). Other columns become metadata.
          </p>
        </div>
      </details>

      <Field id="eval-import-file" label="Import file">
        <Input
          id="eval-import-file"
          type="file"
          accept=".json,.jsonl,.ndjson,.csv,application/json,text/csv"
          onChange={(e) => void onFile(e)}
          className="h-auto py-1.5"
        />
      </Field>

      {readError ? (
        <p role="alert" className="text-sm text-danger">
          {readError}
        </p>
      ) : null}

      {parsed ? (
        <div role="status" className="flex flex-col gap-2 text-sm">
          <p>
            <span className="font-medium">{parsed.filename}</span> ({parsed.format.toUpperCase()}
            ): {parsed.cases.length} valid case{parsed.cases.length === 1 ? "" : "s"}
            {parsed.errors.length > 0
              ? `, ${parsed.errors.length} problem${parsed.errors.length === 1 ? "" : "s"}`
              : ""}
            .
          </p>
          {parsed.errors.length > 0 ? (
            <div className="rounded-md border border-warning/40 bg-warning/5 p-3">
              <p className="mb-1 text-xs font-medium text-warning">
                Rows with problems are skipped:
              </p>
              <ul aria-label="Import problems" className="list-disc pl-5 text-xs">
                {parsed.errors.slice(0, MAX_SHOWN_PROBLEMS).map((error, index) => (
                  <li key={index}>{error}</li>
                ))}
              </ul>
              {parsed.errors.length > MAX_SHOWN_PROBLEMS ? (
                <p className="mt-1 text-xs text-muted-foreground">
                  …and {parsed.errors.length - MAX_SHOWN_PROBLEMS} more.
                </p>
              ) : null}
            </div>
          ) : null}
        </div>
      ) : null}

      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" checked={replace} onChange={(e) => setReplace(e.target.checked)} />
        Replace existing cases
      </label>

      {importCases.error ? (
        <p role="alert" className="text-sm text-danger">
          {errorMessage(importCases.error)}
        </p>
      ) : null}
      <div className="flex justify-end gap-2">
        <Button variant="secondary" onClick={onDone}>
          Cancel
        </Button>
        <Button
          disabled={!parsed || !canImport(parsed) || importCases.isPending}
          onClick={submit}
          title={
            parsed && parsed.cases.length > MAX_IMPORT_CASES
              ? `At most ${MAX_IMPORT_CASES} cases per import`
              : undefined
          }
        >
          {importCases.isPending
            ? "Importing…"
            : parsed && parsed.cases.length > 0
              ? `Import ${parsed.cases.length} case${parsed.cases.length === 1 ? "" : "s"}`
              : "Import"}
        </Button>
      </div>
    </div>
  );
}
