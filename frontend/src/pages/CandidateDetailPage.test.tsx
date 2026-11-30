import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import {
  candidateDetailFixture,
  evidenceFixture,
  mockFetch,
  pageOf,
  reply,
  shellRoutes,
  submissionFixture,
  type MockRequest,
} from "@/test/fixtures";
import { renderApp } from "@/test/render";

const detail = candidateDetailFixture({
  submissions: [submissionFixture()],
  submission_status: "Pending",
  submission_timestamp: "2026-11-22T10:15:42+07:00",
  duplicate: { is_duplicate: true, group_size: 2, first_record_id: "CAN-000001", is_first: true },
  duplicate_records: [
    {
      id: "CAN-000004",
      original_url: "tokobudi.id",
      normalized_url: "tokobudi.id",
      category: "Gambling",
      researcher: "Budi",
      internal_status: "New",
      submission_status: "Not Submitted",
      created_at: "2026-11-23T09:00:00+07:00",
    },
  ],
});

const activity = pageOf([
  {
    id: "LOG-000001",
    timestamp: "2026-11-20T09:00:00+07:00",
    actor: "Ani",
    action: "candidate.created",
    entity_type: "candidate",
    entity_id: "CAN-000001",
    details: "tokobudi.id",
  },
]);

function setup(routes: Record<string, unknown> = {}, id = "CAN-000001") {
  const mock = mockFetch({
    ...shellRoutes,
    "GET /api/candidates/CAN-000001": detail,
    "GET /api/candidates/facets": { categories: ["Gambling"], researchers: ["Ani"], discovery_sources: [] },
    "GET /api/activity": activity,
    "GET /api/candidates": pageOf([]),
    ...routes,
  });
  renderApp(`/candidates/${id}`);
  return mock;
}

