import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import ContractsPage from "./page";

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return {
    ...actual,
    listContracts: vi.fn(),
  };
});

import { listContracts } from "@/lib/api";

const mockedList = vi.mocked(listContracts);

function contract(overrides: Record<string, unknown> = {}) {
  return {
    id: "c1",
    organization_id: "o1",
    title: "Synthetic Service Agreement",
    contract_type: "service_agreement",
    counterparty_name: "Meridian Fabricators Ltd",
    governing_law: "Pakistan",
    status: "ready",
    created_at: "2026-11-18T00:00:00Z",
    updated_at: "2026-11-18T00:00:00Z",
    ...overrides,
  };
}

describe("Contracts library", () => {
  it("asks for sign-in when no local token is stored", () => {
    sessionStorage.clear();
    render(<ContractsPage />);
    expect(
      screen.getByRole("heading", { name: "Sign in required" }),
    ).toBeInTheDocument();
  });

  it("shows the empty state when there are no contracts", async () => {
    sessionStorage.setItem("pactscope_token", "t");
    mockedList.mockResolvedValue({ items: [], total: 0 });
    render(<ContractsPage />);
    expect(await screen.findByText("No contracts yet")).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "Upload a contract" }),
    ).toHaveAttribute("href", "/contracts/new");
  });

  it("lists contracts and filters by status", async () => {
    const user = userEvent.setup();
    sessionStorage.setItem("pactscope_token", "t");
    mockedList.mockResolvedValue({
      items: [
        contract(),
        contract({
          id: "c2",
          title: "Draft NDA",
          contract_type: "nda",
          counterparty_name: "Northwind Trading Co",
          status: "draft",
        }),
      ],
      total: 2,
    });
    render(<ContractsPage />);
    expect(await screen.findByText("Synthetic Service Agreement")).toBeInTheDocument();
    expect(screen.getByText("Draft NDA")).toBeInTheDocument();
    await user.selectOptions(
      screen.getByLabelText("Filter by status"),
      "draft",
    );
    expect(screen.queryByText("Synthetic Service Agreement")).not.toBeInTheDocument();
    expect(screen.getByText("Draft NDA")).toBeInTheDocument();
  });

  it("searches by title", async () => {
    const user = userEvent.setup();
    sessionStorage.setItem("pactscope_token", "t");
    mockedList.mockResolvedValue({
      items: [
        contract(),
        contract({ id: "c2", title: "Supply Agreement", status: "draft" }),
      ],
      total: 2,
    });
    render(<ContractsPage />);
    expect(await screen.findByText("Synthetic Service Agreement")).toBeInTheDocument();
    await user.type(screen.getByLabelText("Search by title"), "supply");
    expect(screen.queryByText("Synthetic Service Agreement")).not.toBeInTheDocument();
    expect(screen.getByText("Supply Agreement")).toBeInTheDocument();
  });
});
