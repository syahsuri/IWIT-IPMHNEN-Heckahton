import { useMutation } from "@tanstack/react-query";
import { Check, Copy, FileText, Trash2, Upload } from "lucide-react";
import { useRef, useState } from "react";

import { MessageList, Notice, Section } from "@/components/cases/shared";
import { FormField, textareaClass } from "@/components/FormField";
import { OptionSelect } from "@/components/OptionSelect";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import { useAbuseReports, useAbuseTargets, useDisplayTimeZone, useInvalidateCases } from "@/hooks/queries";
import { fromLocalInput, nowLocalInput } from "@/lib/datetime";
import { errorMessage } from "@/lib/errors";
import { formatDateTime } from "@/lib/format";
import { api, ApiError } from "@/services/api";
import type { AbuseChannel, AbuseDraft, AbuseReport, AbuseStatus, AbuseTarget, Case } from "@/types/api";

const CHANNELS: { value: AbuseChannel; label: string }[] = [
  { value: "email", label: "E-mail" },
  { value: "form", label: "Web form" },
  { value: "portal", label: "Portal" },
  { value: "in_app", label: "In-app / store listing" },
  { value: "phone", label: "Phone / call centre" },
  { value: "other", label: "Other" },
];

const LATER_STATUSES: { value: AbuseStatus; label: string }[] = [
  { value: "sent", label: "Sent" },
  { value: "acknowledged", label: "Acknowledged" },
  { value: "actioned", label: "Actioned (taken down)" },
  { value: "rejected", label: "Rejected" },
  { value: "no_reply", label: "No reply" },
];

export function CaseAbuse({ caseData }: { caseData: Case }) {
  const [draft, setDraft] = useState<AbuseDraft | null>(null);
  const [target, setTarget] = useState<AbuseTarget | null>(null);
  return (
    <div className="space-y-4">
      <Notice tone="info">
        The app only drafts and records. You send each report yourself, then record the real send time and the ticket number exactly as the
        provider gives it. Reports sent after the first submission can only go in as evidence updates (max 5).
      </Notice>
      <div className="grid gap-4 xl:grid-cols-2">
        <TargetsCard
          caseData={caseData}
          onDraft={(t, d) => {
            setTarget(t);
            setDraft(d);
          }}
        />
        {draft && target ? (
          <DraftCard key={`${target.kind}-${target.provider}`} caseData={caseData} target={target} draft={draft} onDone={() => setDraft(null)} />
        ) : (
          <Section title="Draft">
            <p className="text-sm text-muted-foreground">Choose a recipient to draft a report.</p>
          </Section>
        )}
      </div>
      <ReportsCard caseData={caseData} />
    </div>
  );
}

function TargetsCard({ caseData, onDraft }: { caseData: Case; onDraft: (t: AbuseTarget, d: AbuseDraft) => void }) {
  const { data, isPending, error } = useAbuseTargets(caseData.id);
  const make = useMutation<AbuseDraft, ApiError, AbuseTarget>({
    mutationFn: (t) => api.abuse.draft(caseData.id, { kind: t.kind, provider: t.provider, recipient: t.recipient }),
    onSuccess: (d, t) => onDraft(t, d),
  });
  return (
    <Section title="Where to report" description="From this case's collected signals (RDAP, CDN headers, ads, stores, payment accounts) plus Komdigi.">
      {isPending ? (
        <Skeleton className="h-24" />
      ) : error ? (
        <Notice tone="error">{errorMessage(error)}</Notice>
      ) : (
        <ul className="divide-y rounded-md border text-xs">
          {data.map((t) => (
            <li key={`${t.kind}-${t.provider}`} className="flex items-start justify-between gap-3 px-3 py-2">
              <div className="min-w-0">
                <p>
                  <span className="font-medium">{t.provider}</span> <span className="text-muted-foreground">· {t.kind}</span>
                </p>
                <p className="break-all text-muted-foreground">{t.recipient || "recipient unknown"}</p>
                <p className="text-muted-foreground">{t.why}</p>
                {t.hint && <p className="text-muted-foreground">{t.hint}</p>}
              </div>
              <Button size="sm" variant="outline" disabled={make.isPending} onClick={() => make.mutate(t)}>
                <FileText aria-hidden /> Draft
              </Button>
            </li>
          ))}
        </ul>
      )}
      {make.error && <p className="mt-2 text-xs text-destructive">{errorMessage(make.error)}</p>}
    </Section>
  );
}

