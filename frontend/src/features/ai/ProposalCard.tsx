import { Check, ExternalLink } from "lucide-react";
import { useState } from "react";
import { useNavigate } from "react-router-dom";

import { CopyButton } from "@/components/CopyButton";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useApplyProposal, type ApplyResult } from "@/hooks/useAi";
import { errorMessage } from "@/services/http";
import type { CopilotProposal } from "@/types/ai";

const KIND_LABEL: Record<CopilotProposal["kind"], string> = {
  create_flow: "Flow",
  create_pipeline: "Pipeline",
  create_knowledge_base: "Knowledge base",
  create_deployment: "Deployment",
  create_secret: "Secret",
  navigate: "Navigate",
};

interface ProposalCardProps {
  projectId: string;
  proposal: CopilotProposal;
  status: "applied" | "dismissed" | undefined;
  onStatus: (status: "applied" | "dismissed") => void;
  /** Called after navigating so the host can close the drawer. */
  onNavigated: () => void;
}

/** An action proposed by the copilot; nothing runs until the user clicks Apply. */
export function ProposalCard({
  projectId,
  proposal,
  status,
  onStatus,
  onNavigated,
}: ProposalCardProps) {
  const navigate = useNavigate();
  const apply = useApplyProposal(projectId);
  const [secretValue, setSecretValue] = useState("");
  const [result, setResult] = useState<ApplyResult | null>(null);
  const isSecret = proposal.kind === "create_secret";
  const inputId = `secret-${proposal.id}`;

  const onApply = () =>
    apply.mutate(
      { proposal, ...(isSecret ? { secretValue } : {}) },
      {
        onSuccess: (r) => {
          setSecretValue("");
          setResult(r);
          onStatus("applied");
          if (r.navigateTo) {
            navigate(r.navigateTo);
            onNavigated();
          }
        },
      },
    );

  return (
    <div
      role="group"
      aria-label={`Proposal: ${proposal.title}`}
      className="mt-2 flex flex-col gap-2 rounded-md border border-border bg-surface p-3 text-sm"
    >
      <div className="flex items-start justify-between gap-2">
        <span className="font-medium">{proposal.title}</span>
        <Badge tone="info">{KIND_LABEL[proposal.kind]}</Badge>
      </div>
      <p className="text-muted-foreground">{proposal.summary}</p>
      {isSecret && status !== "applied" && status !== "dismissed" ? (
        <div className="flex flex-col gap-1">
          <label htmlFor={inputId} className="text-xs font-medium">
            Value for {proposal.payload.name}
          </label>
          <Input
            id={inputId}
            type="password"
            autoComplete="off"
            value={secretValue}
            onChange={(e) => setSecretValue(e.target.value)}
          />
          <p className="text-xs text-muted-foreground">
            Sent only to your project secrets — never to the AI.
          </p>
        </div>
      ) : null}
      {status === "applied" ? (
        <div className="flex flex-col gap-1">
          <Badge tone="success" className="w-fit">
            <Check className="size-3" aria-hidden /> Applied
          </Badge>
          {result?.message ? <span className="text-xs">{result.message}</span> : null}
          {result?.invokeUrl ? (
            <span className="flex items-center gap-1 text-xs">
              <code className="min-w-0 flex-1 break-all">{result.invokeUrl}</code>
              <CopyButton value={result.invokeUrl} label="Copy invoke URL" />
            </span>
          ) : null}
        </div>
      ) : status === "dismissed" ? (
        <Badge className="w-fit">Dismissed</Badge>
      ) : (
        <div className="flex flex-wrap items-center gap-2">
          <Button
            size="sm"
            onClick={onApply}
            disabled={apply.isPending || (isSecret && !secretValue)}
          >
            {proposal.kind === "navigate" ? <ExternalLink /> : null}
            {apply.isPending ? "Applying…" : "Apply"}
          </Button>
          <Button size="sm" variant="ghost" onClick={() => onStatus("dismissed")}>
            Dismiss
          </Button>
        </div>
      )}
      {apply.error && status !== "applied" ? (
        <p role="alert" className="text-xs text-danger">
          Failed: {errorMessage(apply.error)}
        </p>
      ) : null}
    </div>
  );
}
