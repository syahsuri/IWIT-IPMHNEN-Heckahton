import { useMutation } from "@tanstack/react-query";
import { Bot, Check, ClipboardCopy, FileSearch, LoaderCircle, ScrollText, Search, ShieldCheck, Sparkles } from "lucide-react";
import { useId, useState } from "react";
import { useSearchParams } from "react-router";

import { AutoDiscovery } from "@/components/discovery/AutoDiscovery";
import { DISCOVERY_CATEGORIES, DiscoveryResults } from "@/components/discovery/DiscoveryResults";
import { FormField } from "@/components/FormField";
import { OptionSelect } from "@/components/OptionSelect";
import { PageHeader } from "@/components/PageHeader";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import { useAIStatus } from "@/hooks/queries";
import { errorMessage } from "@/lib/errors";
import { api, type ApiError } from "@/services/api";
import type { DiscoveryResult, QueriesResult } from "@/types/api";

const TABS = ["text", "certificates", "queries", "auto"] as const;
type Tab = (typeof TABS)[number];

export default function DiscoveryPage() {
  const [params, setParams] = useSearchParams();
  const tab: Tab = (TABS as readonly string[]).includes(params.get("tab") ?? "") ? (params.get("tab") as Tab) : "text";

  return (
    <>
      <PageHeader title="Discovery" description="Find candidate websites faster, by lawful means only" />

      <p className="mb-4 flex items-start gap-2 rounded-lg border bg-card px-4 py-3 text-sm text-muted-foreground">
        <ShieldCheck className="mt-0.5 size-4 shrink-0 text-primary" aria-hidden />
        <span>
          Collect from public sources: search results you open yourself, spam messages you received, news, official reports and
          public certificate logs. No scanning, no guessing paths, no logging in. Domain checks here cover the team's own records
          only; whether another team already claimed a URL is known only on the official platform.
        </span>
      </p>

      <Tabs value={tab} onValueChange={(value) => setParams(value === "text" ? {} : { tab: value }, { replace: true })}>
        <TabsList className="h-auto max-w-full flex-wrap justify-start">
          <TabsTrigger value="text">
            <ScrollText aria-hidden /> Paste text
          </TabsTrigger>
          <TabsTrigger value="certificates">
            <FileSearch aria-hidden /> Certificate logs
          </TabsTrigger>
          <TabsTrigger value="queries">
            <Search aria-hidden /> Search queries
          </TabsTrigger>
          <TabsTrigger value="auto">
            <Bot aria-hidden /> Auto-discovery
          </TabsTrigger>
        </TabsList>
        <TabsContent value="text" className="mt-4">
          <PasteText />
        </TabsContent>
        <TabsContent value="certificates" className="mt-4">
          <CertificateSearch />
        </TabsContent>
        <TabsContent value="queries" className="mt-4">
          <QueryIdeas />
        </TabsContent>
        <TabsContent value="auto" className="mt-4">
          <AutoDiscovery />
        </TabsContent>
      </Tabs>
    </>
  );
}

function PasteText() {
  const id = useId();
  const [text, setText] = useState("");
  const [keepPath, setKeepPath] = useState(false);
  const extract = useMutation<DiscoveryResult, ApiError, void>({ mutationFn: () => api.discovery.extract(text, keepPath) });

  return (
    <div className="space-y-4">
      <div className="rounded-xl border bg-card p-4 shadow-xs">
        <FormField
          id={`${id}-text`}
          label="Text to scan"
          hint="Paste a search-results page (Ctrl+A, Ctrl+C), a spam SMS/WhatsApp message, a social post or an article. Obfuscated links like slot88[.]com or slot88 (dot) com are recognized."
        >
          <Textarea
            id={`${id}-text`}
            rows={8}
            value={text}
            onChange={(e) => setText(e.target.value)}
            className="max-h-80 font-mono text-xs"
            placeholder="Paste anything that contains links or domain names…"
          />
        </FormField>
        <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Switch id={`${id}-path`} checked={keepPath} onCheckedChange={setKeepPath} />
            <Label htmlFor={`${id}-path`} className="text-sm font-normal">
              Keep URL paths (default: domain only)
            </Label>
          </div>
          <Button disabled={!text.trim() || extract.isPending} onClick={() => extract.mutate()}>
            {extract.isPending ? <LoaderCircle className="animate-spin" aria-hidden /> : <Search aria-hidden />} Extract URLs
          </Button>
        </div>
        {extract.isError && (
          <p role="alert" className="mt-2 text-sm text-destructive">
            {errorMessage(extract.error)}
          </p>
        )}
      </div>
      {extract.data && <DiscoveryResults result={extract.data} defaultSource="Pasted text" />}
    </div>
  );
}