function DraftCard({ caseData, target, draft, onDone }: { caseData: Case; target: AbuseTarget; draft: AbuseDraft; onDone: () => void }) {
  const invalidate = useInvalidateCases();
  const [subject, setSubject] = useState(draft.subject);
  const [body, setBody] = useState(draft.body);
  const [recipient, setRecipient] = useState(target.recipient);
  const [channel, setChannel] = useState<AbuseChannel>(target.channel);
  const [alreadySent, setAlreadySent] = useState(false);
  const [sentAt, setSentAt] = useState(nowLocalInput());
  const [copied, setCopied] = useState(false);
  const save = useMutation<AbuseReport, ApiError, void>({
    mutationFn: () =>
      api.abuse.create(caseData.id, {
        kind: target.kind,
        provider: target.provider,
        channel,
        recipient,
        subject,
        body,
        sent_at: alreadySent ? fromLocalInput(sentAt) : null,
      }),
    onSuccess: () => {
      invalidate();
      onDone();
    },
  });
  return (
    <Section
      title={`Draft for ${target.provider}`}
      description={draft.reminder}
      actions={
        <Button
          size="sm"
          variant="ghost"
          onClick={async () => {
            try {
              await navigator.clipboard.writeText(`${subject}\n\n${body}`);
              setCopied(true);
              setTimeout(() => setCopied(false), 1500);
            } catch {
              /* clipboard unavailable */
            }
          }}
        >
          {copied ? <Check aria-hidden /> : <Copy aria-hidden />} Copy text
        </Button>
      }
    >
      <form
        className="grid gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate();
        }}
      >
        <div className="grid gap-3 sm:grid-cols-2">
          <FormField id="abuse-recipient" label="Recipient">
            <Input id="abuse-recipient" value={recipient} onChange={(e) => setRecipient(e.target.value)} />
          </FormField>
          <FormField id="abuse-channel" label="Channel">
            <OptionSelect id="abuse-channel" value={channel} onValueChange={(v) => setChannel(v as AbuseChannel)} options={CHANNELS} />
          </FormField>
        </div>
        <FormField id="abuse-subject" label="Subject">
          <Input id="abuse-subject" value={subject} onChange={(e) => setSubject(e.target.value)} />
        </FormField>
        <FormField id="abuse-body" label="Text">
          <Textarea id="abuse-body" className="min-h-64 bg-card font-mono text-xs" value={body} onChange={(e) => setBody(e.target.value)} />
        </FormField>
        <label className="flex items-center gap-2 text-xs">
          <Checkbox checked={alreadySent} onCheckedChange={(v) => setAlreadySent(v === true)} />
          I already sent it
        </label>
        {alreadySent && (
          <FormField id="abuse-sent-at" label="Sent at (real time)">
            <Input id="abuse-sent-at" type="datetime-local" step="1" value={sentAt} onChange={(e) => setSentAt(e.target.value)} />
          </FormField>
        )}
        {save.error && <Notice tone="error">{errorMessage(save.error)}</Notice>}
        <div className="flex gap-2">
          <Button type="submit" size="sm" disabled={save.isPending}>
            {alreadySent ? "Record as sent" : "Save as draft"}
          </Button>
          <Button type="button" size="sm" variant="ghost" onClick={onDone}>
            Close
          </Button>
        </div>
      </form>
    </Section>
  );
}

function ReportsCard({ caseData }: { caseData: Case }) {
  const { data, isPending } = useAbuseReports(caseData.id);
  return (
    <Section title="Report log" description="What the team sent, ticket numbers copied exactly, and official replies (ACT_TICKET / ACT_ADUAN / ACT_ACK evidence).">
      {isPending ? (
        <Skeleton className="h-20" />
      ) : !data || data.reports.length === 0 ? (
        <p className="text-sm text-muted-foreground">No reports recorded.</p>
      ) : (
        <ol className="grid gap-3 lg:grid-cols-2">
          {data.reports.map((r) => (
            <ReportItem key={r.id} report={r} />
          ))}
        </ol>
      )}
    </Section>
  );
}

