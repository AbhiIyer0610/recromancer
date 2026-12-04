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

  it("explains ingest and chunking, local embedding, JSON claims with exact quotes, and the verifier", () => {
    render(<HowItWorks onBack={vi.fn()} />);
    const text = screen.getByRole("region", { name: "How it works" }).textContent ?? "";
    expect(text).toMatch(/ingested.*chunks/i);
    expect(text).toMatch(/embedding on this machine/i);
    expect(text).toMatch(/JSON|list of claims/);
    expect(text).toMatch(/exact quote/i);
    expect(text).toMatch(/verifier/i);
    expect(text).toMatch(/stays silent/i);
    expect(text).toMatch(/Claude/);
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
