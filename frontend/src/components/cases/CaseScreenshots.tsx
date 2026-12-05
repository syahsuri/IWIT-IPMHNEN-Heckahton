import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Trash2, Upload } from "lucide-react";
import { useRef, useState } from "react";

import { Notice, Section } from "@/components/cases/shared";
import { FormField } from "@/components/FormField";
import { OptionSelect } from "@/components/OptionSelect";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { queryKeys, useDisplayTimeZone, useInvalidateCases } from "@/hooks/queries";
import { formatBytes } from "@/lib/cases";
import { fromLocalInput } from "@/lib/datetime";
import { errorMessage } from "@/lib/errors";
import { formatDateTime } from "@/lib/format";
import { api, ApiError } from "@/services/api";
import type { Case } from "@/types/api";

export function CaseScreenshots({ caseData }: { caseData: Case }) {
  const client = useQueryClient();
  const invalidate = useInvalidateCases();
  const timeZone = useDisplayTimeZone();
  const fileRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [domain, setDomain] = useState(caseData.seed_domain);
  const [urlShown, setUrlShown] = useState("");
  const [takenAt, setTakenAt] = useState("");
  const [caption, setCaption] = useState("");
  const onDone = (updated: Case) => {
    client.setQueryData(queryKeys.case(caseData.id), updated);
    invalidate();
  };
  const upload = useMutation<Case, ApiError, void>({
    mutationFn: () =>
      api.cases.uploadScreenshot(caseData.id, file as File, {
        domain,
        url_shown: urlShown,
        taken_at: fromLocalInput(takenAt) ?? "",
        caption,
      }),
    onSuccess: (updated) => {
      onDone(updated);
      setFile(null);
      setUrlShown("");
      setTakenAt("");
      setCaption("");
      if (fileRef.current) fileRef.current.value = "";
    },
  });
  const remove = useMutation<Case, ApiError, string>({
    mutationFn: (sha) => api.cases.removeScreenshot(caseData.id, sha),
    onSuccess: onDone,
  });
  const domains = caseData.members.map((m) => ({ value: m.domain, label: m.domain }));

  return (
    <div className="grid gap-4 lg:grid-cols-3">
      <Section
        title="Add a screenshot"
        description="A full browser screenshot with the URL bar and the clock visible, taken before the submit time. Each image is used once; never reuse a picture."
      >
        <form
          className="grid gap-3"
          onSubmit={(e) => {
            e.preventDefault();
            if (file) upload.mutate();
          }}
        >
          <FormField id="shot-file" label="Image (PNG, JPEG or WebP)" required>
            <Input
              id="shot-file"
              ref={fileRef}
              type="file"
              accept="image/png,image/jpeg,image/webp"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            />
          </FormField>
          <FormField id="shot-domain" label="Domain shown">
            <OptionSelect id="shot-domain" value={domain} onValueChange={setDomain} options={domains} />
          </FormField>
          <FormField id="shot-url" label="URL in the address bar">
            <Input id="shot-url" value={urlShown} onChange={(e) => setUrlShown(e.target.value)} placeholder="https://…" />
          </FormField>
          <FormField id="shot-time" label="Time shown on the screenshot">
            <Input id="shot-time" type="datetime-local" step="1" value={takenAt} onChange={(e) => setTakenAt(e.target.value)} />
          </FormField>
          <FormField id="shot-caption" label="Caption">
            <Input id="shot-caption" value={caption} onChange={(e) => setCaption(e.target.value)} />
          </FormField>
          {upload.error && <p className="text-xs text-destructive">{errorMessage(upload.error)}</p>}
          <Button type="submit" size="sm" disabled={!file || upload.isPending}>
            <Upload aria-hidden /> Upload
          </Button>
        </form>
      </Section>

      <Section title="Screenshots" className="lg:col-span-2" description={`${caseData.screenshots.length} image(s). They go into the dossier in this order.`}>
        {remove.error && (
          <div className="mb-3">
            <Notice tone="error">{errorMessage(remove.error)}</Notice>
          </div>
        )}
        {caseData.screenshots.length === 0 ? (
          <p className="text-sm text-muted-foreground">No screenshots yet. The seed needs at least one.</p>
        ) : (
          <ul className="grid gap-3 sm:grid-cols-2">
            {caseData.screenshots.map((shot) => (
              <li key={shot.sha256} className="overflow-hidden rounded-lg border text-xs">
                <a href={api.cases.screenshotUrl(caseData.id, shot.sha256)} target="_blank" rel="noreferrer noopener">
                  <img
                    src={api.cases.screenshotUrl(caseData.id, shot.sha256)}
                    alt={shot.caption || `Screenshot of ${shot.domain}`}
                    className="aspect-video w-full bg-muted object-cover object-top"
                    loading="lazy"
                  />
                </a>
                <div className="space-y-0.5 p-2.5">
                  <div className="flex items-start justify-between gap-2">
                    <span className="font-mono font-medium break-all">{shot.domain || "—"}</span>
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      aria-label={`Remove screenshot ${shot.sha256.slice(0, 10)}`}
                      disabled={remove.isPending}
                      onClick={() => remove.mutate(shot.sha256)}
                    >
                      <Trash2 aria-hidden />
                    </Button>
                  </div>
                  <p className="break-all text-muted-foreground">{shot.url_shown || "URL not recorded"}</p>
                  <p className="text-muted-foreground">
                    Shown time: {shot.taken_at ? formatDateTime(shot.taken_at, timeZone) : "not recorded"} · {formatBytes(shot.size)}
                  </p>
                  {shot.caption && <p>{shot.caption}</p>}
                  <p className="font-mono text-[10px] text-muted-foreground">sha256 {shot.sha256.slice(0, 16)}…</p>
                </div>
              </li>
            ))}
          </ul>
        )}
      </Section>
    </div>
  );
}
