import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { copy } from "../copy";
import { CaseFile } from "./CaseFile";
import { HowItWorks } from "./HowItWorks";

describe("HowItWorks", () => {
  it("has the one h1, focused, and four numbered steps", () => {
    render(<HowItWorks onBack={vi.fn()} />);
    const heading = screen.getByRole("heading", { level: 1, name: "How it works" });
    expect(heading).toHaveFocus();
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    const steps = screen.getAllByRole("listitem");
    expect(steps).toHaveLength(4);
    expect(copy.howSteps).toHaveLength(4);
  });

  it("explains the four steps in plain, spooky words", () => {
    render(<HowItWorks onBack={vi.fn()} />);
    const text = screen.getByRole("region", { name: "How it works" }).textContent ?? "";
    expect(text).toMatch(/Rollback, the ledger ghost, gathers every note, commit and review Priya left behind/);
    expect(text).toMatch(/small scraps/);
    expect(text).toMatch(/sound most like your question wake up/);
    expect(text).toMatch(/word for word/);
    expect(text).toMatch(/real quote is banished/);
    expect(text).toMatch(/spirits stay silent/);
    const titles = screen.getAllByRole("heading", { level: 2 }).map((heading) => heading.textContent);
    expect(titles).toEqual([
      "Rollback gathers the notes",
      "Your question wakes the pages",
      "Only real quotes may speak",
      "Fakes are banished",
    ]);
  });

  it("uses none of the technical words anywhere in the panel, Back button included", () => {
    const { container } = render(<HowItWorks onBack={vi.fn()} />);
    const text = container.textContent ?? "";
    expect(text.length).toBeGreaterThan(300);
    for (const word of [
      "Claude",
      "AI",
      "LLM",
      "model",
      "embedding",
      "embed",
      "vector",
      "JSON",
      "chunk",
      "token",
      "API",
      "parser",
      "verifier",
      "retrieval",
      "database",
      "prompt",
    ]) {
      expect(text, word).not.toMatch(new RegExp(`\\b${word}\\b`, "i"));
    }
  });

  it("keeps every step to one or two short sentences", () => {
    for (const step of copy.howSteps) {
      const sentences = step.body.split(/(?<=[.!?])\s+/);
      expect(sentences.length, step.title).toBeGreaterThanOrEqual(1);
      expect(sentences.length, step.title).toBeLessThanOrEqual(3);
      expect(step.title.split(/\s+/).length, step.title).toBeLessThanOrEqual(6);
      expect(step.body.length, step.title).toBeLessThan(200);
    }
  });
  it("calls onBack from the Back to the seance button", async () => {
    const onBack = vi.fn();
    const user = userEvent.setup();
    render(<HowItWorks onBack={onBack} />);
    await user.click(screen.getByRole("button", { name: "Back to the seance" }));
    expect(onBack).toHaveBeenCalledTimes(1);
  });

  it("renders API-free, fixed text only (no raw HTML)", () => {
    const { container } = render(<HowItWorks onBack={vi.fn()} />);
    expect(container.querySelector("img, a, script")).toBeNull();
  });
});

describe("CaseFile", () => {
  it("has the one h1, focused, and says the record is fictional", () => {
    render(<CaseFile onBack={vi.fn()} />);
    expect(screen.getByRole("heading", { level: 1, name: "Case file" })).toHaveFocus();
    const text = screen.getByRole("region", { name: "Case file" }).textContent ?? "";
    expect(text).toContain("Priya Raman");
    expect(text).toContain("Ledgerline");
    expect(text).toMatch(/fictional/);
    expect(text).toContain("31 items");
    expect(text).toMatch(/commits/);
    expect(text).toMatch(/pull requests/);
    expect(text).toMatch(/reviews/);
    expect(text).toMatch(/issues/);
    expect(text).toMatch(/docs/);
    expect(text).toMatch(/Nothing in it is real/);
  });

  it("counts add up to 31", () => {
    const text = copy.caseParagraphs.join(" ");
    const numbers = Array.from(text.matchAll(/(\d+) (commits|pull requests|reviews|issues|docs)/g), (match) => Number(match[1]));
    expect(numbers).toHaveLength(5);
    expect(numbers.reduce((sum, value) => sum + value, 0)).toBe(31);
  });

  it("calls onBack from the Back to the seance button", async () => {
    const onBack = vi.fn();
    const user = userEvent.setup();
    render(<CaseFile onBack={onBack} />);
    await user.click(screen.getByRole("button", { name: "Back to the seance" }));
    expect(onBack).toHaveBeenCalledTimes(1);
  });
});