function CertificateSearch() {
  const id = useId();
  const [keyword, setKeyword] = useState("");
  const [days, setDays] = useState("30");
  const search = useMutation<DiscoveryResult, ApiError, string>({ mutationFn: (kw) => api.discovery.ctSearch(kw, Number(days)) });
  const valid = /^[a-z0-9-]{4,40}$/i.test(keyword.trim());

  return (
    <div className="space-y-4">
      <div className="rounded-xl border bg-card p-4 shadow-xs">
        <p className="mb-3 text-sm text-muted-foreground">
          Every HTTPS site needs a certificate, and certificates are published in public Certificate Transparency logs. Searching
          them (via crt.sh) for a keyword reveals freshly created mirror domains, often before search engines know them.
        </p>
        <div className="grid gap-3 sm:grid-cols-[1fr_10rem_auto]">
          <FormField id={`${id}-kw`} label="Keyword" hint="One word, 4–40 letters/digits/hyphens: gacor, maxwin, slot88, pinjol…">
            <Input
              id={`${id}-kw`}
              value={keyword}
              onChange={(e) => setKeyword(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && valid && search.mutate(keyword.trim())}
            />
          </FormField>
          <FormField id={`${id}-days`} label="Issued within">
            <OptionSelect
              id={`${id}-days`}
              ariaLabel="Issued within"
              value={days}
              onValueChange={setDays}
              options={[
                { value: "7", label: "7 days" },
                { value: "30", label: "30 days" },
                { value: "90", label: "90 days" },
              ]}
            />
          </FormField>
          <div className="flex items-start pt-5">
            <Button disabled={!valid || search.isPending} onClick={() => search.mutate(keyword.trim())}>
              {search.isPending ? <LoaderCircle className="animate-spin" aria-hidden /> : <FileSearch aria-hidden />} Search logs
            </Button>
          </div>
        </div>
        {search.isPending && <p className="mt-2 text-xs text-muted-foreground">crt.sh can take up to a minute for common words…</p>}
        {search.isError && (
          <p role="alert" className="mt-2 text-sm text-destructive">
            {errorMessage(search.error)}
          </p>
        )}
      </div>
      {search.data && (
        <DiscoveryResults result={search.data} defaultSource={`Certificate Transparency (crt.sh): ${search.variables ?? ""}`} />
      )}
    </div>
  );
}

const ENGINES = [
  { name: "Google", url: (q: string) => `https://www.google.com/search?q=${encodeURIComponent(q)}` },
  { name: "Bing", url: (q: string) => `https://www.bing.com/search?q=${encodeURIComponent(q)}` },
  { name: "DuckDuckGo", url: (q: string) => `https://duckduckgo.com/?q=${encodeURIComponent(q)}` },
];

function QueryIdeas() {
  const id = useId();
  const { data: ai } = useAIStatus();
  const [category, setCategory] = useState("Judi Online");
  const [keywords, setKeywords] = useState("");
  const generate = useMutation<QueriesResult, ApiError, boolean>({
    mutationFn: (useAi) => api.discovery.queries({ category, keywords, count: 12, use_ai: useAi }),
  });

  return (
    <div className="space-y-4">
      <div className="rounded-xl border bg-card p-4 shadow-xs">
        <p className="mb-3 text-sm text-muted-foreground">
          Queries that tend to surface the sites themselves rather than news about them. Open them in a search engine, then copy the
          results page into <span className="font-medium text-foreground">Paste text</span> to extract the domains.
        </p>
        <div className="grid gap-3 sm:grid-cols-[14rem_1fr_auto]">
          <FormField id={`${id}-cat`} label="Category">
            <OptionSelect
              id={`${id}-cat`}
              ariaLabel="Category"
              value={category}
              onValueChange={setCategory}
              options={[...DISCOVERY_CATEGORIES.map((c) => ({ value: c, label: c })), { value: "", label: "Mixed" }]}
            />
          </FormField>
          <FormField id={`${id}-kw`} label="Extra keywords (optional)">
            <Input id={`${id}-kw`} value={keywords} onChange={(e) => setKeywords(e.target.value)} placeholder="e.g. a brand, a city, a payment method" />
          </FormField>
          <div className="flex items-start gap-2 pt-5">
            <Button
              disabled={generate.isPending || !ai?.configured}
              title={ai?.configured ? undefined : "Set IWIT_AI_API_KEY in backend/.env to enable the AI assistant"}
              onClick={() => generate.mutate(true)}
            >
              {generate.isPending && generate.variables ? <LoaderCircle className="animate-spin" aria-hidden /> : <Sparkles aria-hidden />}
              Generate with AI
            </Button>
            <Button variant="outline" disabled={generate.isPending} onClick={() => generate.mutate(false)}>
              Templates
            </Button>
          </div>
        </div>
        {generate.isError && (
          <p role="alert" className="mt-2 text-sm text-destructive">
            {errorMessage(generate.error)}
          </p>
        )}
      </div>

      {generate.data && (
        <div className="rounded-xl border bg-card shadow-xs">
          <p className="border-b px-4 py-2 text-xs text-muted-foreground">
            {generate.data.source === "ai" ? "Generated by the AI assistant" : "Built-in templates"}
            {generate.data.notice && ` — ${generate.data.notice}`}
          </p>
          <ul aria-label="Search queries" className="divide-y">
            {generate.data.queries.map((q) => (
              <li key={q.query} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-2.5">
                <div className="min-w-0 flex-1 basis-72">
                  <p className="font-mono text-[13px] break-words">{q.query}</p>
                  {q.note && <p className="text-xs text-muted-foreground">{q.note}</p>}
                </div>
                <CopyText text={q.query} />
                {ENGINES.map((engine) => (
                  <Button key={engine.name} asChild size="xs" variant="outline">
                    <a href={engine.url(q.query)} target="_blank" rel="noreferrer" aria-label={`Search ${engine.name} for ${q.query}`}>
                      {engine.name}
                    </a>
                  </Button>
                ))}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

function CopyText({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <Button
      size="xs"
      variant="ghost"
      aria-label={`Copy ${text}`}
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(text);
          setCopied(true);
          setTimeout(() => setCopied(false), 1500);
        } catch {
          /* clipboard unavailable */
        }
      }}
    >
      {copied ? <Check aria-hidden /> : <ClipboardCopy aria-hidden />}
      {copied ? "Copied" : "Copy"}
    </Button>
  );
}
