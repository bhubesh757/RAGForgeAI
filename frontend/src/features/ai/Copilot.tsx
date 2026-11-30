import * as DialogPrimitive from "@radix-ui/react-dialog";
import { Sparkles, X } from "lucide-react";
import { useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { CopilotChat } from "@/features/ai/CopilotChat";
import { CopilotCode } from "@/features/ai/CopilotCode";
import { useAiStatus } from "@/hooks/useAi";

/** Floating launcher + right-side drawer for the project AI copilot. */
export function Copilot({ projectId }: { projectId: string }) {
  const [open, setOpen] = useState(false);
  const status = useAiStatus(projectId, open);

  return (
    <DialogPrimitive.Root open={open} onOpenChange={setOpen}>
      <DialogPrimitive.Trigger
        aria-label="Open AI copilot"
        className="fixed right-4 bottom-4 z-30 flex size-12 items-center justify-center rounded-full bg-primary text-primary-foreground shadow-lg hover:bg-primary/90"
      >
        <Sparkles className="size-5" aria-hidden />
      </DialogPrimitive.Trigger>
      <DialogPrimitive.Portal>
        <DialogPrimitive.Overlay className="fixed inset-0 z-40 bg-black/30" />
        <DialogPrimitive.Content
          aria-describedby={undefined}
          className="fixed inset-y-0 right-0 z-50 flex w-full flex-col border-l border-border bg-surface shadow-xl sm:max-w-md"
        >
          <div className="flex items-center justify-between gap-2 border-b border-border p-3">
            <div className="flex min-w-0 flex-col gap-1">
              <DialogPrimitive.Title className="flex items-center gap-2 font-semibold">
                <Sparkles className="size-4 text-primary" aria-hidden /> AI copilot
              </DialogPrimitive.Title>
              {status.data ? (
                <div className="flex flex-wrap items-center gap-1">
                  <Badge tone={status.data.local_demo ? "warning" : "success"}>
                    {status.data.provider} · {status.data.model}
                  </Badge>
                  {status.data.local_demo ? (
                    <span className="text-xs text-muted-foreground">
                      Demo mode — add a Gemini key in Secrets or Account → API keys for full AI
                    </span>
                  ) : null}
                </div>
              ) : null}
            </div>
            <DialogPrimitive.Close
              aria-label="Close copilot"
              className="rounded-md p-1 text-muted-foreground hover:bg-muted"
            >
              <X className="size-4" />
            </DialogPrimitive.Close>
          </div>
          <Tabs defaultValue="chat" className="flex min-h-0 flex-1 flex-col">
            <TabsList>
              <TabsTrigger value="chat">Chat</TabsTrigger>
              <TabsTrigger value="code">Code</TabsTrigger>
            </TabsList>
            <TabsContent value="chat" className="flex flex-col data-[state=inactive]:hidden">
              <CopilotChat projectId={projectId} onNavigated={() => setOpen(false)} />
            </TabsContent>
            <TabsContent value="code" className="flex flex-col data-[state=inactive]:hidden">
              <CopilotCode projectId={projectId} />
            </TabsContent>
          </Tabs>
        </DialogPrimitive.Content>
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>
  );
}
