import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { QuestionBox } from "./QuestionBox";

function Harness({ pending = false, onSubmit }: { pending?: boolean; onSubmit: (q: string) => void }) {
  const [value, setValue] = useState("");
  return <QuestionBox value={value} onChange={setValue} onSubmit={onSubmit} pending={pending} />;
}

function input(): HTMLInputElement {
  return screen.getByLabelText("Your question");
}

describe("QuestionBox", () => {
  it("finds the input by its label and has a submit button", () => {
    render(<Harness onSubmit={vi.fn()} />);
    expect(input()).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Ask" })).toBeInTheDocument();
  });

  it("submits the trimmed text with the button", async () => {
    const onSubmit = vi.fn();
    const user = userEvent.setup();
    render(<Harness onSubmit={onSubmit} />);
    await user.type(input(), "  why redis?  ");
    await user.click(screen.getByRole("button", { name: "Ask" }));
    expect(onSubmit).toHaveBeenCalledExactlyOnceWith("why redis?");
  });

  it("submits the trimmed text with the Enter key", async () => {
    const onSubmit = vi.fn();
    const user = userEvent.setup();
    render(<Harness onSubmit={onSubmit} />);
    await user.type(input(), "  why redis?  {Enter}");
    expect(onSubmit).toHaveBeenCalledExactlyOnceWith("why redis?");
  });

  it("disables submit and does not call onSubmit for empty text", async () => {
    const onSubmit = vi.fn();
    const user = userEvent.setup();
    render(<Harness onSubmit={onSubmit} />);
    expect(screen.getByRole("button", { name: "Ask" })).toBeDisabled();
    await user.type(input(), "{Enter}");
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it("disables submit and does not call onSubmit for whitespace-only text", async () => {
    const onSubmit = vi.fn();
    const user = userEvent.setup();
    render(<Harness onSubmit={onSubmit} />);
    await user.type(input(), "   \t  {Enter}");
    expect(screen.getByRole("button", { name: "Ask" })).toBeDisabled();
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it("allows a question of length 1", async () => {
    const onSubmit = vi.fn();
    const user = userEvent.setup();
    render(<Harness onSubmit={onSubmit} />);
    await user.type(input(), "x");
    expect(screen.getByRole("button", { name: "Ask" })).toBeEnabled();
    await user.keyboard("{Enter}");
    expect(onSubmit).toHaveBeenCalledExactlyOnceWith("x");
  });

  it("allows a question of length 1000 and shows the counter", async () => {
    const onSubmit = vi.fn();
    const user = userEvent.setup();
    render(<Harness onSubmit={onSubmit} />);
    await user.click(input());
    await user.paste("a".repeat(1000));
    expect(input().value).toHaveLength(1000);
    expect(screen.getByText("1000 / 1000")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Ask" })).toBeEnabled();
    await user.keyboard("{Enter}");
    expect(onSubmit).toHaveBeenCalledExactlyOnceWith("a".repeat(1000));
  });

  it("keeps 1000 characters when more are pasted or typed", async () => {
    const user = userEvent.setup();
    render(<Harness onSubmit={vi.fn()} />);
    await user.click(input());
    await user.paste("b".repeat(1001));
    expect(input().value.length).toBeLessThanOrEqual(1000);
    await user.paste("b".repeat(50));
    await user.keyboard("zzz");
    expect(input().value).toHaveLength(1000);
    expect(input().value).not.toContain("z");
    expect(screen.getByText("1000 / 1000")).toBeInTheDocument();
  });

  it("shows the current length out of 1000", async () => {
    const user = userEvent.setup();
    render(<Harness onSubmit={vi.fn()} />);
    expect(screen.getByText("0 / 1000")).toBeInTheDocument();
    await user.type(input(), "abc");
    expect(screen.getByText("3 / 1000")).toBeInTheDocument();
    expect(input()).toHaveAccessibleDescription("3 / 1000");
  });

  it("shows Summoning... and disables the input and button while pending", () => {
    render(<Harness pending onSubmit={vi.fn()} />);
    expect(input()).toBeDisabled();
    const button = screen.getByRole("button", { name: "Summoning..." });
    expect(button).toBeDisabled();
  });
});
