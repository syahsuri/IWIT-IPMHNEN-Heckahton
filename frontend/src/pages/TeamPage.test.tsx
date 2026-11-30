import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { memberFixture, mockFetch, reply, shellRoutes } from "@/test/fixtures";
import { renderApp } from "@/test/render";

const ani = memberFixture({
  stats: { candidates: 8, submissions: 4, valid: 2, pending: 1, rejected: 1, duplicate: 0, points: 2 },
});
const budi = memberFixture({ id: "MEM-000002", name: "Budi", role: "Researcher", assigned_category: "Phishing" });

function setup(team = [ani, budi], routes: Record<string, unknown> = {}) {
  const mock = mockFetch({ ...shellRoutes, "GET /api/team": team, ...routes });
  renderApp("/team");
  return mock;
}

describe("TeamPage", () => {
  it("shows members with their numbers", async () => {
    setup();
    const card = await screen.findByRole("article", { name: "Ani" });
    expect(within(card).getByText("Lead researcher")).toBeInTheDocument();
    expect(within(card).getByText("Gambling")).toBeInTheDocument();
    expect(within(card).getByText("8")).toBeInTheDocument();
    expect(screen.getByText("2 of 4 members")).toBeInTheDocument();
  });

  it("adds a member", async () => {
    const { calls } = setup(undefined, { "POST /api/team": reply(201, memberFixture({ id: "MEM-000003", name: "Citra" })) });
    await userEvent.click(await screen.findByRole("button", { name: "Add member" }));
    const dialog = await screen.findByRole("dialog", { name: "Add team member" });
    await userEvent.type(within(dialog).getByLabelText("Name"), "Citra");
    await userEvent.type(within(dialog).getByLabelText("Role"), "Reviewer");
    await userEvent.click(within(dialog).getByRole("button", { name: "Save member" }));
    await waitFor(() => {
      const post = calls.find((c) => c.method === "POST" && c.path === "/api/team");
      expect(post?.body).toMatchObject({ name: "Citra", role: "Reviewer", active: true });
    });
  });

  it("blocks a fifth member", async () => {
    const four = ["Ani", "Budi", "Citra", "Dewi"].map((name, i) => memberFixture({ id: `MEM-00000${i + 1}`, name }));
    setup(four);
    expect(await screen.findByText(/team is full/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Add member" })).toBeDisabled();
  });

  it("explains that renaming updates records", async () => {
    const { calls } = setup(undefined, { "PATCH /api/team/MEM-000001": memberFixture({ name: "Ani S." }) });
    await userEvent.click(await screen.findByRole("button", { name: "Edit Ani" }));
    const dialog = await screen.findByRole("dialog", { name: "Edit team member" });
    const name = within(dialog).getByLabelText("Name");
    await userEvent.clear(name);
    await userEvent.type(name, "Ani S.");
    expect(within(dialog).getByText(/renaming also updates/i)).toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole("button", { name: "Save member" }));
    await waitFor(() => {
      const patch = calls.find((c) => c.method === "PATCH" && c.path === "/api/team/MEM-000001");
      expect(patch?.body).toEqual({ name: "Ani S." });
    });
  });

  it("shows conflicts from the API", async () => {
    setup(undefined, { "POST /api/team": reply(409, { detail: "A team member named 'Ani' already exists.", code: "duplicate_name" }) });
    await userEvent.click(await screen.findByRole("button", { name: "Add member" }));
    const dialog = await screen.findByRole("dialog", { name: "Add team member" });
    await userEvent.type(within(dialog).getByLabelText("Name"), "ani");
    await userEvent.click(within(dialog).getByRole("button", { name: "Save member" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("already exists");
  });

  it("removes a member after confirmation", async () => {
    const { calls } = setup(undefined, { "DELETE /api/team/MEM-000002": reply(204) });
    await userEvent.click(await screen.findByRole("button", { name: "Remove Budi" }));
    const confirm = await screen.findByRole("alertdialog");
    expect(confirm).toHaveTextContent(/keep the name/i);
    await userEvent.click(within(confirm).getByRole("button", { name: "Remove member" }));
    await waitFor(() => expect(calls.some((c) => c.method === "DELETE" && c.path === "/api/team/MEM-000002")).toBe(true));
  });
});
