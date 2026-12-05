import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { candidateDetailFixture, mockFetch, pageOf, reply, shellRoutes, type MockRequest } from "@/test/fixtures";
import { renderApp } from "@/test/render";
import type { Case, CaseListItem, DossierVersion, SubmissionLog } from "@/types/api";

function caseFixture(overrides: Partial<Case> = {}): Case {
  return {
    id: "CASE-0001",
    seed_domain: "slot-gacor-x.com",
    category_claim: "judol",
    found_at: "2026-12-05T00:30:00+07:00",
    summary: "Situs slot online dengan deposit via bank.",
    members: [
      { domain: "slot-gacor-x.com", candidate_id: "CAN-000001", role: "seed", verified: true, note: "" },
      { domain: "mirror-x.com", candidate_id: null, role: "mirror", verified: false, note: "" },
    ],
    claims: [{ item_code: "AUTO_LIVE", evidence_ref: "screenshot:abc", quote: "", raw_sha256: "", ref_id: "", evidence_page: null, note: "" }],
    screenshots: [],
    status: "draft",
    notes: "",
    created_at: "2026-12-05T00:31:00+07:00",
    created_by: "Ani",
    updated_at: "2026-12-05T00:40:00+07:00",
    updated_by: "Ani",
    version: 3,
    readiness: { ready: false, missing: ["screenshots: at least one browser screenshot with the URL bar and time visible."], warnings: [] },
    ...overrides,
  };
}

const listItem: CaseListItem = {
  id: "CASE-0001",
  seed_domain: "slot-gacor-x.com",
  category_claim: "judol",
  status: "draft",
  members: 2,
  claims: ["AUTO_LIVE"],
  screenshots: 0,
  found_at: "2026-12-05T00:30:00+07:00",
  updated_at: "2026-12-05T00:40:00+07:00",
  updated_by: "Ani",
  readiness: { ready: false, missing: ["x"], warnings: [] },
};

const emptyLog: SubmissionLog = {
  entries: [],
  status: {
    new_submissions: 3,
    full_point_limit: 60,
    full_point_remaining: 57,
    last_new_at: null,
    next_new_allowed_at: null,
    cooldown_remaining_seconds: 0,
    max_updates_per_submission: 5,
  },
};

const dossier: DossierVersion = {
  id: "20261205T010000_abcdef123456",
  case_id: "CASE-0001",
  case_version: 3,
  seed_domain: "slot-gacor-x.com",
  generated_at: "2026-12-05T01:00:00+07:00",
  generated_by: "Ani",
  pdf_sha256: "a".repeat(64),
  claims_sha256: "b".repeat(64),
  size: 120_000,
  pages: 6,
  validation: { errors: [], warnings: [] },
};

const listRoutes = {
  ...shellRoutes,
  "GET /api/cases": [listItem],
  "GET /api/submission-log": emptyLog,
  "GET /api/cases/team-score": {
    total: 12,
    clusters: [{ case_id: "CASE-0001", seed_domain: "slot-gacor-x.com", status: "draft", cluster_points: 12, counted: 12, note: "" }],
    rules: { full_value_clusters: 4, later_multiplier: 0.5, full_point_submissions: 60 },
    disclaimer: "Estimate only.",
  },
  "GET /api/cases/profile": { team: "Developer Dadakan", contact: "", extra_tools: [] },
};

function detailRoutes(caseData: Case, extra: Record<string, unknown> = {}) {
  return {
    ...shellRoutes,
    "GET /api/cases/CASE-0001": caseData,
    "GET /api/cases/CASE-0001/history": [],
    "GET /api/cases/item-codes": [
      { code: "AUTO_LIVE", points: 1, cls: "AUTO", group: "aktif", basis: "Site is live.", allowed: true, milestone: false, needs_ref_id: false },
      { code: "ACT_TICKET", points: 2, cls: "SEMI", group: "tindakan", basis: "Abuse ticket.", allowed: true, milestone: true, needs_ref_id: true },
      { code: "DEEP_GIT", points: 5, cls: "DEEP", group: "deep", basis: "", allowed: false, milestone: false, needs_ref_id: false },
    ],
    "GET /api/cases/CASE-0001/score": {
      case_id: "CASE-0001",
      claimed: { lines: [{ code: "AUTO_LIVE", points: 1, cls: "AUTO", counted: 1, reason: "" }], raw_total: 1, before_cap: 1, total: 1, cap: 20, notes: [] },
      suggested: { codes: ["AUTO_LIVE", "PAY_BANK"], total: 3, estimate: { lines: [], raw_total: 3, before_cap: 3, total: 3, cap: 20, notes: [] } },
      evidence: { AUTO_LIVE: "live", PAY_BANK: "bank account found" },
      unsupported_claims: [],
      evidenced_unclaimed: [{ code: "PAY_BANK", why: "bank account found" }],
      notes: [],
      disclaimer: "Estimate only.",
    },
    "GET /api/cases/CASE-0001/dossiers": [dossier],
    "GET /api/submission-log": emptyLog,
    ...extra,
  };
}

