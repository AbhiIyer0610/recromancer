import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { copy } from "../copy";
import { EXAMPLE_QUESTIONS } from "../examples";
import { EmptyState } from "./EmptyState";

describe("EmptyState", () => {
  it("shows the tagline, the label and four example buttons in order", () => {
    render(<EmptyState onPickExample={vi.fn()} disabled={false} />);
    expect(screen.getByText(copy.tagline)).toBeInTheDocument();
    expect(screen.getByText(copy.reconstructionLabel)).toBeInTheDocument();
    const list = screen.getByRole("list", { name: copy.examplesHeading });
    const buttons = screen.getAllByRole("button");
    expect(buttons).toHaveLength(4);
    expect(buttons.map((button) => button.textContent)).toEqual([...EXAMPLE_QUESTIONS]);
    expect(list).toContainElement(buttons[0] ?? null);
  });

  it("calls onPickExample with the text of the activated example", async () => {
    const onPickExample = vi.fn();
    const user = userEvent.setup();
    render(<EmptyState onPickExample={onPickExample} disabled={false} />);
    await user.click(screen.getByRole("button", { name: EXAMPLE_QUESTIONS[2] ?? "" }));
    expect(onPickExample).toHaveBeenCalledExactlyOnceWith(EXAMPLE_QUESTIONS[2]);
  });

  it("disables every example while disabled", async () => {
    const onPickExample = vi.fn();
    const user = userEvent.setup();
    render(<EmptyState onPickExample={onPickExample} disabled />);
    for (const button of screen.getAllByRole("button")) {
      expect(button).toBeDisabled();
    }
    await user.click(screen.getAllByRole("button")[0] ?? document.body);
    expect(onPickExample).not.toHaveBeenCalled();
  });

  it("focuses the first example when asked to", () => {
    render(<EmptyState onPickExample={vi.fn()} disabled={false} focusFirstExample />);
    expect(screen.getAllByRole("button")[0]).toHaveFocus();
  });

  it("does not move focus by default", () => {
    render(<EmptyState onPickExample={vi.fn()} disabled={false} />);
    expect(document.body).toHaveFocus();
  });
});
