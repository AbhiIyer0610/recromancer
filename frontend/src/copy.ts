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
  // Rollback is the host ghost (the mascot and narrator). He is not Priya.
  heroIntro: "Rollback will fetch Priya's ghost for you.",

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
  // A second line under the fixed sentence. It is not announced by the live region.
  abstainedAside: "Rollback shrugs. Try another question, or pick a gravestone.",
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
      title: "Rollback gathers the notes",
      body: "Rollback, the ledger ghost, gathers every note, commit and review Priya left behind and tears them into small scraps, so nothing hides in the long ones.",
    },
    {
      title: "Your question wakes the pages",
      body: "The scraps that sound most like your question wake up and rattle forward. Everything else keeps sleeping.",
    },
    {
      title: "Only real quotes may speak",
      body: "The ghost may only speak with a quote taken word for word from those pages. No quote, no words.",
    },
    {
      title: "Fakes are banished",
      body: "Any line the ghost cannot back with a real quote is banished. If nothing is left, the spirits stay silent.",
    },
  ],  caseTitle: "Case file",
  caseParagraphs: [
    "Priya Raman is fictional, and so is the Ledgerline codebase she haunts. No real person, company or repository is behind either of them.",
    "The whole record is 31 items: 8 commits, 7 pull requests, 8 reviews, 4 issues and 4 docs.",
    "Nothing in it is real, so please do not file bug reports against Priya.",
  ],

  // Atmosphere (Requirement 7). Decoration text is aria-hidden where it is shown.
  loadingLines: [
    "Rollback is dusting off the old commits...",
    "Rollback is whispering to the pull requests...",
    "Rollback is knocking three times on the issue tracker...",
    "Rollback is blowing on the Ouija board...",
    "Rollback is asking the review comments to speak up...",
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
  epitaphs: ["R.I.P. Redis", "Keys of Fate", "Currency Curse", "Kafka: Silence"],

  riserBubble: "Rollback's on it!",
  boo: "Boo!",

  soundOff: "Sound off",
  soundOn: "Sound on",
  soundUnavailable: "Sound is not available here.",
} as const;
