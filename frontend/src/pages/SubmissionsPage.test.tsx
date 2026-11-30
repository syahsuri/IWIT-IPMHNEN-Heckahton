import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import {
  candidateFixture,
  mockFetch,
  pageOf,
  reply,
  scoreFixture,
  shellRoutes,
  submissionFixture,
  type MockRequest,
} from "@/test/fixtures";
import { renderApp } from "@/test/render";

const pending = submissionFixture();
const valid = submissionFixture({
  id: "SUB-000002",
  candidate_id: "",
  submitted_url: "slot-gacor.id",
  normalized_url: "slot-gacor.id",
  submitted_by: "Budi",
  submitted_at: "2026-11-23T07:59:30+07:00",
  official_status: "Valid",
  status_updated_at: "2026-11-23T08:00:00+07:00",
});
const ready = candidateFixture({
  id: "CAN-000007",
  original_url: "https://www.Siap-Kirim.id/promo?ref=x",
  normalized_url: "siap-kirim.id/promo",
  domain: "siap-kirim.id",
  internal_status: "Ready to Submit",
  priority: "High",
  evidence_quality: "Strong",
});

const urlCheck = {
  original: "https://www.TokoBudi.id/",
  valid: true,
  normalized: "tokobudi.id",
  domain: "tokobudi.id",
  error_code: null,
  error_message: null,
  is_internal_duplicate: true,
  candidate_matches: [
    {
      id: "CAN-000001",
      original_url: "tokobudi.id",
      normalized_url: "tokobudi.id",
      category: "Gambling",
      researcher: "Ani",
      internal_status: "Ready to Submit",
      submission_status: "Not Submitted",
      created_at: "2026-11-20T09:00:00+07:00",
    },
  ],
  submission_matches: [],
  scope: "internal",
  note: "Internal check only.",
};

function setup(routes: Record<string, unknown> = {}, route = "/submissions") {
  const mock = mockFetch({
    ...shellRoutes,
    "GET /api/submissions": pageOf([pending, valid]),
    "GET /api/submissions/score": scoreFixture(),
    "GET /api/candidates": pageOf([ready]),
    "POST /api/urls/check": urlCheck,
    ...routes,
  });
  renderApp(route);
  return mock;
}

const lastCall = (calls: MockRequest[], method: string, path: string) =>
  calls.filter((c) => c.method === method && c.path === path).at(-1);