describe("CasesPage", () => {
  it("lists cases with readiness, limits and the team estimate", async () => {
    mockFetch(listRoutes);
    renderApp("/cases");
    const link = await screen.findByRole("link", { name: "CASE-0001" });
    expect(link).toHaveAttribute("href", "/cases/CASE-0001");
    expect(screen.getByText("1 missing")).toBeInTheDocument();
    expect(await screen.findByText("3 / 60")).toBeInTheDocument();
    expect((await screen.findAllByText("12")).length).toBeGreaterThan(0);
    expect(screen.getByRole("link", { name: /Cases/ })).toBeInTheDocument();
  });

  it("creates a case from a seed and opens it", async () => {
    const user = userEvent.setup();
    const { calls } = mockFetch({
      ...listRoutes,
      ...detailRoutes(caseFixture()),
      "GET /api/cases": [listItem],
      "POST /api/cases": caseFixture(),
    });
    renderApp("/cases");
    await user.click(await screen.findByRole("button", { name: /New case/ }));
    await user.type(screen.getByLabelText(/Seed URL or domain/), "https://www.slot-gacor-x.com/promo");
    await user.click(screen.getByRole("button", { name: "Create case" }));
    expect(await screen.findByRole("heading", { name: "slot-gacor-x.com" })).toBeInTheDocument();
    const post = calls.find((c) => c.method === "POST" && c.path === "/api/cases");
    expect(post?.body).toMatchObject({ seed: "https://www.slot-gacor-x.com/promo", category_claim: "judol" });
  });

  it("shows the server's duplicate-seed error", async () => {
    const user = userEvent.setup();
    mockFetch({ ...listRoutes, "POST /api/cases": reply(409, { detail: "slot-gacor-x.com already has a case (CASE-0001).", code: "seed_has_case" }) });
    renderApp("/cases");
    await user.click(await screen.findByRole("button", { name: /New case/ }));
    await user.type(screen.getByLabelText(/Seed URL or domain/), "slot-gacor-x.com");
    await user.click(screen.getByRole("button", { name: "Create case" }));
    expect(await screen.findByText(/already has a case/)).toBeInTheDocument();
  });
});