function ReportItem({ report }: { report: AbuseReport }) {
  const invalidate = useInvalidateCases();
  const timeZone = useDisplayTimeZone();
  const [sentAt, setSentAt] = useState(nowLocalInput());
  const [ticket, setTicket] = useState("");
  const [replyAt, setReplyAt] = useState(nowLocalInput());
  const [replyText, setReplyText] = useState("");
  const [official, setOfficial] = useState(true);
  const patch = useMutation<AbuseReport, ApiError, Parameters<typeof api.abuse.update>[1]>({
    mutationFn: (body) => api.abuse.update(report.id, body),
    onSuccess: () => {
      invalidate();
      setTicket("");
    },
  });
  const reply = useMutation<AbuseReport, ApiError, void>({
    mutationFn: () => api.abuse.reply(report.id, { received_at: fromLocalInput(replyAt) ?? "", summary: replyText, official }),
    onSuccess: () => {
      invalidate();
      setReplyText("");
    },
  });
  return (
    <li className="space-y-2 rounded-lg border p-3 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span>
          <span className="font-mono">{report.id}</span> · <span className="font-medium">{report.provider}</span>{" "}
          <span className="text-muted-foreground">({report.kind}, {report.channel})</span>
        </span>
        <span className="font-medium capitalize">{report.status.replace("_", " ")}</span>
      </div>
      {report.recipient && <p className="break-all text-muted-foreground">To: {report.recipient}</p>}
      {report.subject && <p>{report.subject}</p>}

      {report.sent_at ? (
        <p>
          Sent <span className="tabular">{formatDateTime(report.sent_at, timeZone)}</span> by {report.sent_by || "—"}
        </p>
      ) : (
        <form
          className="flex flex-wrap items-end gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            patch.mutate({ sent_at: fromLocalInput(sentAt) });
          }}
        >
          <FormField id={`${report.id}-sent`} label="Sent at (real time)">
            <Input id={`${report.id}-sent`} type="datetime-local" step="1" value={sentAt} onChange={(e) => setSentAt(e.target.value)} />
          </FormField>
          <Button type="submit" size="sm" variant="outline" disabled={patch.isPending}>
            Mark sent
          </Button>
        </form>
      )}

      {report.ticket_number ? (
        <p>
          Ticket: <span className="font-mono font-medium">{report.ticket_number}</span>
        </p>
      ) : (
        report.sent_at && (
          <form
            className="flex gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              if (ticket.trim()) patch.mutate({ ticket_number: ticket });
            }}
          >
            <Input aria-label={`Ticket number for ${report.id}`} placeholder="Copy exactly from the provider" value={ticket} onChange={(e) => setTicket(e.target.value)} />
            <Button type="submit" size="sm" variant="outline" disabled={!ticket.trim() || patch.isPending}>
              Save ticket
            </Button>
          </form>
        )
      )}

      {report.sent_at && (
        <div className="max-w-56">
          <OptionSelect
            size="sm"
            ariaLabel={`Status of ${report.id}`}
            value={report.status}
            onValueChange={(v) => patch.mutate({ status: v as AbuseStatus })}
            options={LATER_STATUSES}
            disabled={patch.isPending}
          />
        </div>
      )}
      {patch.error && <p className="text-destructive">{errorMessage(patch.error)}</p>}

      {report.replies.length > 0 && (
        <ul className="space-y-1 rounded-md bg-muted/50 p-2">
          {report.replies.map((r) => (
            <li key={r.id}>
              <span className="tabular text-muted-foreground">{formatDateTime(r.received_at, timeZone)}</span> {r.official ? "(official)" : "(auto-reply)"}: {r.summary}
            </li>
          ))}
        </ul>
      )}
      {report.sent_at && <ReportProof report={report} />}
      {report.sent_at && (
        <details>
          <summary className="cursor-pointer text-muted-foreground">Record a reply</summary>
          <form
            className="mt-2 grid gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              if (replyText.trim()) reply.mutate();
            }}
          >
            <FormField id={`${report.id}-reply-at`} label="Received at">
              <Input id={`${report.id}-reply-at`} type="datetime-local" step="1" value={replyAt} onChange={(e) => setReplyAt(e.target.value)} />
            </FormField>
            <FormField id={`${report.id}-reply`} label="What they replied">
              <Textarea id={`${report.id}-reply`} className={textareaClass} value={replyText} onChange={(e) => setReplyText(e.target.value)} />
            </FormField>
            <label className="flex items-center gap-2">
              <Checkbox checked={official} onCheckedChange={(v) => setOfficial(v === true)} />
              Official reply from the abuse desk (not an auto-reply)
            </label>
            {reply.error && <p className="text-destructive">{errorMessage(reply.error)}</p>}
            <Button type="submit" size="sm" variant="outline" disabled={!replyText.trim() || reply.isPending}>
              Save reply
            </Button>
          </form>
        </details>
      )}
      <MessageList items={report.warnings} tone="warning" />
    </li>
  );
}

