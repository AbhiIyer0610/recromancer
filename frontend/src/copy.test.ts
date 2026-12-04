import { describe, expect, it } from "vitest";
import { copy } from "./copy";

/** Every string in copy, including the strings inside arrays and objects. Functions are called with sample values. */
function allStrings(value: unknown, out: string[] = []): string[] {
  if (typeof value === "string") {
    out.push(value);
  } else if (typeof value === "function") {
    out.push(String((value as (...args: number[]) => unknown)(2, 1000)));
  } else if (Array.isArray(value)) {
    for (const item of value) {
      allStrings(item, out);
    }
  } else if (typeof value === "object" && value !== null) {
    for (const item of Object.values(value)) {
      allStrings(item, out);
    }
  }
  return out;
}

describe("fixed strings (requirements 1.5, 2.1, 2.2, 3.1, 4.6, 5.1, 5.3)", () => {
  it("are exactly as written, character for character", () => {
    expect(copy.tagline).toBe("Their code lives on. So does their reasoning.");
    expect(copy.reconstructionLabel).toBe("A reconstruction from the record, never the person");
    expect(copy.loading).toBe("Summoning...");
    expect(copy.answerHeading).toBe("Priya's ghost says:");
    expect(copy.abstained).toBe("The spirits are silent. Nothing in the record answers that.");
    expect(copy.abstainedExample).toBe("Try an example");
    expect(copy.abstainedAgain).toBe("Ask again");
    expect(copy.error).toBe("Something went bump in the night. Try again?");
    expect(copy.retry).toBe("Retry");
    expect(copy.sourceFailed).toBe("The spirits could not fetch that record. Try again?");
    expect(copy.soundOff).toBe("Sound off");
    expect(copy.soundOn).toBe("Sound on");
    expect(copy.back).toBe("Back to the seance");
    expect(copy.heroLine).toBe("Who you gonna call?");
    expect(copy.heroName).toBe("Priya's ghost.");
  });

  it("has the whisper line from the brief for the empty view", () => {
    expect(copy.whispers.empty).toContain("The dead are patient, but your deadline isn't.");
  });
});

describe("copy in general", () => {
  const strings = allStrings(copy);

  it("holds a good number of strings, none empty", () => {
    expect(strings.length).toBeGreaterThan(40);
    for (const text of strings) {
      expect(text.trim().length, JSON.stringify(text)).toBeGreaterThan(0);
    }
  });

  it("is ASCII only, with three plain dots instead of an ellipsis and straight apostrophes", () => {
    for (const text of strings) {
      expect(text, text).toMatch(/^[\x20-\x7e]*$/);
    }
  });

  it("claims no feelings, opinions or private facts for the person", () => {
    const text = strings.join(" ").toLowerCase();
    for (const word of ["i feel", "i think", "i believe", "my opinion", "she felt", "she loved", "she hated", "her password", "her salary"]) {
      expect(text, word).not.toContain(word);
    }
  });

  it("gives every view a next action in its whisper line", () => {
    for (const [view, line] of Object.entries(copy.whispers)) {
      expect(line.length, view).toBeGreaterThan(10);
      expect(line.length, view).toBeLessThan(100);
    }
    expect(Object.keys(copy.whispers).sort()).toEqual(["abstained", "answered", "cleared", "empty", "error", "loading"]);
  });

  it("has the four how-it-works steps and the three case-file paragraphs", () => {
    expect(copy.howSteps).toHaveLength(4);
    expect(copy.caseParagraphs).toHaveLength(3);
  });
});

const FORBIDDEN_WORDS = [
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
];

/** The forbidden words found in a text, as whole words in any case. */
function forbiddenIn(text: string): string[] {
  return FORBIDDEN_WORDS.filter((word) => new RegExp(`\\b${word}\\b`, "i").test(text));
}

describe("How it works uses no technical word (Requirement 9.5)", () => {
  const panelStrings = [
    copy.howTitle,
    copy.navHow,
    copy.back,
    ...copy.howSteps.flatMap((step) => [step.title, step.body]),
  ];

  it("finds none in the title, the nav label, the Back button or any step", () => {
    expect(panelStrings.length).toBe(11);
    for (const text of panelStrings) {
      expect(forbiddenIn(text), text).toEqual([]);
    }
  });

  it("would catch each forbidden word, in any case, as a whole word (the check itself works)", () => {
    for (const word of FORBIDDEN_WORDS) {
      expect(forbiddenIn(`We use the ${word} here.`), word).toContain(word);
      expect(forbiddenIn(`We use the ${word.toUpperCase()} here.`), word).toContain(word);
      expect(forbiddenIn(`${word.toLowerCase()}.`), word).toContain(word);
    }
  });

  it("does not flag longer words that merely contain a forbidden word", () => {
    expect(forbiddenIn("said, tail, available, models, tokens, chunked, embedded, repair")).toEqual([]);
  });
});

describe("Rollback, the host ghost (Requirements 9.1 to 9.3)", () => {
  it("speaks in the hero intro, the speech bubble, every loading line, step one and the abstained aside", () => {
    expect(copy.heroIntro).toBe("Rollback will fetch Priya's ghost for you.");
    expect(copy.riserBubble).toContain("Rollback");
    expect(copy.riserBubble.split(/\s+/).length).toBeLessThanOrEqual(5);
    expect(copy.loadingLines).toHaveLength(5);
    for (const line of copy.loadingLines) {
      expect(line).toContain("Rollback");
    }
    expect(copy.howSteps[0]?.body).toContain("Rollback, the ledger ghost");
    expect(copy.abstainedAside).toContain("Rollback");
  });

  it("is not Priya: the fixed Priya strings are untouched", () => {
    expect(copy.answerHeading).toBe("Priya's ghost says:");
    expect(copy.heroName).toBe("Priya's ghost.");
    expect(copy.reconstructionLabel).toBe("A reconstruction from the record, never the person");
    expect(copy.abstained).toBe("The spirits are silent. Nothing in the record answers that.");
  });

  it("gives Priya no feeling, opinion or quote in any funny line", () => {
    const funny = [...copy.loadingLines, copy.riserBubble, copy.abstainedAside, copy.heroIntro, ...Object.values(copy.whispers)];
    for (const line of funny) {
      expect(line, line).not.toMatch(/Priya\W+(felt|feels|thinks|thought|said|says|loved|hated|wanted|wished|believed)/i);
      expect(line, line).not.toMatch(/["\u201c]/);
    }
    for (const line of copy.loadingLines) {
      expect(line).not.toMatch(/Priya/);
    }
  });

  it("makes the Kafka gravestone say the spirits may stay silent", () => {
    expect(copy.epitaphs[3]).toBe("Kafka: Silence");
    expect(copy.epitaphs).toHaveLength(4);
  });
});