describe("SubmissionsPage", () => {
  it("reminds that submissions happen on the official form", async () => {
    setup();
    expect(await screen.findByText(/submit through the official competition form first/i)).toBeInTheDocument();
  });

  it("summarizes the score with the final-point submission time", async () => {
    setup();
    const score = await screen.findByRole("region", { name: "Score" });
    expect(within(score).getByText("2")).toBeInTheDocument();
    expect(within(score).getByText("slot-gacor.id")).toBeInTheDocument();
    expect(within(score).getByText(/14:05:09/)).toBeInTheDocument();
    expect(within(score).getByText(/not the review time/i)).toBeInTheDocument();
  });

  it("lists submissions with official statuses", async () => {
    setup();
    const table = await screen.findByRole("table", { name: "Submissions" });
    expect(await within(table).findByText("slot-gacor.id")).toBeInTheDocument();
    expect(within(table).getByRole("link", { name: "CAN-000001" })).toHaveAttribute("href", "/candidates/CAN-000001");
    expect(within(table).getByText(/10:15:42/)).toBeInTheDocument();
  });

  it("filters by official status", async () => {
    const { calls } = setup();
    await screen.findByRole("table", { name: "Submissions" });
    await userEvent.click(within(screen.getByRole("group", { name: "Submission filters" })).getByRole("button", { name: /^Official status/ }));
    await userEvent.click(await screen.findByRole("checkbox", { name: "Rejected" }));
    await waitFor(() => expect(lastCall(calls, "GET", "/api/submissions")?.query.getAll("official_status")).toEqual(["Rejected"]));
  });

  it("records a submission, linked to the matching candidate", async () => {
    const { calls } = setup({ "POST /api/submissions": reply(201, submissionFixture({ id: "SUB-000009" })) });
    await userEvent.click(await screen.findByRole("button", { name: "Record submission" }));
    const dialog = await screen.findByRole("dialog", { name: "Record submission" });
    await userEvent.type(within(dialog).getByLabelText("Submitted URL"), "https://www.TokoBudi.id/");
    expect(await within(dialog).findByText(/will link to/i)).toHaveTextContent("CAN-000001");
    await userEvent.click(within(dialog).getByRole("combobox", { name: "Submitted by" }));
    await userEvent.click(await screen.findByRole("option", { name: "Ani" }));
    expect(within(dialog).getByLabelText("Submitted at")).not.toHaveValue("");
    await userEvent.click(within(dialog).getByRole("button", { name: "Save submission" }));
    await waitFor(() => expect(lastCall(calls, "POST", "/api/submissions")).toBeDefined());
    const body = lastCall(calls, "POST", "/api/submissions")!.body as Record<string, string>;
    expect(body).toMatchObject({ submitted_url: "https://www.TokoBudi.id/", submitted_by: "Ani", official_status: "Pending" });
    expect(new Date(body.submitted_at).toISOString()).toBe(body.submitted_at);
  });

  it("offers to record anyway when the URL was already submitted", async () => {
    const posts: MockRequest[] = [];
    setup({
      "POST /api/submissions": (req: MockRequest) => {
        posts.push(req);
        return req.query.get("allow_duplicate") === "true"
          ? reply(201, submissionFixture({ id: "SUB-000010" }))
          : reply(409, {
              detail: "'tokobudi.id' was already submitted by the team (SUB-000001, Pending).",
              code: "already_submitted",
              matches: [pending],
            });
      },
    });
    await userEvent.click(await screen.findByRole("button", { name: "Record submission" }));
    const dialog = await screen.findByRole("dialog", { name: "Record submission" });
    await userEvent.type(within(dialog).getByLabelText("Submitted URL"), "tokobudi.id");
    await userEvent.click(within(dialog).getByRole("combobox", { name: "Submitted by" }));
    await userEvent.click(await screen.findByRole("option", { name: "Ani" }));
    await userEvent.click(within(dialog).getByRole("button", { name: "Save submission" }));
    expect(await within(dialog).findByText(/already submitted by the team/i)).toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole("button", { name: "Record anyway" }));
    await waitFor(() => expect(posts).toHaveLength(2));
    expect(posts[1].query.get("allow_duplicate")).toBe("true");
  });

  it("updates the official status inline", async () => {
    const { calls } = setup({ "PATCH /api/submissions/SUB-000001/status": submissionFixture({ official_status: "Valid" }) });
    await screen.findByRole("table", { name: "Submissions" });
    await userEvent.click(await screen.findByRole("combobox", { name: "Official status for tokobudi.id (SUB-000001)" }));
    await userEvent.click(await screen.findByRole("option", { name: "Valid" }));
    await waitFor(() => expect(lastCall(calls, "PATCH", "/api/submissions/SUB-000001/status")?.body).toEqual({ official_status: "Valid" }));
  });

  it("asks for a reason when marking Rejected", async () => {
    const { calls } = setup({ "PATCH /api/submissions/SUB-000001/status": submissionFixture({ official_status: "Rejected" }) });
    await userEvent.click(await screen.findByRole("combobox", { name: "Official status for tokobudi.id (SUB-000001)" }));
    await userEvent.click(await screen.findByRole("option", { name: "Rejected" }));
    const dialog = await screen.findByRole("dialog", { name: "Record official decision" });
    await userEvent.type(within(dialog).getByLabelText("Rejection reason"), "Outside competition scope");
    await userEvent.click(within(dialog).getByRole("button", { name: "Save decision" }));
    await waitFor(() =>
      expect(lastCall(calls, "PATCH", "/api/submissions/SUB-000001/status")?.body).toMatchObject({
        official_status: "Rejected",
        rejection_reason: "Outside competition scope",
      }),
    );
  });

  it("deletes a submission after confirmation", async () => {
    const { calls } = setup({ "DELETE /api/submissions/SUB-000002": reply(204) });
    await userEvent.click(await screen.findByRole("button", { name: "Delete submission SUB-000002" }));
    await userEvent.click(within(await screen.findByRole("alertdialog")).getByRole("button", { name: "Delete submission" }));
    await waitFor(() => expect(lastCall(calls, "DELETE", "/api/submissions/SUB-000002")).toBeDefined());
  });

  it("edits a submission and sends only changes", async () => {
    const { calls } = setup({ "PATCH /api/submissions/SUB-000002": valid });
    await userEvent.click(await screen.findByRole("button", { name: "Edit submission SUB-000002" }));
    const dialog = await screen.findByRole("dialog", { name: "Edit submission" });
    await userEvent.type(within(dialog).getByLabelText("Official notes"), "Confirmed by email");
    await userEvent.click(within(dialog).getByRole("button", { name: "Save submission" }));
    await waitFor(() => expect(lastCall(calls, "PATCH", "/api/submissions/SUB-000002")?.body).toEqual({ official_notes: "Confirmed by email" }));
  });

  it("sends the loaded version when editing so stale edits are refused", async () => {
    const { calls } = setup({ "PATCH /api/submissions/SUB-000002": valid });
    await userEvent.click(await screen.findByRole("button", { name: "Edit submission SUB-000002" }));
    const dialog = await screen.findByRole("dialog", { name: "Edit submission" });
    await userEvent.type(within(dialog).getByLabelText("Official notes"), "x");
    await userEvent.click(within(dialog).getByRole("button", { name: "Save submission" }));
    await waitFor(() => expect(lastCall(calls, "PATCH", "/api/submissions/SUB-000002")).toBeDefined());
    const headers = new Headers(lastCall(calls, "PATCH", "/api/submissions/SUB-000002")!.init?.headers);
    expect(headers.get("X-Expected-Updated-At")).toBe(valid.updated_at);
  });

  describe("ready-to-submit queue", () => {
    it("lists candidates marked Ready and not yet submitted", async () => {
      const { calls } = setup();
      await userEvent.click(await screen.findByRole("tab", { name: /Ready to submit/ }));
      expect(await screen.findByText("siap-kirim.id/promo")).toBeInTheDocument();
      const query = lastCall(calls, "GET", "/api/candidates")!.query;
      expect(query.getAll("internal_status")).toEqual(["Ready to Submit"]);
      expect(query.getAll("submission_status")).toEqual(["Not Submitted"]);
      expect(query.get("sort")).toBe("priority");
    });

    it("copies the normalized URL for the official form", async () => {
      const writeText = vi.fn().mockResolvedValue(undefined);
      Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
      setup();
      await userEvent.click(await screen.findByRole("tab", { name: /Ready to submit/ }));
      await userEvent.click(await screen.findByRole("button", { name: "Copy siap-kirim.id/promo" }));
      expect(writeText).toHaveBeenCalledWith("siap-kirim.id/promo");
    });

    it("records a submission linked to the queued candidate", async () => {
      const { calls } = setup({ "POST /api/submissions": reply(201, submissionFixture({ id: "SUB-000011" })) });
      await userEvent.click(await screen.findByRole("tab", { name: /Ready to submit/ }));
      await userEvent.click(await screen.findByRole("button", { name: "Record submission for siap-kirim.id/promo" }));
      const dialog = await screen.findByRole("dialog", { name: "Record submission" });
      expect(within(dialog).getByLabelText("Submitted URL")).toHaveValue("siap-kirim.id/promo");
      expect(within(dialog).getByText(/linked to/i)).toHaveTextContent("CAN-000007");
      await userEvent.click(within(dialog).getByRole("combobox", { name: "Submitted by" }));
      await userEvent.click(await screen.findByRole("option", { name: "Budi" }));
      await userEvent.click(within(dialog).getByRole("button", { name: "Save submission" }));
      await waitFor(() =>
        expect(lastCall(calls, "POST", "/api/submissions")?.body).toMatchObject({
          candidate_id: "CAN-000007",
          submitted_url: "siap-kirim.id/promo",
          submitted_by: "Budi",
        }),
      );
    });
  });

  it("shows the scoring chronology with the final point marked", async () => {
    setup({}, "/submissions?tab=chronology");
    const table = await screen.findByRole("table", { name: "Scoring chronology" });
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows).toHaveLength(4);
    expect(rows[2]).toHaveTextContent("slot-gacor.id");
    expect(within(rows[2]).getByText("Final point")).toBeInTheDocument();
    expect(rows[3]).toHaveTextContent("2");
  });
});
