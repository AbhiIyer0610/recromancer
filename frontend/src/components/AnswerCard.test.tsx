import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import type { AskResponse } from "../api/types";
import { copy } from "../copy";
import { answeredBody } from "../test/fixtures";
import { AnswerCard } from "./AnswerCard";

const loadNothing = () => new Promise<never>(() => undefined);

function citationButtons(): HTMLElement[] {
  return screen.queryAllByRole("button", { name: /^Citation \d+$/ });
}

describe("AnswerCard", () => {
  it("shows the heading and the answer text", () => {
    const response = answeredBody();
    const { container } = render(<AnswerCard response={response} loadEvidence={loadNothing} />);
    expect(screen.getByRole("heading", { name: "Priya's ghost says:" })).toBeInTheDocument();
    expect(screen.getByRole("article")).toHaveAccessibleName("Priya's ghost says:");
    expect(container.querySelector(".answer-text")?.textContent).toBe(response.answer);
    expect(screen.getByText(copy.answerHint)).toBeInTheDocument();
  });

  it("renders in-range markers as buttons named Citation n", () => {
    render(<AnswerCard response={answeredBody()} loadEvidence={loadNothing} />);
    expect(citationButtons().map((button) => button.textContent)).toEqual(["[1]", "[2]", "[3]"]);
    expect(screen.getByRole("button", { name: "Citation 2" })).toBeInTheDocument();
  });

  it("does not render out-of-range or malformed markers as buttons", () => {
    const response: AskResponse = {
      ...answeredBody(),
      answer: "Zero [0] and four [4] and padded [01] and real [2].",
    };
    const { container } = render(<AnswerCard response={response} loadEvidence={loadNothing} />);
    expect(citationButtons()).toHaveLength(1);
    expect(screen.getByRole("button", { name: "Citation 2" })).toBeInTheDocument();
    expect(container.querySelector(".answer-text")?.textContent).toBe(response.answer);
    expect(screen.queryByRole("button", { name: "Citation 4" })).not.toBeInTheDocument();
  });

  it("moves focus to list item n when a marker is activated", async () => {
    const user = userEvent.setup();
    render(<AnswerCard response={answeredBody()} loadEvidence={loadNothing} />);
    const items = within(screen.getByRole("list", { name: copy.citationsLabel })).getAllByRole("listitem");
    expect(items).toHaveLength(3);
    await user.click(screen.getByRole("button", { name: "Citation 2" }));
    expect(items[1]).toHaveFocus();
    await user.click(screen.getByRole("button", { name: "Citation 3" }));
    expect(items[2]).toHaveFocus();
  });

  it("moves focus with the keyboard (Enter on a marker)", async () => {
    const user = userEvent.setup();
    render(<AnswerCard response={answeredBody()} loadEvidence={loadNothing} />);
    screen.getByRole("button", { name: "Citation 1" }).focus();
    await user.keyboard("{Enter}");
    expect(document.getElementById("citation-1")).toHaveFocus();
  });

  it("shows number, kind badge, author, date and verbatim quote for each citation", () => {
    const response = answeredBody();
    render(<AnswerCard response={response} loadEvidence={loadNothing} />);
    const items = within(screen.getByRole("list", { name: copy.citationsLabel })).getAllByRole("listitem");
    response.citations.forEach((citation, index) => {
      const item = within(items[index] as HTMLElement);
      expect(item.getByText(String(index + 1))).toHaveClass("seal");
      expect(item.getByText(citation.kind)).toHaveClass("badge");
      expect(item.getByText(citation.author)).toBeInTheDocument();
      expect(item.getByText(citation.timestamp.slice(0, 10))).toBeInTheDocument();
      expect(item.getByText(citation.quote)).toBeInTheDocument();
    });
    expect(screen.queryByText(/T\d\d:\d\d:\d\dZ/)).not.toBeInTheDocument();
  });

  it("has one Open source button per citation with the number in its name", () => {
    render(<AnswerCard response={answeredBody()} loadEvidence={loadNothing} />);
    for (const n of [1, 2, 3]) {
      expect(screen.getByRole("button", { name: `Open source for citation ${n}` })).toBeInTheDocument();
    }
    expect(screen.getAllByRole("button", { name: /^Open source for citation/ })).toHaveLength(3);
  });

  it("fades in and settles, with a cobweb in the corner and two hidden ghosts peeking over the top", () => {
    const { container } = render(<AnswerCard response={answeredBody()} loadEvidence={loadNothing} />);
    const card = screen.getByRole("article");
    expect(card).toHaveClass("settle");
    expect(card.querySelectorAll(".web svg")).toHaveLength(1);
    expect(card.querySelectorAll(".peek svg")).toHaveLength(1);
    expect(card.querySelectorAll(".peek-b svg")).toHaveLength(1);
    for (const svg of card.querySelectorAll(".web svg, .peek svg, .peek-b svg")) {
      expect(svg).toHaveAttribute("aria-hidden", "true");
      expect(svg).toHaveAttribute("focusable", "false");
    }
    for (const layer of card.querySelectorAll(".web, .peek, .peek-b")) {
      expect(layer).toHaveAttribute("aria-hidden", "true");
      expect(layer.querySelector("a, button, input, [tabindex]")).toBeNull();
    }
    // The decoration changes nothing the card says.
    expect(card).toHaveAccessibleName(copy.answerHeading);
    expect(screen.getAllByRole("button", { name: /^Open source for citation \d$/ })).toHaveLength(3);
    for (const svg of container.querySelectorAll("svg")) {
      expect(svg.closest("[aria-hidden='true']")).not.toBeNull();
    }
  });

  it("shows the answer as lines that fade in one after another, with the full text unchanged", () => {
    const response = answeredBody();
    const { container } = render(<AnswerCard response={response} loadEvidence={loadNothing} />);
    const lines = Array.from(container.querySelectorAll<HTMLElement>(".answer-text .line"));
    expect(lines).toHaveLength(3);
    expect(lines.map((line) => line.style.getPropertyValue("--i"))).toEqual(["0", "1", "2"]);
    expect(lines.map((line) => line.textContent).join("")).toBe(response.answer);
    expect(container.querySelector(".answer-text")?.textContent).toBe(response.answer);
    // Each line holds its own marker button.
    for (const [index, line] of lines.entries()) {
      expect(within(line).getByRole("button", { name: `Citation ${index + 1}` })).toBeInTheDocument();
    }
  });

  it("keeps a single line for an answer with no sentence end, and none for an empty one", () => {
    const base = answeredBody();
    const one = render(<AnswerCard response={{ ...base, answer: "no full stop here [1]" }} loadEvidence={loadNothing} />);
    expect(one.container.querySelectorAll(".answer-text .line")).toHaveLength(1);
    one.unmount();
    const none = render(<AnswerCard response={{ ...base, answer: "" }} loadEvidence={loadNothing} />);
    expect(none.container.querySelectorAll(".answer-text .line")).toHaveLength(0);
  });
  it("renders HTML in the answer and quote as visible text, never as elements", () => {
    const payload = "<img src=x onerror=alert(1)>";
    const base = answeredBody();
    const response: AskResponse = {
      ...base,
      answer: `${payload} see [1]`,
      citations: [{ ...(base.citations[0] as (typeof base.citations)[number]), quote: payload, author: payload }],
    };
    const { container } = render(<AnswerCard response={response} loadEvidence={loadNothing} />);
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("[onerror]")).toBeNull();
    expect(container.querySelector(".answer-text")?.textContent).toContain(payload);
    expect(container.querySelector("blockquote")?.textContent).toBe(payload);
  });
});
