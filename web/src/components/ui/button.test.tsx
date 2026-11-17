import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { Button } from "./button";

describe("Button", () => {
  it("renders its label and is clickable", () => {
    render(<Button>Sign in</Button>);
    const button = screen.getByRole("button", { name: "Sign in" });
    expect(button).toBeInTheDocument();
    expect(button).toHaveClass("bg-primary");
  });

  it("applies the danger variant for destructive actions", () => {
    render(<Button variant="danger">Delete</Button>);
    expect(screen.getByRole("button", { name: "Delete" })).toHaveClass(
      "bg-priority-high",
    );
  });

  it("is disabled when the disabled prop is set", () => {
    render(<Button disabled>Signing in…</Button>);
    expect(
      screen.getByRole("button", { name: "Signing in…" }),
    ).toBeDisabled();
  });
});
