import { PageHeader } from "@/components/PageHeader";

/** Placeholder until the monitoring UI lands (v0.4, see docs/v0.4-plan.md). */
export function MonitoringPage() {
  return (
    <div className="p-6">
      <PageHeader
        title="Monitoring"
        description="Runs, latency, failures, tokens, cost and feedback."
      />
    </div>
  );
}