describe("CandidateDetailPage", () => {
  it("shows the investigation record without linking to the suspect site", async () => {
    setup();
    expect(await screen.findByRole("heading", { level: 1, name: "tokobudi.id" })).toBeInTheDocument();
    expect(screen.getByText("https://www.TokoBudi.id/?ref=ig")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /TokoBudi\.id\/\?ref=ig/ })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "CAN-000004" })).toHaveAttribute("href", "/candidates/CAN-000004");
    const official = screen.getByRole("region", { name: "Official status" });
    expect(within(official).getByText("SUB-000001")).toBeInTheDocument();
    expect(within(official).getAllByText(/10:15:42/).length).toBeGreaterThan(0);
    expect(await within(screen.getByRole("region", { name: "Activity" })).findByText("candidate.created")).toBeInTheDocument();
  });

  it("lists evidence with a safe external source link", async () => {
    setup();
    const evidence = await screen.findByRole("region", { name: /^Evidence/ });
    expect(within(evidence).getByText(/illegal betting operator/)).toBeInTheDocument();
    const link = within(evidence).getByRole("link", { name: /news\.example\.id/ });
    expect(link).toHaveAttribute("rel", expect.stringContaining("noreferrer"));
    expect(link).toHaveAttribute("target", "_blank");
  });

  it("adds evidence", async () => {
    const { calls } = setup({ "POST /api/candidates/CAN-000001/evidence": reply(201, evidenceFixture({ id: "EVD-000002" })) });
    await userEvent.click(await screen.findByRole("button", { name: "Add evidence" }));
    const dialog = await screen.findByRole("dialog", { name: "Add evidence" });
    await userEvent.type(within(dialog).getByLabelText("Description"), "Deposit page offers slot games");
    await userEvent.type(within(dialog).getByLabelText("Source URL"), "https://berita.example.id/a");
    await userEvent.click(within(dialog).getByRole("button", { name: "Save evidence" }));
    await waitFor(() => {
      const post = calls.find((c) => c.method === "POST" && c.path === "/api/candidates/CAN-000001/evidence");
      expect(post?.body).toMatchObject({ description: "Deposit page offers slot games", source_url: "https://berita.example.id/a" });
    });
  });

  it("uploads a screenshot for an evidence item", async () => {
    const { calls } = setup({
      "POST /api/evidence/EVD-000001/file": evidenceFixture({ file_reference: "evidence_files/EVD-000001/20261121_shot.png" }),
    });
    const input = await screen.findByLabelText("Attach file for EVD-000001");
    await userEvent.upload(input, new File([new Uint8Array([137, 80, 78, 71])], "shot.png", { type: "image/png" }));
    await waitFor(() => {
      const upload = calls.find((c) => c.method === "POST" && c.path === "/api/evidence/EVD-000001/file");
      expect(upload?.body).toBeInstanceOf(FormData);
    });
  });

  it("shows the attached file", async () => {
    setup({
      "GET /api/candidates/CAN-000001": candidateDetailFixture({
        evidence: [evidenceFixture({ file_reference: "evidence_files/EVD-000001/20261121_shot.png" })],
      }),
    });
    expect(await screen.findByRole("img", { name: "Evidence EVD-000001" })).toHaveAttribute("src", "/api/evidence/EVD-000001/file");
  });

  it("explains the evidence gate when approving", async () => {
    setup({
      "GET /api/candidates/CAN-000001": candidateDetailFixture({ evidence: [] }),
      "PATCH /api/candidates/CAN-000001": reply(422, {
        detail: "A candidate can only be marked 'Approved' after evidence is documented.",
        code: "evidence_required",
      }),
    });
    await userEvent.click(await screen.findByRole("combobox", { name: "Review status" }));
    await userEvent.click(await screen.findByRole("option", { name: "Approved" }));
    expect(await screen.findByText(/after evidence is documented/)).toBeInTheDocument();
  });

  it("refuses to delete a candidate that has official submissions", async () => {
    setup({
      "DELETE /api/candidates/CAN-000001": reply(409, {
        detail: "Candidate CAN-000001 has 1 recorded official submission(s).",
        code: "has_submissions",
      }),
    });
    await userEvent.click(await screen.findByRole("button", { name: "Delete" }));
    const confirm = await screen.findByRole("alertdialog");
    await userEvent.click(within(confirm).getByRole("button", { name: "Delete candidate" }));
    expect(await within(confirm).findByText(/recorded official submission/)).toBeInTheDocument();
  });

  it("returns to the list after deleting", async () => {
    setup({ "DELETE /api/candidates/CAN-000001": reply(204) });
    await userEvent.click(await screen.findByRole("button", { name: "Delete" }));
    await userEvent.click(within(await screen.findByRole("alertdialog")).getByRole("button", { name: "Delete candidate" }));
    expect(await screen.findByRole("heading", { level: 1, name: "Candidates" })).toBeInTheDocument();
  });

  it("edits the candidate", async () => {
    const patches: MockRequest[] = [];
    setup({
      "PATCH /api/candidates/CAN-000001": (req: MockRequest) => {
        patches.push(req);
        return { ...detail, reviewer_notes: "Checked twice" };
      },
    });
    await userEvent.click(await screen.findByRole("button", { name: "Edit" }));
    const dialog = await screen.findByRole("dialog", { name: "Edit candidate" });
    await userEvent.type(within(dialog).getByLabelText("Reviewer notes"), "Checked twice");
    await userEvent.click(within(dialog).getByRole("button", { name: "Save candidate" }));
    await waitFor(() => expect(patches).toHaveLength(1));
    expect(patches[0].body).toEqual({ reviewer_notes: "Checked twice" });
  });

  it("refuses to overwrite a teammate's newer edit", async () => {
    const patches: MockRequest[] = [];
    setup({
      "PATCH /api/candidates/CAN-000001": (req: MockRequest) => {
        patches.push(req);
        return reply(409, {
          detail: "This record was changed by someone else after you opened it.",
          code: "edit_conflict",
          current: { ...detail, reviewer_notes: "teammate" },
        });
      },
    });
    await userEvent.click(await screen.findByRole("button", { name: "Edit" }));
    const dialog = await screen.findByRole("dialog", { name: "Edit candidate" });
    await userEvent.type(within(dialog).getByLabelText("Reviewer notes"), "mine");
    await userEvent.click(within(dialog).getByRole("button", { name: "Save candidate" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent(/changed by someone else/);
    expect(new Headers(patches[0].init?.headers).get("X-Expected-Updated-At")).toBe(detail.updated_at);
    expect(within(dialog).getByRole("button", { name: /load latest/i })).toBeInTheDocument();
  });

  it("shows a not-found state", async () => {
    setup({ "GET /api/candidates/CAN-404404": reply(404, { detail: "No candidate", code: "not_found" }) }, "CAN-404404");
    expect(await screen.findByRole("heading", { name: /candidate not found/i })).toBeInTheDocument();
  });
});
