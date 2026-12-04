import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { copy } from "../copy";
import { AbstainedCard } from "./AbstainedCard";
import { ErrorCard } from "./ErrorCard";

describe("AbstainedCard", () => {
  it("shows the fixed text and the two buttons", () => {
    render(<AbstainedCard onTryExample={vi.fn()} onAskAgain={vi.fn()} />);
    expect(screen.getByText("The spirits are silent. Nothing in the record answers that.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Try an example" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Ask again" })).toBeInTheDocument();
  });

  it("calls the matching handler for each button", async () => {
    const onTryExample = vi.fn();
    const onAskAgain = vi.fn();
    const user = userEvent.setup();
    render(<AbstainedCard onTryExample={onTryExample} onAskAgain={onAskAgain} />);
    await user.click(screen.getByRole("button", { name: copy.abstainedExample }));
    expect(onTryExample).toHaveBeenCalledOnce();
    expect(onAskAgain).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: copy.abstainedAgain }));
    expect(onAskAgain).toHaveBeenCalledOnce();
  });
});

describe("Rollback's second line", () => {
  it("follows the fixed sentence, which stays exactly as written, in its own paragraph", () => {
    const { container } = render(<AbstainedCard onTryExample={vi.fn()} onAskAgain={vi.fn()} />);
    const fixed = screen.getByText("The spirits are silent. Nothing in the record answers that.");
    const aside = screen.getByText("Rollback shrugs. Try another question, or pick a gravestone.");
    expect(fixed).toHaveClass("card-text");
    expect(aside).toHaveClass("aside");
    expect(fixed.textContent).toBe(copy.abstained);
    expect((fixed.compareDocumentPosition(aside) & Node.DOCUMENT_POSITION_FOLLOWING) !== 0).toBe(true);
    expect(container.querySelectorAll("p")).toHaveLength(2);
    expect(aside.textContent).not.toMatch(/Priya/);
  });
});

describe("reaction ghosts", () => {
  it("shows a hidden shrugging (winking) ghost on the abstained card and keeps its content", () => {
    const { container } = render(<AbstainedCard onTryExample={vi.fn()} onAskAgain={vi.fn()} />);
    const art = container.querySelector(".reaction-art");
    expect(art).toHaveAttribute("aria-hidden", "true");
    const ghost = art?.querySelector("svg");
    expect(ghost).toHaveAttribute("aria-hidden", "true");
    expect(ghost).toHaveAttribute("focusable", "false");
    expect(art?.querySelectorAll("svg")).toHaveLength(1);
    expect(screen.getAllByRole("button")).toHaveLength(2);
    expect(container.textContent).toContain(copy.abstained);
  });

  it("shows a hidden ghost next to a toppled candle on the error card and keeps its content", () => {
    const { container } = render(<ErrorCard onRetry={vi.fn()} />);
    const art = container.querySelector(".reaction-art.pair");
    expect(art).toHaveAttribute("aria-hidden", "true");
    expect(art?.querySelectorAll("svg")).toHaveLength(2);
    expect(art?.querySelector(".toppled svg .flame")).not.toBeNull();
    for (const svg of art?.querySelectorAll("svg") ?? []) {
      expect(svg).toHaveAttribute("aria-hidden", "true");
      expect(svg).toHaveAttribute("focusable", "false");
    }
    expect(screen.getAllByRole("button")).toHaveLength(1);
    expect(container.textContent).toContain(copy.error);
  });
});
describe("ErrorCard", () => {
  it("shows the fixed text and a Retry button that calls onRetry", async () => {
    const onRetry = vi.fn();
    const user = userEvent.setup();
    render(<ErrorCard onRetry={onRetry} />);
    expect(screen.getByText("Something went bump in the night. Try again?")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(onRetry).toHaveBeenCalledOnce();
  });
});
