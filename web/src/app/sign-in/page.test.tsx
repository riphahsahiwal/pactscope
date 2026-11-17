import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import SignInPage from "./page";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
}));

describe("Sign-in page", () => {
  it("renders the email field and local-only sign-in button", () => {
    render(<SignInPage />);
    expect(
      screen.getByRole("heading", { name: "Sign in to PactScope" }),
    ).toBeInTheDocument();
    expect(screen.getByLabelText("Email")).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Sign in (local development)" }),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/no password is used in local development mode/i),
    ).toBeInTheDocument();
  });
});
