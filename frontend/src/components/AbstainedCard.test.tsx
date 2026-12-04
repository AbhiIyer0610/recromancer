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
