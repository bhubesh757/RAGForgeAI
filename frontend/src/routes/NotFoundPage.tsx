import { Link } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/states";

/** Fallback for unknown routes. */
export function NotFoundPage() {
  return (
    <div className="p-6">
      <EmptyState
        title="Page not found"
        description="The page does not exist or you do not have access to it."
        action={
          <Button asChild variant="secondary">
            <Link to="/">Back to projects</Link>
          </Button>
        }
      />
    </div>
  );
}
