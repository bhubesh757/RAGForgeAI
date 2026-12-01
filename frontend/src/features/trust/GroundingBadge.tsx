import { ShieldAlert, ShieldCheck, ShieldQuestion } from "lucide-react";

import { Badge, type BadgeTone } from "@/components/ui/badge";
import type { Grounding } from "@/types/api";

const LABELS: Record<Grounding["label"], { text: string; tone: BadgeTone }> = {
  grounded: { text: "Grounded", tone: "success" },
  partial: { text: "Partly grounded", tone: "warning" },
  not_grounded: { text: "Not grounded", tone: "danger" },
};

/**
 * How much of the answer is supported by the cited sources. The score is a lexical
 * heuristic (word overlap), so the tooltip says so instead of claiming certainty.
 */
export function GroundingBadge({ grounding }: { grounding: Grounding | null | undefined }) {
  if (!grounding) return null;
  const { text, tone } = LABELS[grounding.label] ?? LABELS.not_grounded;
  const Icon =
    grounding.label === "grounded"
      ? ShieldCheck
      : grounding.label === "partial"
        ? ShieldQuestion
        : ShieldAlert;
  const percent = Math.round(Math.min(1, Math.max(0, grounding.score)) * 100);
  const explanation = `${percent}% of the answer's wording is supported by the cited sources (lexical heuristic, not a fact check).`;
  return (
    <Badge tone={tone} title={explanation} aria-label={`${text}: ${explanation}`}>
      <Icon className="size-3" aria-hidden />
      {text}
    </Badge>
  );
}