/** Screenshots that prove the report, its ticket or a reply (Do #7: keep the ticket numbers). */
function ReportProof({ report }: { report: AbuseReport }) {
  const invalidate = useInvalidateCases();
  const timeZone = useDisplayTimeZone();
  const fileRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [urlShown, setUrlShown] = useState(report.recipient.startsWith("http") ? report.recipient : "");
  const [takenAt, setTakenAt] = useState(nowLocalInput());
  const [caption, setCaption] = useState("");
  const upload = useMutation<AbuseReport, ApiError, void>({
    mutationFn: () =>
      api.abuse.uploadScreenshot(report.id, file as File, { url_shown: urlShown, taken_at: fromLocalInput(takenAt) ?? "", caption }),
    onSuccess: () => {
      invalidate();
      setFile(null);
      setCaption("");
      if (fileRef.current) fileRef.current.value = "";
    },
  });
  const remove = useMutation<AbuseReport, ApiError, string>({
    mutationFn: (sha) => api.abuse.removeScreenshot(report.id, sha),
    onSuccess: invalidate,
  });
  return (
    <div className="space-y-2">
      {report.screenshots.length > 0 && (
        <ul className="grid gap-2 sm:grid-cols-2">
          {report.screenshots.map((shot) => (
            <li key={shot.sha256} className="overflow-hidden rounded-md border">
              <a href={api.abuse.screenshotUrl(report.id, shot.sha256)} target="_blank" rel="noreferrer noopener">
                <img
                  src={api.abuse.screenshotUrl(report.id, shot.sha256)}
                  alt={shot.caption || `Proof for ${report.id}`}
                  className="aspect-video w-full bg-muted object-cover object-top"
                  loading="lazy"
                />
              </a>
              <div className="space-y-0.5 p-2">
                <div className="flex items-start justify-between gap-1">
                  <span className="break-all text-muted-foreground">{shot.url_shown || "URL not recorded"}</span>
                  <Button
                    variant="ghost"
                    size="icon-sm"
                    aria-label={`Remove proof ${shot.sha256.slice(0, 10)}`}
                    disabled={remove.isPending}
                    onClick={() => remove.mutate(shot.sha256)}
                  >
                    <Trash2 aria-hidden />
                  </Button>
                </div>
                <p className="tabular text-muted-foreground">Shown time: {formatDateTime(shot.taken_at, timeZone)}</p>
                {shot.caption && <p>{shot.caption}</p>}
              </div>
            </li>
          ))}
        </ul>
      )}
      {remove.error && <p className="text-destructive">{errorMessage(remove.error)}</p>}
      <details>
        <summary className="cursor-pointer text-muted-foreground">Add a screenshot of the ticket or reply</summary>
        <form
          className="mt-2 grid gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (file) upload.mutate();
          }}
        >
          <FormField id={`${report.id}-proof-file`} label="Image (PNG, JPEG or WebP)" required>
            <Input
              id={`${report.id}-proof-file`}
              ref={fileRef}
              type="file"
              accept="image/png,image/jpeg,image/webp"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            />
          </FormField>
          <FormField id={`${report.id}-proof-url`} label="URL in the address bar (provider site or your mail client)">
            <Input id={`${report.id}-proof-url`} value={urlShown} onChange={(e) => setUrlShown(e.target.value)} placeholder="https://…" />
          </FormField>
          <FormField id={`${report.id}-proof-time`} label="Time shown on the screenshot">
            <Input id={`${report.id}-proof-time`} type="datetime-local" step="1" value={takenAt} onChange={(e) => setTakenAt(e.target.value)} />
          </FormField>
          <FormField id={`${report.id}-proof-caption`} label="Caption">
            <Input id={`${report.id}-proof-caption`} value={caption} onChange={(e) => setCaption(e.target.value)} />
          </FormField>
          {upload.error && <p className="text-destructive">{errorMessage(upload.error)}</p>}
          <Button type="submit" size="sm" variant="outline" disabled={!file || upload.isPending}>
            <Upload aria-hidden /> Upload proof
          </Button>
        </form>
      </details>
    </div>
  );
}
