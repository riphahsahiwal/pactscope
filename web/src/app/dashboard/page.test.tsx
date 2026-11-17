import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import DashboardPage from "./page";

describe("Dashboard page", () => {
  it("asks for sign-in when no local token is stored", () => {
    sessionStorage.clear();
    render(<DashboardPage />);
    expect(
      screen.getByRole("heading", { name: "Sign in required" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "Go to sign-in" }),
    ).toHaveAttribute("href", "/sign-in");
  });
});
