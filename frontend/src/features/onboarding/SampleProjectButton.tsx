import { Sparkles } from "lucide-react";
import { useNavigate } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { useCreateSampleProject } from "@/hooks/useProjects";
import { errorMessage } from "@/services/http";

/** One click to a ready-made project: indexed docs, a flow, a deployment and an evaluation. */
export function SampleProjectButton({
  variant = "secondary",
}: {
  variant?: "primary" | "secondary";
}) {
  const sample = useCreateSampleProject();
  const navigate = useNavigate();
  return (
    <span className="inline-flex flex-col items-center gap-1">
      <Button
        variant={variant}
        disabled={sample.isPending}
        onClick={() =>
          sample.mutate(undefined, { onSuccess: (project) => navigate(`/projects/${project.id}`) })
        }
      >
        <Sparkles aria-hidden /> {sample.isPending ? "Setting up…" : "Explore a sample project"}
      </Button>
      {sample.error ? (
        <span role="alert" className="text-xs text-danger">
          {errorMessage(sample.error)}
        </span>
      ) : null}
    </span>
  );
}
