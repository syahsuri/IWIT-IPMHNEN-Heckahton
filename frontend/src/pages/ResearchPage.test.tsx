import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { dashboardFixture, mockFetch, reply, shellRoutes, sourceFixture, type MockRequest } from "@/test/fixtures";
import { renderApp } from "@/test/render";

const tempo = sourceFixture({ id: "SRC-000002", name: "Tempo", url: "https://tempo.co", source_type: "News Publication" });

function setup(routes: Record<string, unknown> = {}) {
  const mock = mockFetch({
    ...shellRoutes,
    "GET /api/research/sources": (req: MockRequest) =>
      req.query.get("source_type") === "News Publication" ? [tempo] : [sourceFixture(), tempo],
    "GET /api/dashboard": dashboardFixture(),
    ...routes,
  });
  renderApp("/research");
  return mock;
}

describe("ResearchPage", () => {
  it("states the lawful-research rules", async () => {
    setup();
    expect(await screen.findByText(/lawful public sources only/i)).toBeInTheDocument();
    expect(screen.getByText(/robots\.txt/i)).toBeInTheDocument();
  });

  it("lists public sources with safe links", async () => {
    setup();
    const table = await screen.findByRole("table", { name: "Public sources" });
    expect(await within(table).findByText("Komdigi advisories")).toBeInTheDocument();
    const link = within(table).getByRole("link", { name: /komdigi\.go\.id/ });
    expect(link).toHaveAttribute("rel", expect.stringContaining("noreferrer"));
  });

  it("filters by source type", async () => {
    const { calls } = setup();
    await screen.findByRole("table", { name: "Public sources" });
    await userEvent.click(screen.getByRole("combobox", { name: "Source type" }));
    await userEvent.click(await screen.findByRole("option", { name: "News Publication" }));
    await waitFor(() => {
      const last = calls.filter((c) => c.path === "/api/research/sources").at(-1);
      expect(last?.query.get("source_type")).toBe("News Publication");
    });
    expect(await screen.findByText("Tempo")).toBeInTheDocument();
  });

  it("adds a source", async () => {
    const { calls } = setup({ "POST /api/research/sources": reply(201, sourceFixture({ id: "SRC-000003", name: "CekFakta" })) });
    await userEvent.click(await screen.findByRole("button", { name: "Add source" }));
    const dialog = await screen.findByRole("dialog", { name: "Add source" });
    await userEvent.type(within(dialog).getByLabelText("Name"), "CekFakta");
    await userEvent.type(within(dialog).getByLabelText("URL"), "https://cekfakta.com");
    await userEvent.click(within(dialog).getByRole("button", { name: "Save source" }));
    await waitFor(() => {
      const post = calls.find((c) => c.method === "POST" && c.path === "/api/research/sources");
      expect(post?.body).toMatchObject({ name: "CekFakta", url: "https://cekfakta.com", source_type: "Other", active: true });
    });
  });

  it("deletes a source after confirmation", async () => {
    const { calls } = setup({ "DELETE /api/research/sources/SRC-000002": reply(204) });
    await userEvent.click(await screen.findByRole("button", { name: "Delete Tempo" }));
    await userEvent.click(within(await screen.findByRole("alertdialog")).getByRole("button", { name: "Delete source" }));
    await waitFor(() =>
      expect(calls.some((c) => c.method === "DELETE" && c.path === "/api/research/sources/SRC-000002")).toBe(true),
    );
  });

  it("summarizes research categories with assigned members", async () => {
    setup();
    const section = await screen.findByRole("region", { name: "Research categories" });
    const gambling = await within(section).findByRole("listitem", { name: "Gambling" });
    expect(gambling).toHaveTextContent("7");
    expect(gambling).toHaveTextContent("Ani");
    expect(within(gambling).getByRole("link", { name: /view candidates/i })).toHaveAttribute("href", "/candidates?category=Gambling");
  });
});
