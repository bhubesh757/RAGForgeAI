import { ExternalLink, Globe, Power, PowerOff, RefreshCw } from "lucide-react";
import { useState, type FormEvent } from "react";

import { CodeBlock } from "@/components/CodeBlock";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { CopyButton } from "@/components/CopyButton";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Input, Textarea } from "@/components/ui/input";
import { ErrorState, LoadingState } from "@/components/ui/states";
import {
  SHARE_MAX_DAILY_CAP,
  SHARE_MAX_RATE_PER_MIN,
  SHARE_MAX_STARTERS,
  SHARE_MIN_DAILY_CAP,
  SHARE_MIN_RATE_PER_MIN,
  SHARE_TITLE_MAX,
  SHARE_WELCOME_MAX,
} from "@/config/constants";
import { shareFormFrom, toShareInput, type ShareFormState } from "@/features/share/shareForm";
import { shareUrl, widgetSnippet } from "@/features/share/shareLinks";
import { useRotateShare, useShare, useUpdateShare } from "@/hooks/useShare";
import { errorMessage } from "@/services/http";
import type { Deployment } from "@/types/api";
import type { Share } from "@/types/share";

function UsageMeter({ share }: { share: Share }) {
  const { messages, cap } = share.usage_today;
  const ratio = cap > 0 ? Math.min(1, messages / cap) : 0;
  return (
    <div className="space-y-1">
      <div className="flex justify-between text-xs text-muted-foreground">
        <span id={`usage-${share.public_id}`}>Messages today</span>
        <span className="tabular-nums">
          {messages} / {cap}
        </span>
      </div>
      <div
        role="meter"
        aria-labelledby={`usage-${share.public_id}`}
        aria-valuemin={0}
        aria-valuemax={cap}
        aria-valuenow={messages}
        className="h-2 overflow-hidden rounded-full bg-muted"
      >
        <div
          className={
            ratio >= 1
              ? "h-full bg-danger"
              : ratio >= 0.8
                ? "h-full bg-warning"
                : "h-full bg-primary"
          }
          style={{ width: `${ratio * 100}%` }}
        />
      </div>
    </div>
  );
}