describe("CaseDetailPage", () => {
  it("shows readiness and saves details with the edited version", async () => {
    const user = userEvent.setup();
    const { calls } = mockFetch({
      ...detailRoutes(caseFixture()),
      "PATCH /api/cases/CASE-0001": (r: MockRequest) => caseFixture({ summary: (r.body as { summary: string }).summary, version: 4 }),
    });
    renderApp("/cases/CASE-0001");
    expect(await screen.findByText(/at least one browser screenshot/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Mark ready" })).toBeDisabled();
    const summary = screen.getByLabelText("Summary");
    await user.clear(summary);
    await user.type(summary, "Slot site.");
    await user.click(screen.getByRole("button", { name: "Save details" }));
    await waitFor(() => expect(calls.some((c) => c.method === "PATCH")).toBe(true));
    const patch = calls.find((c) => c.method === "PATCH");
    expect(patch?.body).toMatchObject({ summary: "Slot site.", version: 3, category_claim: "judol" });
  });

  it("explains a version conflict", async () => {
    const user = userEvent.setup();
    mockFetch({
      ...detailRoutes(caseFixture()),
      "PATCH /api/cases/CASE-0001": reply(409, { detail: "The case changed since you opened it.", code: "version_conflict" }),
    });
    renderApp("/cases/CASE-0001");
    const summary = await screen.findByLabelText("Summary");
    await user.type(summary, " More.");
    await user.click(screen.getByRole("button", { name: "Save details" }));
    expect(await screen.findByText(/Reload the page to see the latest version/)).toBeInTheDocument();
  });

  it("adds an evidenced claim only when a person clicks it, then saves claims", async () => {
    const user = userEvent.setup();
    const { calls } = mockFetch({
      ...detailRoutes(caseFixture()),
      "PATCH /api/cases/CASE-0001": (r: MockRequest) => caseFixture({ claims: (r.body as { claims: Case["claims"] }).claims, version: 4 }),
    });
    renderApp("/cases/CASE-0001?tab=claims");
    expect(await screen.findByText("Evidenced but not claimed")).toBeInTheDocument();
    expect(calls.some((c) => c.method === "PATCH")).toBe(false);
    const row = screen.getByText("PAY_BANK", { selector: "span" }).closest("li") as HTMLElement;
    await user.click(within(row).getByRole("button", { name: "Add" }));
    await user.click(screen.getByRole("button", { name: "Save claims" }));
    await waitFor(() => expect(calls.some((c) => c.method === "PATCH")).toBe(true));
    const body = calls.find((c) => c.method === "PATCH")?.body as { claims: { item_code: string; evidence_ref: string }[]; version: number };
    expect(body.version).toBe(3);
    expect(body.claims.map((c) => c.item_code)).toEqual(["AUTO_LIVE", "PAY_BANK"]);
    expect(body.claims[1].evidence_ref).toBe("bank account found");
  });

  it("asks for a ticket number field on ACT_TICKET and never offers DEEP items", async () => {
    const user = userEvent.setup();
    mockFetch(
      detailRoutes(
        caseFixture({
          claims: [{ item_code: "ACT_TICKET", evidence_ref: "", quote: "", raw_sha256: "", ref_id: "", evidence_page: null, note: "" }],
        }),
      ),
    );
    renderApp("/cases/CASE-0001?tab=claims");
    expect(await screen.findByLabelText("Ticket / aduan number")).toBeInTheDocument();
    await user.click(screen.getByRole("combobox", { name: "Item code to add" }));
    expect(await screen.findByRole("option", { name: /AUTO_LIVE/ })).toBeInTheDocument();
    expect(screen.queryByRole("option", { name: /DEEP_GIT/ })).not.toBeInTheDocument();
  });

  it("finds a verbatim quote in the archived raw response", async () => {
    const user = userEvent.setup();
    const sha = "c".repeat(64);
    mockFetch({
      ...detailRoutes(caseFixture()),
      "GET /api/candidates/CAN-000001/intel": { site: { raw_sha256: sha }, ai: null },
      [`GET /api/raw/${sha}/search`]: [{ offset: 120, match: "Deposit", context: "Minimal Deposit 10rb via BCA" }],
    });
    renderApp("/cases/CASE-0001?tab=claims");
    await user.click(await screen.findByRole("button", { name: /Find a quote/ }));
    await user.click(await screen.findByRole("button", { name: "Raw of slot-gacor-x.com" }));
    await user.type(screen.getByLabelText("Word to find in the raw response"), "deposit");
    await user.click(screen.getByRole("button", { name: "Search" }));
    await user.click(await screen.findByRole("button", { name: "Use snippet" }));
    expect(screen.getByLabelText("Verbatim quote")).toHaveValue("Minimal Deposit 10rb via BCA");
    expect(screen.getByLabelText("Evidence reference")).toHaveValue("screenshot:abc");
  });

  it("generates a dossier and lists download links", async () => {
    const user = userEvent.setup();
    const { calls } = mockFetch({ ...detailRoutes(caseFixture()), "POST /api/cases/CASE-0001/dossier": dossier });
    renderApp("/cases/CASE-0001?tab=dossier");
    const pdf = await screen.findByRole("link", { name: /PDF/ });
    expect(pdf).toHaveAttribute("href", `/api/cases/CASE-0001/dossiers/${dossier.id}/pdf`);
    await user.click(screen.getByRole("button", { name: /Generate dossier/ }));
    expect(await screen.findByText(/6 page\(s\)/)).toBeInTheDocument();
    expect(calls.some((c) => c.method === "POST" && c.path === "/api/cases/CASE-0001/dossier")).toBe(true);
  });

  it("runs the pre-submit checklist", async () => {
    const user = userEvent.setup();
    mockFetch({
      ...detailRoutes(caseFixture()),
      "POST /api/cases/CASE-0001/presubmit": {
        case_id: "CASE-0001",
        checked_at: "2026-12-05T01:00:00+07:00",
        planned_submit_at: "2026-12-05T01:30:00+07:00",
        ok: false,
        errors: 1,
        warnings: 0,
        items: [
          { id: "C1", label: "Seed live", status: "pass", detail: "" },
          { id: "C4", label: "Netra AI used", status: "fail", detail: "No Netra AI call logged." },
        ],
        reminder: "Submit di platform resmi dilakukan manusia.",
      },
    });
    renderApp("/cases/CASE-0001?tab=dossier");
    await user.click(await screen.findByRole("button", { name: "Run checklist" }));
    expect(await screen.findByText("1 blocking problem(s)")).toBeInTheDocument();
    expect(screen.getByText("No Netra AI call logged.")).toBeInTheDocument();
  });

  it("records a submission and offers the cooldown override only after the server refuses", async () => {
    const user = userEvent.setup();
    let attempts = 0;
    const { calls } = mockFetch({
      ...detailRoutes(caseFixture({ status: "ready" })),
      "POST /api/submission-log": () => {
        attempts += 1;
        return attempts === 1
          ? reply(422, { detail: "Cooldown: the next new submission is allowed at 01:05.", code: "cooldown_active" })
          : { id: "e1", kind: "new", warnings: [] };
      },
    });
    renderApp("/cases/CASE-0001?tab=log");
    expect(screen.queryByText(/record it despite the cooldown/)).not.toBeInTheDocument();
    await user.click(await screen.findByRole("button", { name: "Record submission" }));
    expect(await screen.findByText(/Cooldown: the next new submission/)).toBeInTheDocument();
    await user.click(screen.getByRole("checkbox", { name: /record it despite the cooldown/ }));
    await user.click(screen.getByRole("button", { name: "Record submission" }));
    await waitFor(() => expect(attempts).toBe(2));
    const last = calls.filter((c) => c.method === "POST" && c.path === "/api/submission-log").at(-1);
    expect(last?.body).toMatchObject({ case_id: "CASE-0001", dossier_version_id: dossier.id, override_cooldown: true, kind: null });
  });

  it("hides delete for a submitted case", async () => {
    mockFetch(detailRoutes(caseFixture({ status: "submitted" })));
    renderApp("/cases/CASE-0001");
    expect(await screen.findByRole("heading", { name: "slot-gacor-x.com" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Delete/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Mark ready" })).not.toBeInTheDocument();
  });
});

describe("Abuse reports tab", () => {
  const report = {
    id: "ABR-0001",
    case_id: "CASE-0001",
    seed_domain: "slot-gacor-x.com",
    kind: "cdn",
    provider: "Cloudflare",
    channel: "form",
    recipient: "https://abuse.cloudflare.com/",
    subject: "Abuse report",
    body: "text",
    status: "sent",
    sent_at: "2026-12-04T20:00:00+07:00",
    sent_by: "Ani",
    ticket_number: "",
    ticket_recorded_at: null,
    replies: [],
    screenshots: [] as unknown[],
    note: "",
    created_at: "2026-12-04T19:50:00+07:00",
    created_by: "Ani",
    updated_at: "2026-12-04T20:00:00+07:00",
    updated_by: "Ani",
    warnings: ["No ticket number yet: ACT_TICKET / ACT_ADUAN need the exact number from the provider."],
  };
  const abuseRoutes = {
    "GET /api/cases/CASE-0001/abuse/targets": [
      { kind: "cdn", provider: "Cloudflare", channel: "form", recipient: "https://abuse.cloudflare.com/", hint: "", domains: ["slot-gacor-x.com"], why: "headers" },
      { kind: "komdigi", provider: "Komdigi", channel: "portal", recipient: "https://aduankonten.id", hint: "", domains: ["slot-gacor-x.com"], why: "always" },
    ],
    "GET /api/cases/CASE-0001/abuse": { reports: [report], first_submission_at: null },
  };

  it("drafts a report and records it as sent only with a real time", async () => {
    const user = userEvent.setup();
    const { calls } = mockFetch({
      ...detailRoutes(caseFixture(), abuseRoutes),
      "POST /api/cases/CASE-0001/abuse/draft": {
        kind: "komdigi", provider: "Komdigi", recipient: "https://aduankonten.id", language: "id",
        subject: "Laporan judi online: slot-gacor-x.com", body: "Yth. tim Komdigi,", reminder: "Review and send it yourself.",
      },
      "POST /api/cases/CASE-0001/abuse": { ...report, id: "ABR-0002", kind: "komdigi", provider: "Komdigi" },
    });
    renderApp("/cases/CASE-0001?tab=abuse");
    const komdigi = (await screen.findByText("Komdigi", { selector: "span" })).closest("li") as HTMLElement;
    await user.click(within(komdigi).getByRole("button", { name: /Draft/ }));
    expect(await screen.findByDisplayValue("Laporan judi online: slot-gacor-x.com")).toBeInTheDocument();
    await user.click(screen.getByRole("checkbox", { name: /I already sent it/ }));
    await user.click(screen.getByRole("button", { name: "Record as sent" }));
    await waitFor(() => expect(calls.some((c) => c.method === "POST" && c.path === "/api/cases/CASE-0001/abuse")).toBe(true));
    const body = calls.find((c) => c.method === "POST" && c.path === "/api/cases/CASE-0001/abuse")?.body as { kind: string; sent_at: string | null };
    expect(body.kind).toBe("komdigi");
    expect(body.sent_at).toMatch(/^\d{4}-\d{2}-\d{2}T/);
  });

  it("records the ticket number exactly and shows a refusal", async () => {
    const user = userEvent.setup();
    const { calls } = mockFetch({
      ...detailRoutes(caseFixture(), abuseRoutes),
      "PATCH /api/abuse/ABR-0001": reply(409, { detail: "The ticket number is already recorded and cannot be changed.", code: "ticket_locked" }),
    });
    renderApp("/cases/CASE-0001?tab=abuse");
    expect(await screen.findByText(/No ticket number yet/)).toBeInTheDocument();
    await user.type(screen.getByLabelText("Ticket number for ABR-0001"), "CF-ABUSE-778812");
    await user.click(screen.getByRole("button", { name: "Save ticket" }));
    expect(await screen.findByText(/cannot be changed/)).toBeInTheDocument();
    expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({ ticket_number: "CF-ABUSE-778812" });
  });

  it("uploads a ticket screenshot with its shown URL and time", async () => {
    const user = userEvent.setup();
    const shot = {
      sha256: "f".repeat(64), file: "screenshots/f.png", filename: "t.png", content_type: "image/png", size: 4,
      url_shown: "https://hpanel.hostinger.com/t", taken_at: "2026-12-04T20:05:00+07:00", caption: "", uploaded_at: "2026-12-04T20:06:00+07:00", uploaded_by: "Ani",
    };
    const { calls } = mockFetch({
      ...detailRoutes(caseFixture(), abuseRoutes),
      "POST /api/abuse/ABR-0001/screenshots": {
        ...report, screenshots: [shot], warnings: ["Screenshot ffffffffff…: the screenshot shows hpanel.hostinger.com (L3)"],
      },
    });
    renderApp("/cases/CASE-0001?tab=abuse");
    await user.click(await screen.findByText("Add a screenshot of the ticket or reply"));
    expect(screen.getByLabelText(/URL in the address bar/)).toHaveValue("https://abuse.cloudflare.com/");
    await userEvent.upload(screen.getByLabelText(/Image \(PNG, JPEG or WebP\)/), new File([new Uint8Array([137, 80, 78, 71])], "t.png", { type: "image/png" }));
    await user.click(screen.getByRole("button", { name: /Upload proof/ }));
    await waitFor(() => {
      const upload = calls.find((c) => c.method === "POST" && c.path === "/api/abuse/ABR-0001/screenshots");
      expect(upload?.body).toBeInstanceOf(FormData);
      const form = upload?.body as FormData;
      expect(form.get("url_shown")).toBe("https://abuse.cloudflare.com/");
      expect(String(form.get("taken_at"))).toMatch(/^\d{4}-\d{2}-\d{2}T/);
    });
  });

  it("shows ticket screenshots and their warnings", async () => {
    const shot = {
      sha256: "a".repeat(64), file: "screenshots/a.png", filename: "t.png", content_type: "image/png", size: 4,
      url_shown: "https://abuse.cloudflare.com/ticket", taken_at: "2026-12-04T20:05:00+07:00", caption: "ticket page", uploaded_at: "2026-12-04T20:06:00+07:00", uploaded_by: "Ani",
    };
    mockFetch(
      detailRoutes(caseFixture(), {
        ...abuseRoutes,
        "GET /api/cases/CASE-0001/abuse": {
          reports: [{ ...report, ticket_number: "CF-1", screenshots: [shot], warnings: ["Cloudflare is not the CDN in the response headers (L3)"] }],
          first_submission_at: null,
        },
      }),
    );
    renderApp("/cases/CASE-0001?tab=abuse");
    expect(await screen.findByRole("img", { name: "ticket page" })).toHaveAttribute("src", `/api/abuse/ABR-0001/screenshots/${"a".repeat(64)}`);
    expect(screen.getByText(/not the CDN in the response headers/)).toBeInTheDocument();
  });

  it("offers recorded tickets in the claims editor", async () => {
    const user = userEvent.setup();
    mockFetch(
      detailRoutes(
        caseFixture({ claims: [{ item_code: "ACT_TICKET", evidence_ref: "", quote: "", raw_sha256: "", ref_id: "", evidence_page: null, note: "" }] }),
        { "GET /api/cases/CASE-0001/abuse": { reports: [{ ...report, ticket_number: "CF-ABUSE-778812" }], first_submission_at: null } },
      ),
    );
    renderApp("/cases/CASE-0001?tab=claims");
    await user.click(await screen.findByRole("button", { name: /Use CF-ABUSE-778812/ }));
    expect(screen.getByLabelText("Ticket / aduan number")).toHaveValue("CF-ABUSE-778812");
  });
});

describe("Effect tab", () => {
  const check = {
    id: "c1", case_id: "CASE-0001", seed_domain: "slot-gacor-x.com", checked_at: "2026-12-06T10:00:00+07:00", checked_by: "Ani",
    outcome: "nxdomain", site_status: "Down", http_status: null, final_url: "", note: "not resolved / not public", raw_sha256: "",
    dns: { status: "NXDOMAIN", a: [] }, indonesian_network: false, remark: "",
  };
  const effects = {
    case_id: "CASE-0001", seed_domain: "slot-gacor-x.com", submitted_at: "2026-12-05T01:00:00+07:00",
    baseline: { site_status: "Live", http_status: 200, checked_at: "2026-12-05T00:40:00+07:00", block_page: false, final_url: "https://slot-gacor-x.com/" },
    first_action_at: "2026-12-05T02:00:00+07:00", checks: [] as unknown[], effects: {}, missing: ["No re-check yet."], reminder: "Effects are suggestions.",
  };

  it("re-checks the seed and shows the suggested effect", async () => {
    const user = userEvent.setup();
    const after = { ...effects, checks: [check], effects: { ACT_NXDOMAIN: "NXDOMAIN at 2026-12-06 10:00 (public DoH)" }, missing: [] };
    let rechecked = false;
    const { calls } = mockFetch({
      ...detailRoutes(caseFixture({ status: "submitted" }), { "GET /api/cases/CASE-0001/effects": () => (rechecked ? after : effects) }),
      "POST /api/cases/CASE-0001/effects/recheck": () => {
        rechecked = true;
        return after;
      },
    });
    renderApp("/cases/CASE-0001?tab=effects");
    expect(await screen.findByText("No re-check yet.")).toBeInTheDocument();
    await user.click(screen.getByRole("checkbox", { name: /Indonesian connection/ }));
    await user.type(screen.getByLabelText("Network / remark"), "IndiHome");
    await user.click(screen.getByRole("button", { name: /Re-check/ }));
    expect(await screen.findByText(/NXDOMAIN at 2026-12-06 10:00/)).toBeInTheDocument();
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({ indonesian_network: true, remark: "IndiHome" });
  });

  it("re-checks every submitted case from the cases page", async () => {
    const user = userEvent.setup();
    const { calls } = mockFetch({ ...listRoutes, "POST /api/effects/recheck-submitted": { checked: 2, checks: [] } });
    renderApp("/cases");
    await user.click(await screen.findByRole("button", { name: /Re-check submitted cases/ }));
    expect(await screen.findByText(/2 case\(s\) re-checked/)).toBeInTheDocument();
    expect(calls.find((c) => c.path === "/api/effects/recheck-submitted")?.body).toEqual({ indonesian_network: false, remark: "" });
  });
});

describe("Create case from a candidate", () => {
  it("starts a case from the candidate page", async () => {
    const user = userEvent.setup();
    mockFetch({
      ...shellRoutes,
      ...detailRoutes(caseFixture()),
      "GET /api/candidates/CAN-000001": candidateDetailFixture(),
      "GET /api/candidates/facets": { categories: [], researchers: [], discovery_sources: [] },
      "GET /api/activity": pageOf([]),
      "GET /api/candidates/CAN-000001/intel": { site: null, ai: null },
      "POST /api/cases/from-candidate/CAN-000001": caseFixture(),
    });
    renderApp("/candidates/CAN-000001");
    await user.click(await screen.findByRole("button", { name: /Create case/ }));
    expect(await screen.findByRole("heading", { name: "slot-gacor-x.com" })).toBeInTheDocument();
  });
});
