// Every user-visible string lives here. Components contain no literal user-facing text.
// Strings marked "fixed" are fixed character for character by requirements.md (ASCII only).

export const copy = {
  appName: "Recromancer",
  // fixed
  tagline: "Their code lives on. So does their reasoning.",
  // fixed
  reconstructionLabel: "A reconstruction from the record, never the person",
  intro: "Ask Priya's ghost why the code is the way it is. The record answers, or the spirits admit they know nothing.",

  questionLabel: "Your question",
  questionPlaceholder: "Ask about a decision, a review or a bug...",
  submit: "Ask",
  // fixed (loading text and the pending button label)
  loading: "Summoning...",
  counter: (length: number, max: number): string => `${length} / ${max}`,

  examplesHeading: "Not sure what to ask? Rouse her with one of these:",

  // fixed
  answerHeading: "Priya's ghost says:",
  answerHint: "Open a source to read the record behind a claim, or ask another question.",
  citationsLabel: "Citations",
  markerLabel: (n: number): string => `Citation ${n}`,
  openSource: (n: number): string => `Open source for citation ${n}`,

  sourceHeading: (n: number): string => `Source for citation ${n}`,
  sourceLoading: "Rummaging through the archives...",
  // fixed
  sourceFailed: "The spirits could not fetch that record. Try again?",
  sourceQuoteNotFound: "That exact passage was not found in the record text. The cited quote:",
  close: "Close",
  // fixed
  retry: "Retry",

  // fixed
  abstained: "The spirits are silent. Nothing in the record answers that.",
  // fixed
  abstainedExample: "Try an example",
  // fixed
  abstainedAgain: "Ask again",
  // fixed
  error: "Something went bump in the night. Try again?",
} as const;