function ShareForm({
  deployment,
  share,
  projectId,
}: {
  deployment: Deployment;
  share: Share | null;
  projectId: string;
}) {
  const update = useUpdateShare(projectId, deployment.id);
  const rotate = useRotateShare(projectId, deployment.id);
  const [form, setForm] = useState<ShareFormState>(() => shareFormFrom(share, deployment.name));
  const [fieldError, setFieldError] = useState<{
    field: keyof ShareFormState;
    error: string;
  } | null>(null);
  const [saved, setSaved] = useState(false);
  const [rotateOpen, setRotateOpen] = useState(false);
  const [preview, setPreview] = useState(false);
  const id = (name: string) => `share-${deployment.id}-${name}`;
  const errorFor = (field: keyof ShareFormState) =>
    fieldError?.field === field ? fieldError.error : null;
  const set = (patch: Partial<ShareFormState>) => {
    setSaved(false);
    setForm((f) => ({ ...f, ...patch }));
  };

  /** Save settings; `enabled` is only sent when the kill switch is pressed. */
  const save = (enabled?: boolean) => {
    const result = toShareInput(form);
    if (!result.ok) {
      setFieldError({ field: result.field, error: result.error });
      return;
    }
    setFieldError(null);
    update.mutate(enabled === undefined ? result.input : { ...result.input, enabled }, {
      onSuccess: () => setSaved(true),
    });
  };

  const submit = (event: FormEvent) => {
    event.preventDefault();
    save();
  };

  const enabled = share?.enabled ?? false;
  const link = share ? shareUrl(share.public_id) : null;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <Globe className="size-4 text-primary" aria-hidden />
          <span className="text-sm font-medium">Public chat</span>
          <Badge tone={enabled ? "success" : "neutral"}>{enabled ? "Live" : "Off"}</Badge>
        </div>
        <Button
          size="sm"
          variant={enabled ? "secondary" : "primary"}
          disabled={update.isPending}
          onClick={() => save(!enabled)}
        >
          {enabled ? <PowerOff aria-hidden /> : <Power aria-hidden />}
          {enabled ? "Disable public chat" : "Enable public chat"}
        </Button>
      </div>
      <p className="rounded-md border border-border bg-muted/50 p-2 text-xs text-muted-foreground">
        Anyone with the link can chat. It is not locked to your domain: the rate limit, the daily
        cap and this switch are what protect your LLM budget. Rotate the link to cut off old copies.
      </p>
      {share ? <UsageMeter share={share} /> : null}

      <form onSubmit={submit} className="grid gap-4 sm:grid-cols-2" aria-label="Share settings">
        <Field id={id("title")} label="Title" error={errorFor("title")}>
          <Input
            id={id("title")}
            aria-describedby={`${id("title")}-desc`}
            aria-invalid={errorFor("title") ? true : undefined}
            maxLength={SHARE_TITLE_MAX}
            value={form.title}
            onChange={(e) => set({ title: e.target.value })}
          />
        </Field>
        <Field
          id={id("accent")}
          label="Accent color"
          hint="Used for the chat header and buttons."
          error={errorFor("accent")}
        >
          <div className="flex items-center gap-2">
            <input
              type="color"
              aria-label="Pick accent color"
              className="h-9 w-12 shrink-0 cursor-pointer rounded-md border border-border bg-surface"
              value={/^#[0-9a-fA-F]{6}$/.test(form.accent) ? form.accent : "#000000"}
              onChange={(e) => set({ accent: e.target.value })}
            />
            <Input
              id={id("accent")}
              aria-describedby={`${id("accent")}-desc`}
              aria-invalid={errorFor("accent") ? true : undefined}
              className="font-mono"
              value={form.accent}
              onChange={(e) => set({ accent: e.target.value })}
            />
          </div>
        </Field>
        <Field
          id={id("welcome")}
          label="Welcome message"
          error={errorFor("welcome")}
          className="sm:col-span-2"
        >
          <Textarea
            id={id("welcome")}
            aria-describedby={`${id("welcome")}-desc`}
            rows={2}
            maxLength={SHARE_WELCOME_MAX}
            value={form.welcome}
            onChange={(e) => set({ welcome: e.target.value })}
          />
        </Field>
        <Field
          id={id("starters")}
          label="Starter questions"
          hint={`One per line, up to ${SHARE_MAX_STARTERS}.`}
          error={errorFor("starters")}
          className="sm:col-span-2"
        >
          <Textarea
            id={id("starters")}
            aria-describedby={`${id("starters")}-desc`}
            aria-invalid={errorFor("starters") ? true : undefined}
            rows={3}
            value={form.starters}
            onChange={(e) => set({ starters: e.target.value })}
          />
        </Field>
        <Field
          id={id("rate")}
          label="Messages per minute"
          hint={`Per link, ${SHARE_MIN_RATE_PER_MIN}–${SHARE_MAX_RATE_PER_MIN}. Each visitor is also limited by IP.`}
          error={errorFor("ratePerMin")}
        >
          <Input
            id={id("rate")}
            aria-describedby={`${id("rate")}-desc`}
            aria-invalid={errorFor("ratePerMin") ? true : undefined}
            inputMode="numeric"
            value={form.ratePerMin}
            onChange={(e) => set({ ratePerMin: e.target.value })}
          />
        </Field>
        <Field
          id={id("cap")}
          label="Daily message cap"
          hint={`${SHARE_MIN_DAILY_CAP}–${SHARE_MAX_DAILY_CAP}. Resets at midnight UTC.`}
          error={errorFor("dailyCap")}
        >
          <Input
            id={id("cap")}
            aria-describedby={`${id("cap")}-desc`}
            aria-invalid={errorFor("dailyCap") ? true : undefined}
            inputMode="numeric"
            value={form.dailyCap}
            onChange={(e) => set({ dailyCap: e.target.value })}
          />
        </Field>
        <div className="flex flex-wrap items-center gap-3 sm:col-span-2">
          <Button type="submit" size="sm" disabled={update.isPending}>
            {update.isPending ? "Saving…" : "Save settings"}
          </Button>
          {saved && !update.isPending ? (
            <span role="status" className="text-xs text-success">
              Saved
            </span>
          ) : null}
          {update.error ? (
            <span role="alert" className="text-xs text-danger">
              {errorMessage(update.error)}
            </span>
          ) : null}
        </div>
      </form>

      {share && link ? (
        <div className="space-y-3 border-t border-border pt-4">
          <div className="space-y-1">
            <span className="text-sm font-medium">Share link</span>
            <div className="flex flex-wrap items-center gap-2">
              <code
                aria-label={`Share link for ${deployment.name}`}
                className="min-w-0 flex-1 overflow-x-auto rounded-md border border-border bg-muted px-3 py-1.5 font-mono text-xs whitespace-nowrap"
              >
                {link}
              </code>
              <CopyButton value={link} label={`Copy share link for ${deployment.name}`} />
              <Button variant="ghost" size="sm" asChild>
                <a href={link} target="_blank" rel="noopener noreferrer">
                  <ExternalLink aria-hidden /> Open
                </a>
              </Button>
            </div>
          </div>
          <div className="space-y-1">
            <span className="text-sm font-medium">Website widget</span>
            <p className="text-xs text-muted-foreground">
              Paste this before <code className="font-mono">&lt;/body&gt;</code> on any page to add
              a chat bubble.
            </p>
            <CodeBlock
              label={`Widget snippet for ${deployment.name}`}
              code={widgetSnippet(share.public_id)}
            />
          </div>
          <div className="flex flex-wrap gap-2">
            <Button
              variant="secondary"
              size="sm"
              onClick={() => {
                rotate.reset();
                setRotateOpen(true);
              }}
            >
              <RefreshCw aria-hidden /> Rotate link
            </Button>
            {enabled ? (
              <Button
                variant="ghost"
                size="sm"
                aria-pressed={preview}
                onClick={() => setPreview((p) => !p)}
              >
                {preview ? "Hide preview" : "Show preview"}
              </Button>
            ) : null}
          </div>
          {enabled && preview ? (
            <iframe
              title={`Preview of ${share.title}`}
              src={`${link}?embed=1`}
              sandbox="allow-scripts allow-same-origin allow-forms allow-popups"
              referrerPolicy="no-referrer"
              className="h-[32rem] w-full max-w-sm rounded-lg border border-border bg-background"
            />
          ) : null}
        </div>
      ) : null}

      <ConfirmDialog
        open={rotateOpen}
        onOpenChange={setRotateOpen}
        title="Rotate the share link?"
        description="The current link and every widget using it stop working immediately. You will need to update the snippet on your website."
        confirmLabel="Rotate link"
        pending={rotate.isPending}
        error={rotate.error}
        onConfirm={() => rotate.mutate(undefined, { onSuccess: () => setRotateOpen(false) })}
      />
    </div>
  );
}

/** Share & embed settings for one deployment (Contract P). */
export function SharePanel({
  projectId,
  deployment,
}: {
  projectId: string;
  deployment: Deployment;
}) {
  const share = useShare(projectId, deployment.id);
  if (share.isLoading) return <LoadingState label="Loading share settings" />;
  if (share.error) return <ErrorState error={share.error} onRetry={() => void share.refetch()} />;
  return (
    <ShareForm
      // Re-seed the form when the share is first created or the link rotates.
      key={share.data?.public_id ?? "new"}
      projectId={projectId}
      deployment={deployment}
      share={share.data ?? null}
    />
  );
}
