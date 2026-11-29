import { CredentialPicker } from "@/components/CredentialPicker";
import { Field } from "@/components/ui/field";
import { Input, Select, Textarea } from "@/components/ui/input";
import { MAX_OUTPUT_TOKENS, MAX_TEMPERATURE, MAX_TOP_K, MIN_TEMPERATURE } from "@/config/constants";
import type { PlaygroundFormState } from "@/features/playground/configForm";
import type {
  KnowledgeBase,
  LlmProvider,
  NoAnswerBehavior,
  ProjectLlmProvider,
  Secret,
} from "@/types/api";

interface PlaygroundConfigPanelProps {
  form: PlaygroundFormState;
  onChange: (patch: Partial<PlaygroundFormState>) => void;
  knowledgeBases: KnowledgeBase[];
  /** Project-aware providers (with `credential_source`) when available, else the global list. */
  llmProviders: (LlmProvider | ProjectLlmProvider)[];
  secrets: Secret[];
}

/** Retrieval and generation parameters for playground questions. */
export function PlaygroundConfigPanel({
  form,
  onChange,
  knowledgeBases,
  llmProviders,
  secrets,
}: PlaygroundConfigPanelProps) {
  const provider = llmProviders.find((p) => p.id === form.llmProvider);
  return (
    <div className="space-y-4">
      <Field id="pg-kb" label="Knowledge base">
        <Select
          id="pg-kb"
          value={form.knowledgeBaseId}
          onChange={(e) => onChange({ knowledgeBaseId: e.target.value })}
        >
          <option value="">Select a knowledge base…</option>
          {knowledgeBases.map((kb) => (
            <option key={kb.id} value={kb.id}>
              {kb.name} ({kb.chunk_count} chunks)
            </option>
          ))}
        </Select>
      </Field>

      <fieldset className="space-y-3">
        <legend className="mb-2 text-xs font-semibold tracking-wide text-muted-foreground uppercase">
          Retrieval
        </legend>
        <div className="grid grid-cols-2 gap-3">
          <Field id="pg-top-k" label="Top K">
            <Input
              id="pg-top-k"
              type="number"
              min={1}
              max={MAX_TOP_K}
              value={form.topK}
              onChange={(e) => onChange({ topK: Number(e.target.value) })}
            />
          </Field>
          <Field id="pg-threshold" label="Score threshold">
            <Input
              id="pg-threshold"
              type="number"
              step="0.01"
              min={-1}
              max={1}
              value={form.scoreThreshold}
              onChange={(e) => onChange({ scoreThreshold: Number(e.target.value) })}
            />
          </Field>
        </div>
        <Field id="pg-filter" label="Metadata filter (JSON)">
          <Textarea
            id="pg-filter"
            rows={2}
            className="font-mono text-xs"
            placeholder='{"source": "handbook"}'
            value={form.metadataFilter}
            onChange={(e) => onChange({ metadataFilter: e.target.value })}
          />
        </Field>
      </fieldset>

      <fieldset className="space-y-3">
        <legend className="mb-2 text-xs font-semibold tracking-wide text-muted-foreground uppercase">
          Generation
        </legend>
        <Field id="pg-provider" label="LLM provider">
          <Select
            id="pg-provider"
            value={form.llmProvider}
            onChange={(e) => onChange({ llmProvider: e.target.value, model: "" })}
          >
            <option value="">Server default</option>
            {llmProviders.map((p) => (
              <option key={p.id} value={p.id} disabled={!p.configured && form.credential === ""}>
                {p.display_name}
                {p.local_demo ? " (local demo)" : ""}
                {p.configured ? "" : " (not configured)"}
              </option>
            ))}
          </Select>
        </Field>
        <Field id="pg-credential" label="API key">
          <CredentialPicker
            id="pg-credential"
            provider={provider}
            value={form.credential}
            secrets={secrets}
            onChange={(credential) => onChange({ credential })}
          />
        </Field>
        <Field id="pg-model" label="Model">
          <Select
            id="pg-model"
            value={form.model}
            disabled={!provider}
            onChange={(e) => onChange({ model: e.target.value })}
          >
            <option value="">
              {provider ? `Default (${provider.default_model})` : "Provider default"}
            </option>
            {provider?.models.map((m) => (
              <option key={m} value={m}>
                {m}
              </option>
            ))}
          </Select>
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field id="pg-temperature" label="Temperature">
            <Input
              id="pg-temperature"
              type="number"
              step="0.1"
              min={MIN_TEMPERATURE}
              max={MAX_TEMPERATURE}
              placeholder="Default"
              value={form.temperature}
              onChange={(e) => onChange({ temperature: e.target.value })}
            />
          </Field>
          <Field id="pg-max-tokens" label="Max tokens">
            <Input
              id="pg-max-tokens"
              type="number"
              min={1}
              max={MAX_OUTPUT_TOKENS}
              placeholder="Default"
              value={form.maxTokens}
              onChange={(e) => onChange({ maxTokens: e.target.value })}
            />
          </Field>
        </div>
        <Field id="pg-no-answer" label="When no context is found">
          <Select
            id="pg-no-answer"
            value={form.noAnswerBehavior}
            onChange={(e) => onChange({ noAnswerBehavior: e.target.value as NoAnswerBehavior })}
          >
            <option value="refuse">Say “I don't know”</option>
            <option value="answer_anyway">Answer anyway</option>
          </Select>
        </Field>
        <Field id="pg-system" label="System prompt">
          <Textarea
            id="pg-system"
            rows={3}
            placeholder="Server default"
            value={form.systemPrompt}
            onChange={(e) => onChange({ systemPrompt: e.target.value })}
          />
        </Field>
        <Field id="pg-template" label="Prompt template">
          <Textarea
            id="pg-template"
            rows={3}
            placeholder="Server default"
            value={form.promptTemplate}
            onChange={(e) => onChange({ promptTemplate: e.target.value })}
          />
        </Field>
      </fieldset>
    </div>
  );
}
