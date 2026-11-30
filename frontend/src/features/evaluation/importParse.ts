/**
 * Client-side parsing of evaluation case files (JSON, JSONL, CSV) into the
 * import endpoint's `EvalCaseInput[]` shape, with per-row validation messages.
 * Invalid rows are skipped and reported; valid rows can still be imported.
 */

import type { EvalCaseInput } from "@/types/evaluation";

/** Limits enforced by the import endpoint (contract E). */
export const MAX_IMPORT_CASES = 500;
export const MAX_QUESTION_CHARS = 4000;

export type ImportFormat = "json" | "jsonl" | "csv";

export interface ImportParseResult {
  format: ImportFormat;
  cases: EvalCaseInput[];
  /** Human-readable problems, e.g. "Row 3: question is required." */
  errors: string[];
}

/** Separators accepted for a list of sources inside one CSV cell. */
const SOURCE_SEPARATOR = /[;|\n]/;

export function detectFormat(filename: string, text: string): ImportFormat {
  const lower = filename.toLowerCase();
  if (lower.endsWith(".jsonl") || lower.endsWith(".ndjson")) return "jsonl";
  if (lower.endsWith(".csv")) return "csv";
  if (lower.endsWith(".json")) return "json";
  const trimmed = text.trimStart();
  if (trimmed.startsWith("[")) return "json";
  if (trimmed.startsWith("{")) {
    // One object spanning the whole file is JSON; one object per line is JSONL.
    try {
      JSON.parse(trimmed);
      return "json";
    } catch {
      return "jsonl";
    }
  }
  return "csv";
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function splitSources(value: string): string[] {
  return value
    .split(SOURCE_SEPARATOR)
    .map((s) => s.trim())
    .filter((s) => s !== "");
}

/** Validate one raw case object; returns the normalized case or a list of problems. */
export function normalizeCase(
  raw: unknown,
): { ok: true; value: EvalCaseInput } | { ok: false; problems: string[] } {
  if (!isRecord(raw)) return { ok: false, problems: ["expected an object"] };
  const problems: string[] = [];

  const question = typeof raw.question === "string" ? raw.question.trim() : "";
  if (raw.question !== undefined && typeof raw.question !== "string") {
    problems.push("question must be text");
  } else if (question === "") {
    problems.push("question is required");
  } else if (question.length > MAX_QUESTION_CHARS) {
    problems.push(`question is longer than ${MAX_QUESTION_CHARS} characters`);
  }

  let expectedAnswer: string | null = null;
  const rawAnswer = raw.expected_answer;
  if (typeof rawAnswer === "string") expectedAnswer = rawAnswer.trim() || null;
  else if (typeof rawAnswer === "number" || typeof rawAnswer === "boolean")
    expectedAnswer = String(rawAnswer);
  else if (rawAnswer !== undefined && rawAnswer !== null)
    problems.push("expected_answer must be text");

  let sources: string[] = [];
  const rawSources = raw.expected_sources;
  if (typeof rawSources === "string") sources = splitSources(rawSources);
  else if (Array.isArray(rawSources)) {
    if (rawSources.every((s) => typeof s === "string")) {
      sources = (rawSources as string[]).map((s) => s.trim()).filter((s) => s !== "");
    } else problems.push("expected_sources must be a list of filenames");
  } else if (rawSources !== undefined && rawSources !== null) {
    problems.push("expected_sources must be a list of filenames");
  }

  let metadata: Record<string, unknown> = {};
  if (isRecord(raw.metadata)) metadata = raw.metadata;
  else if (raw.metadata !== undefined && raw.metadata !== null)
    problems.push("metadata must be an object");

  if (problems.length > 0) return { ok: false, problems };
  return {
    ok: true,
    value: { question, expected_answer: expectedAnswer, expected_sources: sources, metadata },
  };
}

/** RFC 4180-style CSV parser: quoted fields, escaped quotes, newlines inside quotes. */
export function parseCsv(text: string): string[][] {
  const rows: string[][] = [];
  let row: string[] = [];
  let field = "";
  let inQuotes = false;
  for (let i = 0; i < text.length; i += 1) {
    const char = text[i];
    if (inQuotes) {
      if (char === '"') {
        if (text[i + 1] === '"') {
          field += '"';
          i += 1;
        } else inQuotes = false;
      } else field += char;
    } else if (char === '"') inQuotes = true;
    else if (char === ",") {
      row.push(field);
      field = "";
    } else if (char === "\n" || char === "\r") {
      if (char === "\r" && text[i + 1] === "\n") i += 1;
      row.push(field);
      rows.push(row);
      row = [];
      field = "";
    } else field += char;
  }
  if (field !== "" || row.length > 0) {
    row.push(field);
    rows.push(row);
  }
  return rows.filter((r) => r.some((cell) => cell.trim() !== ""));
}

const CSV_COLUMNS = new Set(["question", "expected_answer", "expected_sources", "metadata"]);

function csvRows(text: string, errors: string[]): { line: number; raw: unknown }[] {
  const rows = parseCsv(text);
  if (rows.length === 0) return [];
  const header = rows[0].map((h) => h.trim().toLowerCase());
  if (!header.includes("question")) {
    errors.push('The CSV needs a header row with a "question" column.');
    return [];
  }
  return rows.slice(1).map((cells, index) => {
    const raw: Record<string, unknown> = {};
    const extra: Record<string, string> = {};
    header.forEach((column, col) => {
      const cell = cells[col] ?? "";
      if (column === "") return;
      if (column === "metadata") {
        if (cell.trim() === "") return;
        try {
          raw.metadata = JSON.parse(cell);
        } catch {
          raw.metadata = "invalid";
        }
      } else if (CSV_COLUMNS.has(column)) raw[column] = cell;
      else if (cell.trim() !== "") extra[column] = cell.trim();
    });
    if (Object.keys(extra).length > 0) {
      raw.metadata = isRecord(raw.metadata)
        ? { ...extra, ...raw.metadata }
        : (raw.metadata ?? extra);
    }
    // Data rows are numbered from 1 (the header row is not counted).
    return { line: index + 1, raw };
  });
}

/** Parse an uploaded file's text into import cases + problems. */
export function parseImportFile(filename: string, text: string): ImportParseResult {
  const content = text.replace(/^\uFEFF/, "");
  const format = detectFormat(filename, content);
  const errors: string[] = [];
  let items: { line: number; raw: unknown }[] = [];
  let label = "Row";

  if (format === "json") {
    let body: unknown;
    try {
      body = JSON.parse(content);
    } catch {
      return { format, cases: [], errors: ["The file is not valid JSON."] };
    }
    const list = Array.isArray(body) ? body : isRecord(body) ? body.cases : undefined;
    if (!Array.isArray(list)) {
      return {
        format,
        cases: [],
        errors: ['Expected a JSON array of cases or an object with a "cases" array.'],
      };
    }
    label = "Case";
    items = list.map((raw, index) => ({ line: index + 1, raw }));
  } else if (format === "jsonl") {
    label = "Line";
    content.split(/\r?\n/).forEach((line, index) => {
      if (line.trim() === "") return;
      try {
        items.push({ line: index + 1, raw: JSON.parse(line) });
      } catch {
        errors.push(`Line ${index + 1}: not valid JSON.`);
      }
    });
  } else {
    items = csvRows(content, errors);
  }

  const cases: EvalCaseInput[] = [];
  for (const item of items) {
    const result = normalizeCase(item.raw);
    if (result.ok) cases.push(result.value);
    else errors.push(`${label} ${item.line}: ${result.problems.join("; ")}.`);
  }
  if (cases.length === 0 && errors.length === 0) errors.push("The file contains no cases.");
  if (cases.length > MAX_IMPORT_CASES) {
    errors.push(
      `Only ${MAX_IMPORT_CASES} cases can be imported at once; the file has ${cases.length}.`,
    );
  }
  return { format, cases, errors };
}

/** Whether a parse result can be sent to the import endpoint. */
export function canImport(result: ImportParseResult): boolean {
  return result.cases.length > 0 && result.cases.length <= MAX_IMPORT_CASES;
}

/** Parse the comma/semicolon/newline separated sources field. */
export function parseSourcesField(text: string): string[] {
  return text
    .split(/[,;\n]/)
    .map((s) => s.trim())
    .filter((s) => s !== "");
}
