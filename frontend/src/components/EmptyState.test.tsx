import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { copy } from "../copy";
import { EXAMPLE_QUESTIONS } from "../examples";
import { EmptyState } from "./EmptyState";
import { Hero } from "./Hero";

describe("EmptyState (the gravestones)", () => {
  it("shows the heading and four tombstone buttons whose texts are exactly the examples, in order", () => {
    render(<EmptyState onPickExample={vi.fn()} disabled={false} />);
    expect(screen.getByRole("heading", { level: 2, name: copy.examplesHeading })).toBeInTheDocument();
    const list = screen.getByRole("list", { name: copy.examplesHeading });
    const buttons = screen.getAllByRole("button");
    expect(buttons).toHaveLength(4);
    expect(buttons.map((button) => button.textContent)).toEqual([...EXAMPLE_QUESTIONS]);
    for (const [index, button] of buttons.entries()) {
      expect(button).toHaveAccessibleName(EXAMPLE_QUESTIONS[index] ?? "");
    }
    expect(list).toContainElement(buttons[0] ?? null);
  });

  it("uses the four example questions of the brief: Redis, idempotency keys, multi-currency, Kafka", () => {
    render(<EmptyState onPickExample={vi.fn()} disabled={false} />);
    expect(screen.getByRole("button", { name: "Why did Priya remove the Redis balance cache?" })).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Why do the posting endpoints require an Idempotency-Key header?" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "What was Priya's objection to the multi-currency ledger RFC?" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Why did the team choose Kafka for event streaming?" }),
    ).toBeInTheDocument();
  });

  it("puts a hidden epitaph above each stone, outside the button", () => {
    const { container } = render(<EmptyState onPickExample={vi.fn()} disabled={false} />);
    const items = container.querySelectorAll("li.stone-item");
    expect(items).toHaveLength(4);
    items.forEach((item, index) => {
      const epitaph = item.querySelector(".epi");
      const button = item.querySelector("button.stone");
      expect(epitaph?.textContent).toBe(copy.epitaphs[index]);
      expect(epitaph).toHaveAttribute("aria-hidden", "true");
      expect(button?.contains(epitaph)).toBe(false);
      expect(
        epitaph !== null &&
          button !== null &&
          (epitaph.compareDocumentPosition(button) & Node.DOCUMENT_POSITION_FOLLOWING) !== 0,
      ).toBe(true);
    });
    expect(copy.epitaphs).toEqual(["R.I.P. Redis", "Keys of Fate", "Currency Curse", "Kafka: Silence"]);
  });

  it("calls onPickExample with the text of the activated stone", async () => {
    const onPickExample = vi.fn();
    const user = userEvent.setup();
    render(<EmptyState onPickExample={onPickExample} disabled={false} />);
    await user.click(screen.getByRole("button", { name: EXAMPLE_QUESTIONS[2] ?? "" }));
    expect(onPickExample).toHaveBeenCalledExactlyOnceWith(EXAMPLE_QUESTIONS[2]);
  });

  it("works from the keyboard: Tab to a stone and press Enter or Space", async () => {
    const onPickExample = vi.fn();
    const user = userEvent.setup();
    render(<EmptyState onPickExample={onPickExample} disabled={false} />);
    await user.tab();
    expect(screen.getAllByRole("button")[0]).toHaveFocus();
    await user.keyboard("{Enter}");
    await user.tab();
    await user.keyboard(" ");
    expect(onPickExample).toHaveBeenNthCalledWith(1, EXAMPLE_QUESTIONS[0]);
    expect(onPickExample).toHaveBeenNthCalledWith(2, EXAMPLE_QUESTIONS[1]);
  });

  it("disables every stone while disabled", async () => {
    const onPickExample = vi.fn();
    const user = userEvent.setup();
    render(<EmptyState onPickExample={onPickExample} disabled />);
    for (const button of screen.getAllByRole("button")) {
      expect(button).toBeDisabled();
    }
    await user.click(screen.getAllByRole("button")[0] ?? document.body);
    expect(onPickExample).not.toHaveBeenCalled();
  });

  it("focuses the first stone when asked to, and not otherwise", () => {
    const { unmount } = render(<EmptyState onPickExample={vi.fn()} disabled={false} focusFirstExample />);
    expect(screen.getAllByRole("button")[0]).toHaveFocus();
    unmount();
    render(<EmptyState onPickExample={vi.fn()} disabled={false} />);
    expect(document.body).toHaveFocus();
  });

  it("gives decorative elements no focus: only the four buttons are focusable", () => {
    const { container } = render(<EmptyState onPickExample={vi.fn()} disabled={false} />);
    const focusable = container.querySelectorAll("a, button, input, select, textarea, [tabindex]");
    expect(focusable).toHaveLength(4);
    expect(container.querySelector(".epi")?.matches("[tabindex]")).toBe(false);
  });
});

describe("Hero", () => {
  it("has the one h1, the tagline, a ghost and the label chip", () => {
    const { container } = render(<Hero />);
    const heading = screen.getByRole("heading", { level: 1 });
    expect(heading).toHaveAccessibleName("Who you gonna call? Priya's ghost.");
    expect(heading.querySelector("em")?.textContent).toBe("Priya's ghost.");
    expect(screen.getAllByRole("heading")).toHaveLength(1);
    expect(screen.getByText(copy.tagline)).toBeInTheDocument();
    expect(screen.getByText("Rollback will fetch Priya's ghost for you.")).toHaveClass("intro");
    expect(container.querySelectorAll(".chip")).toHaveLength(1);
    expect(container.querySelector(".chip")?.textContent).toBe("A reconstruction from the record, never the person");
    const ghost = container.querySelector("svg");
    expect(ghost).toHaveAttribute("aria-hidden", "true");
    expect(ghost).toHaveAttribute("focusable", "false");
  });

  it("has nothing focusable", () => {
    const { container } = render(<Hero />);
    expect(container.querySelector("a, button, input, [tabindex]")).toBeNull();
  });
});
