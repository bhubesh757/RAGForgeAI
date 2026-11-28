/**
 * Test data and timing constants for the critical-path suite.
 * Accessible names the suite relies on are documented in docs/testing.md ("E2E selector contract").
 */
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
export const FIXTURES_DIR = path.resolve(HERE, "..", "fixtures");

export const KB_FIXTURE_FILE = path.join(FIXTURES_DIR, "ragforge-handbook.txt");
export const KB_FIXTURE_NAME = "ragforge-handbook.txt";
export const FLOW_FIXTURE_FILE = path.join(FIXTURES_DIR, "uppercase.ragforge-flow.json");
export const FLOW_FIXTURE_NODE_COUNT = 3;

/** Question answerable only from the fixture document, and the fact the answer must contain. */
export const PLAYGROUND_QUESTION = "What is the name of the RAGForge mascot?";
export const EXPECTED_ANSWER_FACT = /Ember/;

export const FLOW_RUN_INPUT = "hello ragforge";
export const FLOW_RUN_EXPECTED_OUTPUT = "HELLO RAGFORGE";

export const TEST_PASSWORD = "e2e-correct-horse-battery";

/** Ingestion (worker) and run completion are asynchronous; allow for cold starts. */
export const INDEXING_TIMEOUT_MS = 60_000;
export const RUN_TIMEOUT_MS = 60_000;

/** Unique suffix so repeated runs against the same database never collide. */
export function uniqueSuffix(): string {
  return `${Date.now().toString(36)}${Math.floor(Math.random() * 1e6).toString(36)}`;
}
