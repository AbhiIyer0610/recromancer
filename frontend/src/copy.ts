// Every user-visible string lives here. Components contain no literal user-facing text.
// Strings marked "fixed" are fixed character for character by requirements.md (ASCII only).

export const copy = {
  appName: "Recromancer",
  // fixed
  tagline: "Their code lives on. So does their reasoning.",
  // fixed
  reconstructionLabel: "A reconstruction from the record, never the person",
  // Hero, Empty_State only
  heroLine: "Who you gonna call?",
  heroName: "Priya's ghost.",

  questionLabel: "Your question",
  questionPlaceholder: "Whisper a question to the ghost...",
  submit: "Ask",
  // fixed (loading text and the pending button label)
  loading: "Summoning...",
  counter: (length: number, max: number): string => `${length} / ${max}`,

  examplesHeading: "Pick a gravestone to ask:",

  // fixed
  answerHeading: "Priya's ghost says:",
  answerHint: "Open a source to read the record behind a claim, or ask the ghost another question.",
  citationsLabel: "Citations",
  markerLabel: (n: number): string => `Citation ${n}`,
  openSource: (n: number): string => `Open source for citation ${n}`,

  sourceHeading: (n: number): string => `Source for citation ${n}`,
  sourceLoading: "Rummaging through the archives...",
  // fixed
  sourceFailed: "The spirits could not fetch that record. Try again?",
  sourceQuoteNotFound: "The quote could not be located in the record text. Here is what the ghost cited:",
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

  // Navigation and panels (Requirement 8)
  navLabel: "Main",
  navHome: "Home",
  navHow: "How it works",
  navCase: "Case file",
  back: "Back to the seance",
  howTitle: "How it works",
  howSteps: [
    {
      title: "The record is read and chopped up",
      body: "Commits, pull requests, reviews, issues and docs are ingested once and cut into small chunks. Think of a very patient librarian with a paper shredder.",
    },
    {
      title: "Your question becomes numbers",
      body: "Your question is turned into an embedding on this machine, and the chunks of the record that look most like it come knocking.",
    },
    {
      title: "Claude has to show its work",
      body: "Claude may only answer as a list of claims, each with a chunk id and an exact quote from that chunk. No quote, no claim.",
    },
    {
      title: "The verifier throws things out",
      body: "A strict little verifier checks every quote against the evidence and bins any claim whose quote is not there. If nothing survives, the ghost stays silent and says so.",
    },
  ],
  caseTitle: "Case file",
  caseParagraphs: [
    "Priya Raman is fictional, and so is the Ledgerline codebase she haunts. No real person, company or repository is behind either of them.",
    "The whole record is 31 items: 8 commits, 7 pull requests, 8 reviews, 4 issues and 4 docs.",
    "Nothing in it is real, so please do not file bug reports against Priya.",
  ],

  // Atmosphere (Requirement 7). Decoration text is aria-hidden where it is shown.
  loadingLines: [
    "Rattling chains...",
    "Reading Priya's PR comments in a spooky voice...",
    "Consulting the git blame of the afterlife...",
    "Blowing on the board...",
    "Asking the dead to stop typing 'fixed it'...",
  ],

  whispers: {
    empty: "The dead are patient, but your deadline isn't. Pick a question below.",
    loading: "Keep very still. The spirits are being summoned.",
    answered: "Check the sources. Even ghosts should show their work.",
    abstained: "No record, no answer. Try another question.",
    error: "Even the afterlife has outages. Give it another go.",
    cleared: "A clean slate. Ask the ghost something.",
  },

  // One epitaph per example question, in the same order as examples.ts.
  epitaphs: ["R.I.P. Redis", "Keys of Fate", "Currency Curse", "Ghost of Kafka"],

  riserBubble: "Boo! Almost there...",

  soundOff: "Sound off",
  soundOn: "Sound on",
  soundUnavailable: "Sound is not available here.",
} as const;
