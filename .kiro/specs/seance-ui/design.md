# Design Document

## Overview

Seance UI is one React page in `frontend/`. It has a question box, a result area that shows one of
five views, and an inline source panel. It talks to two endpoints through one small API client and
keeps no state beyond the current page session.

Design rules that follow from the requirements:

- **Fail closed.** The API client validates every response by hand. Any mismatch is an
  `ApiFailure`, and every `ApiFailure` becomes the friendly error card or source failure message.
  No raw error text, status code, response body or request id ever reaches the DOM.
- **Text only.** Every string from the API is rendered as a React text node. No HTML or Markdown
  renderer exists in the bundle.
- **No decoration with invented data.** The only numbers on the page are the character counter, the
  citation numbers and values from the API.
- **Demo versus production.** The frontend has no demo mode and no feature flags. Demo data is the
  seeded Ledgerline bundle served by the real backend. The built app makes no call except
  `/api/ask` and `/api/evidence/{id}`.

## Stack

React, Vite, strict TypeScript, Vitest, React Testing Library, jsdom, ESLint. Plain CSS with a
tokens file. No router, state library, CSS framework or UI kit.

Small additions beyond that list, all dev-only and named here so they are reviewed (see Open
Questions 1):

- `@testing-library/user-event` for Tab, Enter and Escape tests.
- `@testing-library/jest-dom` for DOM matchers.
- `typescript-eslint`, `eslint-plugin-react-hooks` and `eslint-plugin-jsx-a11y` for lint. The
  jsx-a11y plugin is a static linter, not axe, so it does not conflict with the scope-out of axe.

**Versions are never taken from memory.** Task 1 reads them with `npm view <package> version` and
records them in the "Pinned versions" section at the end of this file. `package.json` uses exact
versions (no `^`). Option names for ESLint flat config, the Vitest `test` block, jsdom setup files
and the Vite proxy are checked against the installed packages in Task 2.

## Layout and import edges

```
frontend/
  index.html  package.json  tsconfig.json  vite.config.ts  eslint.config.js  .gitignore
  src/
    main.tsx            mounts App
    App.tsx             state machine, wires components, owns the live region
    copy.ts             every user-visible string
    examples.ts         the four Example_Questions
    api/
      types.ts          the JSON contract (single types module)
      validate.ts       hand-written validators, return typed values or throw ApiFailure
      client.ts         createApiClient(): askQuestion, getEvidence
    text/
      markers.ts        splitMarkers(answer, citationCount)
      highlight.ts      splitAtQuote(body, quote)
    components/
      Header.tsx  GhostHeader.tsx  QuestionBox.tsx  EmptyState.tsx  LoadingState.tsx
      AnswerCard.tsx  CitationList.tsx  SourcePanel.tsx  AbstainedCard.tsx  ErrorCard.tsx
      ReconstructionLabel.tsx  LiveRegion.tsx
    theme/
      tokens.css        custom properties, hex colours only
      styles.css        layout and component rules
      contrast.ts       pure WCAG contrast functions
    test/
      setup.ts          jest-dom, cleanup
      fixtures.ts       sample ask and evidence bodies
```

Allowed import edges (enforced by ESLint `no-restricted-imports` overrides in Task 2 and checked by
`npm run lint`):

| From | May import |
|---|---|
| `api/types.ts` | nothing |
| `api/validate.ts` | `api/types` |
| `api/client.ts` | `api/types`, `api/validate` |
| `text/*`, `theme/contrast.ts` | nothing |
| `copy.ts`, `examples.ts` | nothing |
| `components/*` | `copy`, `examples`, `text/*`, and type-only imports from `api/types` |
| `App.tsx` | `components/*`, `copy`, `examples`, `api/types` (type-only), type-only `ApiClient` from `api/client` |
| `main.tsx` | `App`, `api/client` (to build the default client), `theme/*.css` |

Forbidden: any `components/*` value import of `api/client` or `api/validate` (the client reaches
components only as props), and any import from `backend/`. Indirect chains are covered because
`api/*`, `text/*` and `theme/contrast.ts` import nothing outside the table.

## API boundary

### types.ts

```ts
export type AskStatus = "answered" | "abstained";

export interface Citation {
  chunk_id: string; item_id: string; quote: string; kind: string;
  author: string; timestamp: string;   // YYYY-MM-DDTHH:MM:SSZ
  url?: string; path?: string;         // exactly one is present
}
export interface AskResponse { status: AskStatus; answer: string; citations: Citation[]; }

export interface EvidenceChunk {
  chunk_id: string; position: number; start_offset: number; end_offset: number; text: string;
}
export interface EvidenceItem {
  item_id: string; kind: string; author: string; timestamp: string; title: string; body: string;
  url?: string; path?: string; references: string[]; chunks: EvidenceChunk[];
}
```

`kind` is typed as `string`, and the badge shows it as text. The UI does not duplicate the
backend's list of kinds, so a new kind cannot break validation.

### validate.ts

`parseAskResponse(value: unknown): AskResponse` and `parseEvidenceItem(value: unknown, expectedId:
string): EvidenceItem`. Both throw `ApiFailure("shape")` on the first problem. Rules:

- Each field has the type above. Unknown extra keys are ignored.
- Strings `chunk_id`, `item_id`, `quote`, `kind`, `author` are non-empty. `timestamp` matches
  `^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$`.
- Exactly one of `url` and `path` is present and is a non-empty string. Both present, neither
  present, `null` and non-string values are mismatches.
- `status` is `answered` or `abstained`. When `answered`, `answer` is non-empty and `citations` has
  at least one entry (Requirement 3.6). When `abstained`, `citations` must still be a valid array.
- Evidence: `item_id` equals `expectedId`; `references` is an array of strings; every chunk has a
  non-empty `chunk_id`, finite integer `position`, `start_offset`, `end_offset`, and string `text`.

### client.ts

```ts
// ApiFailure is defined in api/types.ts (validate.ts must throw it and client.ts imports
// validate.ts, so defining it in client.ts would be circular) and re-exported by client.ts.
export class ApiFailure extends Error {
  readonly reason: "http" | "network" | "timeout" | "shape" | "aborted";
  // message is a fixed string per reason. It never contains response text, URLs or the question.
}
export interface ApiClient {
  askQuestion(question: string, signal?: AbortSignal): Promise<AskResponse>;
  getEvidence(itemId: string, signal?: AbortSignal): Promise<EvidenceItem>;
}
export function createApiClient(options?: { fetch?: typeof fetch; timeoutMs?: number }): ApiClient;
export const REQUEST_TIMEOUT_MS = 45_000;
```

Behavior:

- The default `fetch` is read from `globalThis.fetch` at call time, so tests can inject a mock or
  stub the global. No other code in `src/` calls `fetch`.
- `askQuestion` calls `fetch("/api/ask", { method: "POST", headers: {"Content-Type":
  "application/json"}, body: JSON.stringify({ question }), signal })`. `getEvidence` calls
  `fetch("/api/evidence/" + encodeURIComponent(itemId), { method: "GET", signal })`. Both paths are
  relative.
- Each call creates an internal `AbortController` joined with the caller's signal and a
  `setTimeout(timeoutMs)` that aborts it. The timer is cleared in `finally`. The timer covers
  reading the body, not only the headers.
- Failure mapping: timer fired gives `timeout`; caller signal aborted gives `aborted`;
  `fetch` rejection gives `network`; status other than 200 gives `http`; `response.json()` failure
  or a validator error gives `shape`. The response body is never read for a non-200 status.
- `aborted` means the caller replaced the request. The App ignores it silently. All other reasons
  show the friendly card.
- Tests use Vitest fake timers for the 45 s timeout. No test waits in real time.

## State and components

### App state machine

`App` holds `view` as a discriminated union in `useState` (a reducer added no value here; `empty`
also carries a `focusFirstExample` flag):

`empty` | `loading` | `answered {response}` | `abstained` | `error` | `cleared`

Also in memory only: `draft` (the input text) and `lastQuestion` (a `useRef<string>`). Nothing is
written to `localStorage`, `sessionStorage`, cookies, the URL or the console. Reloading the page
returns to `empty`.

Transitions:

- `submit(q)`: only when not `loading`. Set `lastQuestion = q`, view `loading`, clear the live
  region, call `api.askQuestion(q)`. On success set `answered` or `abstained`. On `ApiFailure` with
  reason other than `aborted`, set `error`. The App aborts any pending ask on unmount.
- `retry`: calls `submit(lastQuestion)`.
- `askAgain`: view `cleared`, which renders an empty Result_Area (only the Reconstruction_Label
  below it), and focuses the Question_Box with the draft kept (Requirement 5.2).
- `tryExample` (from the Abstained_Card): view `empty`, which shows the Example_Questions. Focus
  moves to the first example button, because the activated button is removed from the page.
- Example_Question click: `draft = text`, then `submit(text)`.

Because the Answer_Card owns the Source_Panel (below), a new submit unmounts both, so a stale
source panel cannot remain.

### Components

- **Header / GhostHeader.** Always rendered. An inline SVG ghost (`aria-hidden`, `focusable=false`)
  and `<h1>Recromancer</h1>`. Pure CSS animation for a gentle bob, switched off under
  `prefers-reduced-motion: reduce`. No images, no font files, no external hosts.
- **QuestionBox.** A `<form>`. A `<label>` ("Your question") tied to an `<input type="text"
  maxLength={1000}>`, a character counter `n / 1000` linked with `aria-describedby`, and a submit
  button. The button label is "Ask" normally and "Summoning..." while pending. While pending the
  input and button are `disabled`. Submit by Enter is the native form submit. Submission is blocked
  and the button disabled while `draft.trim().length` is 0 or above 1000. The component exposes
  `inputRef` prop (React 19 passes `ref` to a DOM element directly, so no `forwardRef` is needed).
- **EmptyState.** Tagline, short intro line, the four Example_Questions as buttons in a labelled
  list, and the Reconstruction_Label. The large ghost is in the always-rendered Header. The
  component has a `disabled` prop that disables every example button (unit-tested). During
  loading the Result_Area shows only the Loading_State, so the examples are not on the page and
  cannot be activated; `submit` also ignores calls while a request is pending. This is how
  Requirement 2.4 is met (see Open Question 15).
- **LoadingState.** The text "Summoning..." with `role="status"` omitted (the single live region
  handles announcements). Decorative CSS pulse, off under reduced motion.
- **ReconstructionLabel.** A `<p>` with the label text. The Empty_State renders it. For every other
  view `App` renders it once below the Result_Area. Exactly one label is on the page at any time.
- **AnswerCard.** `<article aria-labelledby>` with heading "Priya's ghost says:", the answer as
  segments from `splitMarkers`, the `CitationList`, and a next-step hint line. It owns the
  `openIndex`, the evidence load state, and the opener element.
- **CitationList.** An `<ol>`. Item n has `id`, `tabIndex={-1}` (so a marker can focus it), the
  number, a kind badge, author, date, a `<blockquote>` with the quote, and an "Open source" button
  whose accessible name includes the number, for example "Open source for citation 2".
- **SourcePanel.** See below.
- **AbstainedCard / ErrorCard.** Fixed copy and buttons. They render no API text.
- **LiveRegion.** See below.

### Answer markers (text/markers.ts)

`splitMarkers(answer: string, citationCount: number): Segment[]` where `Segment = {type: "text",
text} | {type: "marker", n, raw}`. Rules:

- The scan pattern is `\[(\d+)\]`.
- A match is a `marker` only when its digits match `^[1-9]\d{0,2}$` and `n <= citationCount`. Any
  other match (`[0]`, `[01]`, `[1000]`, `[99999999999999999999]`, `[4]` with 3 citations) stays in a
  `text` segment.
- Oracle: concatenating `text` or `raw` of every segment in order equals `answer`. No characters
  are added, removed or reordered.
- Boundary cases for tests: empty answer; marker at start and at end; `[1][2]` adjacent; `[1`;
  `[1]]`; `[[1]]`; `[ 1 ]`; `[1.5]`; `[-1]`; `[0]`; `[01]`; n equal to the count; count + 1;
  count 0; very long digit strings; repeated `[1] [1]`; non-ASCII text around markers.
- Each marker renders as `<button type="button" aria-label="Citation n">[n]</button>`. Activating
  it focuses the matching `CitationList` item through a ref array held by the AnswerCard.

### Dates

The date shown is the first 10 characters (`YYYY-MM-DD`) of the validated UTC timestamp. No
`Date`, `Intl` or locale code runs, so output does not depend on the user's time zone.

### Source panel and highlighting

`SourcePanel` is an inline `<section role="region" aria-labelledby>` rendered under the
Answer_Card, not a modal and not a library. States: `loading`, `loaded {item, quote}`, `failed`.

- Opening: the citation's Open button calls `onOpen(index, buttonElement)`. The AnswerCard stores
  the element, aborts any earlier evidence request, calls `api.getEvidence(item_id)` from an event
  handler (no effect, so React StrictMode cannot double-fire it), and moves focus to the panel
  heading (`tabIndex={-1}`) when the panel appears.
- Loaded: title (heading), author, `YYYY-MM-DD` date, the `url` or `path` in a `<code>` element as
  text (never an `<a>`), and the body in a `<pre>`-style block (CSS `white-space: pre-wrap`).
- Highlight (`text/highlight.ts`): `splitAtQuote(body, quote)` is whitespace-tolerant, because the
  backend verifier accepts a quote after whitespace normalisation, so a quote can span a line wrap
  in the body. Algorithm:
  1. `q = collapse(quote.trim())`, where `collapse` replaces every run of JS `\s` characters with
     one space. If `q` is empty, return `null`.
  2. Build `c`, the body with every whitespace run collapsed to one space (the body is not
     trimmed), plus an index map from each character of `c` to its offset in the original body.
  3. Find the first `c.indexOf(q)` (no regular expression, so no escaping issues). If absent,
     return `null`.
  4. Map back: the start is the map entry of the first matched character; the end is the map entry
     of the last matched character plus 1. Both ends are non-whitespace because `q` is trimmed, so
     `match` never starts or ends with whitespace.
  5. Return `before`, `match`, `after` sliced from the ORIGINAL body. `match` is the original span
     and may contain line breaks, tabs or repeated spaces.
  Oracle: when non-null, `before + match + after === body` and `collapse(match) ===
  collapse(quote.trim())`. The test uses `quote.trim()` because the quote is trimmed first;
  for an untrimmed quote the two forms differ only by the leading or trailing space. When null,
  the quote is all whitespace or `collapse(quote.trim())` is not a substring of `collapse(body)`.
  Boundary cases: quote at start, at end, equal to the whole body, repeated (first occurrence
  wins), empty quote, all-whitespace quote (null), leading and trailing whitespace in the quote
  (trimmed, same result as the trimmed quote), absent quote, quote longer than the body, quote
  containing regular-expression characters (`.*[(`), case difference (no match), non-ASCII quote,
  quote with a newline where the body has a space, quote with single spaces where the body has a
  newline, a double space or a tab, a body with leading whitespace, a quote that spans a
  `\r\n` line break, and a quote whose first match overlaps a later partial match. The panel
  renders `before`, `<mark>{match}</mark>`, `after` as three text nodes.
- No match: the body renders without `<mark>`, and the quote shows above it in a
  `<blockquote>` as text (Requirement 4.4).
- Failed (any `ApiFailure` other than `aborted`, including 404): the text "The spirits could not
  fetch that record. Try again?" and a Retry button that repeats the same request.
- Close: a "Close" button and the Escape key (a `keydown` listener on `document` that exists only
  while the panel is open). Closing focuses the stored opener element. If the opener is no longer
  in the document, focus goes to the matching `CitationList` item.
- Stale responses: each open creates a new `AbortController`. A response whose controller was
  aborted (a newer open, a close, or unmount) is ignored.

### Live region

`LiveRegion` is one always-mounted `<div role="status" aria-live="polite" aria-atomic="true"
class="visually-hidden">`. `App` owns its text. It is cleared on submit and set when a card
appears:

- answered: the heading and answer text, for example "Priya's ghost says: <answer>"
- abstained: the abstention text
- error: the error text

It is the only live region. Cards themselves carry no `aria-live` and no `role="alert"`, which
prevents double announcements. The Source_Panel does not announce, because focus moves into it.

## Copy (copy.ts)

All user-visible strings are exported constants in `copy.ts`, grouped by view. Components import
them and contain no literal user-facing text. Strings fixed by the requirements, character for
character (ASCII apostrophe and three ASCII dots):

| Key | Text |
|---|---|
| `tagline` | Their code lives on. So does their reasoning. |
| `reconstructionLabel` | A reconstruction from the record, never the person |
| `loading` and pending button | Summoning... |
| `answerHeading` | Priya's ghost says: |
| `abstained` | The spirits are silent. Nothing in the record answers that. |
| `abstainedExample` / `abstainedAgain` | Try an example / Ask again |
| `error` | Something went bump in the night. Try again? |
| `retry` | Retry |
| `sourceFailed` | The spirits could not fetch that record. Try again? |

Other strings (field label "Your question", placeholder, intro line, submit "Ask", "Open source
for citation n", "Close", source loading text, next-step hint under an answer) are chosen in Task 4
and following, in the ghost-guide tone: playful, short, always pointing to one next action. No
string claims feelings, opinions or private facts for the person. Copy is reviewed by the user in
Task 12.

## Example questions (examples.ts)

Four exported constants in one file, in this order:

1. `Why did Priya remove the Redis balance cache?`
2. `Why do the posting endpoints require an Idempotency-Key header?`
3. `What was Priya's objection to the multi-currency ledger RFC?`
4. `Why did the team choose Kafka for event streaming?`

The first three are written from the Ledgerline fixtures (PR 142 "Remove the Redis balance cache",
issue 233 and PR 149 on the `Idempotency-Key` header, and the multi-currency RFC and Priya's review
objection). A text search of the fixtures finds no mention of Kafka, so the fourth should abstain.
Whether the live system answers and abstains as expected is **not** verified by this spec's tests
(they use mocked responses). See Risk 2 and Task 12.

## Theme

`theme/tokens.css` holds custom properties with 6-digit hex values only (no `rgb()`, `hsl()` or
named colours, so the contrast test can parse them): `--bg`, `--surface`, `--surface-raised`,
`--text`, `--text-muted`, `--accent`, `--accent-text`, `--border`, `--focus`, `--danger-text`,
`--button-bg`, `--button-text`, `--button-border`, `--primary-bg`, `--primary-text`, `--mark-bg`,
`--mark-text`, `--badge-bg`, `--badge-text` (see Open Question 16).
`styles.css` uses only these tokens for colour. `:root { color-scheme: dark; }`. System font stack
only. Direction: near-black blue-violet backgrounds, pale text, one ghost-green or violet accent.

`theme/contrast.ts` exports `hexToRgb`, `relativeLuminance` and `contrastRatio(a, b)` using the
WCAG 2.x formulas. `contrast.test.ts` loads `tokens.css` as a string (`import css from
"./tokens.css?raw"`, which needs `test.css.include`, see Open Question 18), parses `--name: #rrggbb;` pairs, and asserts:

| Pair (foreground on background) | Minimum |
|---|---|
| `--text` on `--bg`, `--surface`, `--surface-raised` | 4.5 |
| `--text-muted` on `--bg`, `--surface`, `--surface-raised` | 4.5 |
| `--accent-text` on `--bg`, `--surface`, `--surface-raised` | 4.5 |
| `--danger-text` on `--bg`, `--surface` | 4.5 |
| `--button-text` on `--button-bg` | 4.5 |
| `--primary-text` on `--primary-bg` | 4.5 |
| `--badge-text` on `--badge-bg` | 4.5 |
| `--mark-text` on `--mark-bg` | 4.5 |
| `--button-border` and `--primary-bg` on `--bg`, `--surface`, `--surface-raised` (button boundary) | 3.0 |
| `--border` on `--bg`, `--surface`, `--surface-raised` | 3.0 |
| `--focus` on `--bg`, `--surface`, `--surface-raised`, `--button-bg` | 3.0 |

The test also checks the function itself: black on white is 21, equal colours give 1, and the
ratio is symmetric. It fails if a required token is missing or not a 6-digit hex value, so a token
cannot silently drop out of the check.

Focus styling: `styles.css` sets `:focus-visible { outline: 3px solid var(--focus); outline-offset:
2px; }` and never sets `outline: none` or `outline: 0`. Animations are wrapped so they stop under
`@media (prefers-reduced-motion: reduce)`.

## Hygiene test (src/hygiene.test.ts)

Reads every file under `src/` and `index.html` as raw text using `import.meta.glob(..., { query:
"?raw", eager: true })`, so no Node typings are needed. Excludes `*.test.ts(x)` and `test/`. Fails
when it finds:

- `dangerouslySetInnerHTML`, `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`
- `http://` or `https://` (the proxy target lives in `vite.config.ts`, outside `src/`)
- `fetch(`, `XMLHttpRequest`, `WebSocket`, `EventSource`, `sendBeacon` anywhere except
  `api/client.ts`
- `console.`, `localStorage`, `sessionStorage`, `document.cookie`, `indexedDB`
- key-like strings: `sk-[A-Za-z0-9_-]{10,}`, `AKIA[0-9A-Z]{16}`, a 40-or-more-character run of
  `[A-Za-z0-9+/=_-]` with no whitespace, and `(api[_-]?key|secret|password|bearer)\s*[:=]`
  (case-insensitive). The word "Idempotency-Key" and the phrase "idempotency keys" do not match any
  of these.
- `@import`, `@font-face` or `url(` anywhere in CSS (Open Question 17)
- `styles.css` lacking a `:focus-visible` rule, or containing `outline: none` or `outline: 0`

It also asserts that the checker works: a small table of known-bad strings is run through the same
matcher functions and each must be flagged, so the test cannot pass by matching nothing.

## Atmosphere (Requirement 7)

Everything here is decoration or sound. It uses CSS, inline SVG and WebAudio only. It adds no npm
dependency, image, font, `url()`, host, storage or network call. Every decoration is
`aria-hidden="true"` and `focusable="false"` (SVG) and repeats no information that is not in text
elsewhere on the page.

### New files and import edges

```
src/motion.ts                 prefersReducedMotion(), usePrefersReducedMotion()   (imports react only)
src/audio/sound.ts            createSoundController()                              (imports ../motion)
src/components/ouija.ts       board geometry and spelling constants (pure, no imports)
src/components/OuijaBoard.tsx  Ghosts.tsx  Atmosphere.tsx  WhisperRow.tsx  SoundToggle.tsx
src/test/fakeAudio.ts         FakeAudioContext for tests
```

`components/*` may import `motion`, `audio/sound` (types and the controller) and `ouija`. `audio/*`
and `motion.ts` import nothing from `components`, `api` or `App` (ESLint `no-restricted-imports`
override added in Task 16). `api/*` is untouched.

### New tokens (tokens.css, six-digit hex)

`--amber` (candle glow and flame, epitaph text, planchette, board lines), `--board-bg`,
`--board-text`, `--fog`, `--tombstone-bg`. The mint accent stays the one interactive accent; amber
is used only for glows and decoration. Contrast pairs are added to `contrast.test.ts` (see the
table below). Fog is checked at full strength, which is the worst case for text over it.

| Pair | Minimum |
|---|---|
| `--text`, `--text-muted`, `--accent-text`, `--amber` on `--fog` | 4.5 |
| `--amber` on `--bg`, `--surface`, `--surface-raised` | 4.5 |
| `--board-text` on `--board-bg` | 4.5 |
| `--amber` on `--board-bg` (board lines, planchette) | 3.0 |
| `--button-text`, `--text-muted`, `--amber` on `--tombstone-bg` | 4.5 |
| `--button-border` on `--tombstone-bg` | 3.0 |

### Ouija loading view (7.1 to 7.4, 7.13)

`LoadingState({ reducedMotion })` renders, in order:

1. `div.ouija-stage[aria-hidden]` with `div.ouija-board-wrap` (the creaking board) holding the SVG
   board, and `RisingGhost` positioned at the bottom of the stage.
2. `p.loading` with the text "Summoning..." (not hidden; it keeps the class `loading` that the
   existing tests use).
3. `p.loading-line[aria-hidden]` with the current Loading_Line.

Board (`OuijaBoard`, viewBox 360 by 250): rounded rectangle (`rx` 36), a second inset outline,
sun glyph and YES at the top left, moon glyph and NO at the top right, letters A to M on an outer
arc (radius 128, angles -158 to -22 degrees, centre 180,196), letters N to Z on an inner arc
(radius 94, angles -152 to -28), GOODBYE at the bottom centre. Letter positions are computed once
in `ouija.ts` from those numbers. All text is `<text>` inside the SVG.

Planchette: a teardrop with a window drawn around its origin, in `g.planchette` with
`data-letter` and an inline `transform: translate(x px, y px)`. CSS `transition: transform 450ms`
makes it glide. React state `step` advances every 700 ms (`STEP_MS`) with `setInterval`. The
sequence is `"HELLO STRANGER "` (15 steps, the final space is the rest position at 180,178, which
is also what the space between the words uses), then it loops. With `reducedMotion` there is no
interval and the planchette stays at rest.

Creak: the wrapper has `animation: creak 16s steps(4, end) infinite`. Keyframes hold the board
still for about 18 percent of the cycle, then jump to the next angle within 2 percent: 0, 5, -3, 8,
-8, back to 0 degrees. The angle never exceeds 8 degrees either way.

Rising ghost: a small SVG ghost with `animation: rise 7s ease-in-out infinite`. It starts below
the stage (clipped by `overflow: hidden`), rises, wobbles by plus or minus 4 degrees, then fades.

Loading_Line list, in this order, kept in `copy.loadingLines`; the index advances every 2000 ms
(`LINE_MS`) and wraps. It starts at the first line each time the view mounts, with no randomness,
so tests are deterministic.

1. Rattling chains...
2. Reading Priya's PR comments in a spooky voice...
3. Consulting the git blame of the afterlife...
4. Blowing on the board...
5. Asking the dead to stop typing 'fixed it'...

Both intervals are cleared on unmount (tested with `vi.getTimerCount()`).

### Empty state (7.5)

`EmptyState` becomes: `div.empty-hero` (a `CandleGhost` on the left, tagline and intro on the
right), the examples heading, then the example list. `CandleGhost` is a larger SVG ghost with one
raised arm holding a candle; the flame and two concentric glow circles flicker with
`animation: flicker 2.4s ease-in-out infinite alternate` (opacity between 0.75 and 1), and the
whole group floats with the same `bob` rhythm as the header ghost (4 s).

`Atmosphere` is rendered once by `App` as `div.atmosphere[aria-hidden]`: three fog layers (large
radial gradients from `--fog` to `transparent`, `opacity` 0.5 or less, drifting sideways with
`animation: drift-a|b|c` of 38 s, 52 s and 67 s, `alternate`) and one vignette layer. It is
`position: fixed`, `pointer-events: none`, behind `.app` (`z-index: 0` against 1). It is visible in
every view, including loading.

Tombstones: each `li.tombstone` holds `span.epitaph[aria-hidden]` above the existing `button`. The
button text stays exactly the Example_Question, so its accessible name is unchanged. The button has
a rounded top (`border-radius: 2.5rem 2.5rem 0.5rem 0.5rem`) and `--tombstone-bg`. The list is a
two-column grid so the empty view still fits in 1280 by 720.

Epitaphs (in `copy.epitaphs`, same order as the examples): "RIP Redis cache", "Here lies the
double-posted webhook", "Multi-currency RFC: a spirited debate", "Kafka: not buried here". They
are word play on topics that are in the record (or, for Kafka, not in it) and state no feelings
or opinions of the person.

### Answer, abstained and error cards (7.6, 7.7)

- Answer: `AnswerCard` article gets `position: relative` and `animation: settle 1s ease-out`
  (opacity 0 to 1, `translateY(10px)` to 0, a small scale overshoot). `PeekingGhost` is a small SVG
  (head dome and two hands, 4 rem by 2.5 rem) placed with `top: -2.4rem; right: 1.5rem` so its
  hands sit on the card's top edge. The ghost is drawn only above the edge, so it never needs to
  go behind the card.
- Abstained: `ShrugGhost` (arms up, flat mouth, a small question mark) to the left of the existing
  text and buttons.
- Error: `KnockedCandleGhost` (wide eyes, round mouth, a candle lying on its side, a thin smoke
  wisp that fades with `animation: smoke 3s ease-in-out infinite`) to the left of the existing text
  and button.

### Whisper_Line (7.8)

`WhisperRow` renders `p.whisper` and, in the same row, the Sound_Toggle. It sits directly after the
Question_Box, so tab order is: input, submit, Sound_Toggle, then the result. The line is guidance
text and is not hidden from assistive technology. Lines (in `copy.whispers`):

| View | Line |
|---|---|
| empty | The dead are patient, but your deadline isn't. Pick a question below. |
| loading | Keep very still. The spirits are being summoned. |
| answered | Check the sources. Even ghosts should show their work. |
| abstained | No record, no answer. Try another question. |
| error | Even the afterlife has outages. Give it another go. |
| cleared | A clean slate. Ask the ghost something. |

### Sound (7.9 to 7.12)

`createSoundController(options)` in `audio/sound.ts`:

```ts
type SoundName = "creak" | "whoosh" | "chime" | "thump";
interface SoundController {
  readonly supported: boolean;      // an AudioContext class exists (looked up when read)
  isOn(): boolean;                  // the user's choice AND not reduced motion
  turnOn(): boolean;                // call from a click handler; creates the AudioContext
  turnOff(): void;                  // stops every sound, keeps the context
  play(sound: SoundName): void;     // no-op unless on, supported and not reduced motion
  stopAll(): void;
  dispose(): void;                  // stops everything, closes the context, back to off
  subscribe(listener: () => void): () => void;
}
options: { audioContext?: (new () => AudioContext) | null; reducedMotion?: () => boolean; random?: () => number }
```

- Nothing is created at import or at construction. The context is created only inside `turnOn()`.
- `App` creates the controller once (`useState` initialiser) and reads `isOn()` with
  `useSyncExternalStore(subscribe, isOn)`, so the toggle label always reflects the controller. When
  reduced motion is on, `isOn()` is false, so the label reads "Sound off" without any effect that
  sets state.
- Master gain 0.4 into the destination; each sound peaks at 0.05 to 0.12 before that, so the
  loudest sound reaches 0.048 of full scale.
- Every playing sound is tracked. `stopAll()` stops and disconnects each one. A sound removes
  itself when it ends. `play`, `stopAll` and `dispose` never throw (WebAudio errors are swallowed
  inside the module with no logging).
- `dispose()` is idempotent and returns the controller to its initial off state, so React
  StrictMode's mount, cleanup, mount sequence cannot leave it broken.

| Sound | Played when | Synthesis | Peak gain |
|---|---|---|---|
| creak | a question is submitted | sawtooth 70 to 130 Hz with random jitter, band-pass 400 to 1400 Hz sweep, about 1 s | 0.05 |
| whoosh | the answer is an abstention | 1.2 s of white noise, band-pass sweep 300 to 1200 Hz and back | 0.06 |
| chime | an answer arrives | two sines at 880 and 1318.5 Hz, exponential decay over 0.9 s | 0.05 |
| thump | an error card appears | sine 110 to 45 Hz over 0.25 s, decay by 0.35 s | 0.12 |

When a request settles, `App` calls `stopAll()` (ends the creak) and then plays the result sound.
On unmount `App` calls `dispose()`.

`SoundToggle`: a `button` whose visible text and accessible name are "Sound off" or "Sound on" (the
name states the current state; there is no `aria-pressed`, to avoid saying it twice). A small
decorative speaker icon is `aria-hidden`. It is `disabled` when `!supported` or when reduced
motion is on, and then `aria-describedby` points to a visually hidden text "Sound is not available
here."

### Reduced motion (7.13)

`usePrefersReducedMotion()` uses `useSyncExternalStore` on `matchMedia("(prefers-reduced-motion:
reduce)")` and returns false when `matchMedia` does not exist (jsdom). CSS: the existing
`@media (prefers-reduced-motion: reduce)` block already removes every `animation` and
`transition`, which stops the creak, bob, fog drift, flicker, rise, settle and the planchette's
glide. JavaScript adds: the planchette interval does not run, the sound controller refuses to
turn on, and the toggle is disabled. The rotating Loading_Line is only text, and keeps rotating.

### Flash safety (7.14)

No element changes brightness faster than once per second. A test reads `styles.css` and checks
that every `animation` and `animation-duration` value, outside the reduced-motion block, has a first
time value of at least 1 s. JavaScript-driven changes are the planchette (every 700 ms, a move and
not a brightness change) and the Loading_Line (every 2 s).

### Tests for the atmosphere

| Req | Test |
|---|---|
| 7.1 | `OuijaBoard.test` (A to Z, YES, NO, GOODBYE, sun, moon); `LoadingState.test` (planchette spells H E L L O, rest, S T R A N G E R and loops, using fake timers) |
| 7.2 | `styles.test` (every `rotate(...)` in the `creak` keyframes is within 8 degrees) |
| 7.3 | `LoadingState.test` (line 1 at start, line 2 after 2000 ms, wraps after five lines, interval cleared on unmount) |
| 7.4 | `LoadingState.test` ("Summoning..." found by text and not inside an `aria-hidden` element; the stage, line and every SVG are `aria-hidden`); `App.test` (no ghost SVG without `aria-hidden`) |
| 7.5 | `EmptyState.test` (candle ghost, epitaph above each button, button name equals the example, epitaph hidden); `App.test` (atmosphere layer is `aria-hidden`) |
| 7.6 | `AnswerCard.test` (peeking ghost present and hidden, content unchanged, class `settle`) |
| 7.7 | `AbstainedCard.test` (shrug ghost hidden, fixed texts unchanged, same for the error card) |
| 7.8 | `App.test` (Whisper_Line per view) |
| 7.9 | `App.test` (default "Sound off", click gives "Sound on", name checked with `getByRole`, focus ring rule in `styles.test`, no storage calls) |
| 7.10, 7.11 | `sound.test` (no context before `turnOn`, one context after, creak starts oscillators, chime on answer, thump on error, whoosh on abstention, every source stopped by `stopAll`, `dispose` closes, gain stays low, no audio element or fetch); `App.test` (stops on unmount) |
| 7.12 | `sound.test` and `App.test` (no `AudioContext` gives a disabled toggle and no throw; reduced motion gives a disabled toggle and `turnOn()` false) |
| 7.13 | `LoadingState.test` (reduced motion: planchette stays at rest, no stepping); `styles.test` (the reduced-motion block exists and sets `animation: none` and `transition: none`) |
| 7.14 | `styles.test` (every animation duration at least 1 s) |
| 7.15 | `hygiene.test` (no console, storage, hosts, `url()`); `package.test` (dependencies and devDependencies equal the pinned lists) |
| 7.16 | `contrast.test` (new pairs) |

## Haunted shell (Requirement 8)

The visual target is `reference/preview.html` (three scenes: home, loading, answer; its CSS is the
layout reference) and the screenshots beside it. The art is the kit in `src/art/HalloweenArt.tsx`
and the scenery and keyframes in `src/theme/halloween.css`. The kit is used as delivered, with two
edits that the spec requires (see Open Questions 33 and 34). Nothing is redrawn.

This section replaces the art and layout of the "Atmosphere" section: the board, planchette
stepping, rising ghost, candle ghost, fog layers, tombstone epitaphs, card ghosts and the 1-second
animation rule. The sound controller, the reduced-motion hook, the Whisper_Line text, the
Loading_Line list and the contrast rules of that section stay.

### Files

```
src/art/HalloweenArt.tsx           kit (unchanged)
src/theme/halloween.css            kit (two edits)
src/theme/tokens.css               merged tokens, six-digit hex only
src/theme/styles.css               layout and components, tokens only, no colour literal
src/components/Backdrop.tsx        sky, stars, two fog layers, spotlight element, Scenery
src/components/Scenery.tsx         the fixed kit pieces
src/components/Floaters.tsx        roaming ghosts and bats
src/components/floaterRules.ts         pure: nextSpawn, delayFor, caps and ranges
src/spotlight.ts                   useSpotlight(ref, enabled)
src/components/NavBar.tsx          brand, Home, How it works, Case file, children (Sound_Toggle)
src/components/HowItWorks.tsx  CaseFile.tsx  PanelFrame.tsx
src/components/Hero.tsx            large ghost, h1, tagline, chip (the label)
src/components/EmptyState.tsx      stones title and the four TombstoneButtons
src/components/TombstoneButton.tsx li with the epitaph and the button
src/components/OuijaLoading.tsx    kit board, "Summoning...", joke, two Risers
src/text/lines.ts                  splitLines(answer)
```

Deleted: `Atmosphere.tsx`, `Ghosts.tsx`, `GhostHeader.tsx`, `Header.tsx`, my `OuijaBoard.tsx`,
`ouija.ts`, `LoadingState.tsx` and their tests. Import edges: `art/*` imports nothing;
`floaterRules.ts` and `text/lines.ts` import nothing; components may import `art/*`, `motion`,
`spotlight`, `audio/sound` (types only) and `copy`; `spotlight.ts` imports react only.

### Colours: literals and tokens

Decorative colours (sky, scenery, ghost bodies, glows, the planchette) are literals in
`halloween.css` and `HalloweenArt.tsx` and are not text, so they are outside the contrast test.
Every text, border and focus colour comes from `tokens.css`, and so do the backgrounds that sit
under text. `styles.css` contains no colour literal; glows and translucent panels use
`color-mix(in srgb, var(--token) N%, transparent)`. A test enforces that.

The `:root` block of `halloween.css` is merged into `tokens.css` (kit names kept: `--night-0`,
`--night-1`, `--night-2`, `--ink`, `--muted`, `--pumpkin`, `--pumpkin-deep`, `--candle`, `--slime`,
`--violet`, `--blood`, `--stone`). `--display` is a font stack, not a colour, so it lives in the
non-colour `:root` of `styles.css` (the contrast parser accepts only six-digit hex in
`tokens.css`). Added tokens, each from a value in the preview unless noted:

| Token | Value | Used for |
|---|---|---|
| `--sky-glow` | #472a72 | worst-case sky colour behind text (the top-right glow of the sky) |
| `--peach` | #ffd9a8 | current nav button text, marker text |
| `--lilac` | #d6caff | badge text |
| `--danger` | #ffb3a7 | error card text (kept from the earlier theme) |
| `--card-top`, `--card-bottom` | #2a1a4a, #170e2b | answer, abstained, error and source cards |
| `--field-bg` | #150d29 | the question input |
| `--cite-bg` | #120a22 | citation rows |
| `--badge-bg` | #2f2160 | kind badge |
| `--mark-bg` | #4a2b44 | marker buttons, and the quote highlight text pair |
| `--stone-top`, `--stone-bottom` | #4a4570, #3d3960 | tombstone buttons (top darkened, Open Question 35) |
| `--stone-edge` | #a8a2d0 | tombstone border (raised from #8f89bb, which was 2.72:1 on the stone) |
| `--edge` | #7b66b8 | nav button and citation borders (raised, Open Question 35) |
| `--primary-top` | #ffa63d | Ask button gradient top (bottom is `--pumpkin-deep`) |
| `--ink-dark` | #2a1100 | text on the Ask button and on the highlighted quote |
| `--seal` | #c2263a | citation number seal (solid, Open Question 35) |
| `--white` | #ffffff | seal number |

`--violet` is raised from #6a4cc2 to #7a5cd6 so that the input border reaches 3:1 (Open Question 35).

Contrast pairs added to `contrast.test.ts` (4.5 for text, 3.0 for borders and the focus ring):

| Pair | Min |
|---|---|
| `--ink`, `--muted`, `--slime`, `--candle` on `--night-0`, `--night-1`, `--night-2`, `--sky-glow` | 4.5 |
| `--ink`, `--muted`, `--slime` on `--card-top`, `--card-bottom`, `--cite-bg` | 4.5 |
| `--pumpkin` on `--night-0`, `--night-1`, `--card-top`, `--card-bottom` | 4.5 |
| `--ink`, `--candle` on `--stone-top`; `--ink` on `--stone-bottom` (disabled stones use `--ink` too) | 4.5 |
| `--ink`, `--muted` on `--field-bg` | 4.5 |
| `--peach` on `--night-2` and `--mark-bg`; `--lilac` on `--badge-bg`; `--danger` on `--card-top`, `--card-bottom` | 4.5 |
| `--ink-dark` on `--primary-top`, `--pumpkin-deep`, `--pumpkin`; `--white` on `--seal` | 4.5 |
| `--edge` on `--night-0`, `--night-2`, `--card-top`, `--card-bottom` | 3.0 |
| `--violet` on `--night-0` and `--field-bg`; `--stone-edge` on `--night-0`, `--stone-top` | 3.0 |
| `--pumpkin` on `--night-0`, `--card-top`; `--pumpkin-deep` on `--night-0`; `--blood` on `--night-0`, `--card-bottom`; `--stone` on `--night-0` | 3.0 |
| `--slime` (focus ring and cite button border) on `--night-0`, `--night-1`, `--night-2`, `--sky-glow`, `--card-top`, `--card-bottom`, `--field-bg`, `--cite-bg`, `--stone-top`, `--stone-bottom` | 3.0 |

The Spotlight lightens the sky by at most 11 percent toward amber. It is not modelled in the test
(Open Question 36).

### Components and behaviour

- **Backdrop** renders, inside one `div[aria-hidden]` that is not a containing block: `.sky`, `.stars`
  (60 stars from a seeded generator, so the markup is the same on every render), `.fog`, `.fog.two`,
  `.spotlight` and `Scenery`. All are the kit's fixed layers, `pointer-events: none`.
- **Scenery** renders the kit pieces as in the preview: Moon, two Cobwebs, DeadTree, three
  Tombstones, two Pumpkins, two Candles, one Cauldron (all `.rail` except moon and webs, so they
  hide below 1100 px) and two Spiders on threads. Wrapper `div`s carry the kit class names.
- **Floaters**: described next.
- **NavBar** is a `nav[aria-label="Main"]` with the brand `button` (Ghost plus the name
  "Recromancer", no `aria-current`), three `button.navbtn` ("Home", "How it works", "Case file")
  where the current Page has `aria-current="page"`, a spacer, and `children` (the Sound_Toggle).
  The brand button uses the Display_Font.
- **Pages**: App holds `page: "home" | "how" | "case"` beside the existing `view`. `goHome()` aborts
  the pending request, resets `pending`, stops sound, clears the announcement, sets `view` to
  `empty` and `page` to `home`. "How it works" and "Case file" set `page` and remember the clicked
  button; Back sets `page` to `home` without touching `view`, and returns focus to that button. A
  panel moves focus to its heading when it opens.
- **PanelFrame** is `section.card.panel` with an `h1` (`tabIndex=-1`, the Display_Font), the
  content, and the "Back to the seance" button. Copy lives in `copy.ts` (`howSteps`, `caseParagraphs`).
- **Hero** (Empty_State only): `Ghost` in `.hg`, `h1` ("Who you gonna call?" and `em` "Priya's
  ghost." in `--slime`), the tagline, and the label chip. It renders the Reconstruction_Label, so the
  Empty_State has no footer label.
- **Headings**: the Hero `h1` in the Empty_State, a visually hidden `h1` "Recromancer" in the other
  Home views, and the panel `h1` in How it works and Case file. The examples heading, the answer
  heading and the panel sections are `h2`.
- **Footer**: `p.foot` with the label, shown in every view except the Empty_State.
- **TombstoneButton**: `li.stone-item` containing `span.epi[aria-hidden]` (positioned above the
  text) and `button.stone` whose text is exactly the question. Hover and focus-within lift the whole
  `li`. Epitaphs (copy.epitaphs): "R.I.P. Redis", "Keys of Fate", "Currency Curse", "Ghost of Kafka".
- **OuijaLoading**: `section.stage` with the kit `OuijaBoard` in `.ouija` (its keyframes spell
  H E L L O, YES, S T R A N G E R and creak the board), `p.say` "Summoning..." (not hidden),
  `p.joke[aria-hidden]` with the current Loading_Line (index advances every 2000 ms, starts at the
  first line, cleared on unmount), and two `div.riser[aria-hidden]` (`Ghost` with the bubble "Boo!
  Almost there...", and `GhostBoo`). The `.stage` decoration wrapper around the board is
  `aria-hidden`. No timers other than the joke interval.
- **AnswerCard**: `article.card` (class `settle`), `Cobweb` in `.web`, two peeking ghosts
  (`.peek`, `.peek-b`), the heading, the answer as `splitLines` spans (`span.line`, each with
  `--i`, fade delay 450 ms apart, `animation-fill-mode: backwards` so that removing the animation
  shows everything at once), markers styled as the preview's `.mk`, the citation rows (`.cite` with a
  `.seal` number, meta, quote, "Open source for citation n"), and the Source_Panel as before.
- **AbstainedCard**: `GhostWink` (the shrug) beside the fixed text and the two buttons. **ErrorCard**:
  `Ghost` beside `Candle` rotated 80 degrees (class `toppled`), the fixed text and Retry.
- **Whisper_Line**: unchanged text (copy.whispers) under the question box.

### Floaters (pure core)

`floaterRules.ts` exports `MAX_GHOSTS = 3`, `MAX_BATS = 2`, `MIN_DELAY_MS = 6000`, `MAX_DELAY_MS = 14000`,
`delayFor(random)` and `nextSpawn(active, random, id): { delayMs, floater | null }`.

Oracle: `delayMs` is an integer from 6000 to 14000 inclusive; a returned floater never takes its kind
above its cap (so the active set never exceeds 3 ghosts and 2 bats); `floater` is null only when both
caps are full; `top` is 6 to 72 percent, ghost width 44 to 84 px and lifetime 24 to 38 s, bat width
40 to 70 px and lifetime 14 to 22 s. Boundaries: `random` returning 0 and 0.999999, both caps full,
only one cap full (the other kind is chosen), empty set. `random` values are clamped below 1.

`Floaters({ random? })`: when `usePrefersReducedMotion()` is true it renders nothing and sets no
timer. Otherwise one `setTimeout` chain: wait `delay`, then if `document.hidden` do not spawn and
wait for `visibilitychange`; else add the floater, schedule its removal after `seconds` + 500 ms, and
schedule the next spawn. A `visibilitychange` to hidden clears the spawn timer; to visible schedules
a new one. The component clears every timer and listener on unmount. Ghosts sit in
`div.sail > div.floater > svg` (the kit's drift and fade inside a sideways crossing in
`styles.css`: `sail` and `sail-back`, transform only); bats use the kit's `.bat` with one
iteration. Everything is inside `div.floaters[aria-hidden]` (kit: fixed, `pointer-events: none`).

### Spotlight

`useSpotlight(ref, enabled)` listens to `pointermove` on `window` (passive). The handler stores the
latest coordinates and, if no frame is pending, calls `requestAnimationFrame`; the frame callback
writes `--mx` and `--my` (px) on the `.spotlight` element with `style.setProperty` and clears the
pending flag. There is no React state. The listener and any pending frame are removed on cleanup.
When `enabled` is false (reduced motion) nothing is registered and the kit's static default stays.

### Font

`@fontsource/creepster` 5.3.0, license OFL-1.1 (from `npm view`), ships
`files/creepster-latin-400-normal.woff2` (28.1 kB) and `latin-400.css` (270 bytes; verified with
`npm pack --dry-run`). `main.tsx` has `import "@fontsource/creepster/latin-400.css"`: a JavaScript
import that Vite bundles; the package's CSS refers to its own local woff2, which Vite emits into
`dist/assets`. There is no CSS `@import` and no remote URL. `--display` keeps the kit's fallback
stack (`"Creepster","Chiller","Papyrus",Georgia,"Times New Roman",serif`); body text stays in
system fonts. `frontend/THIRD_PARTY.md` names the package, version, license and copyright line
copied from the package's `LICENSE` file.

### Layout (from the preview)

`.shell` is `position: relative; z-index: 3; max-width: 1080px; margin: 0 auto; padding: 0 24px
220px` (the bottom padding keeps content clear of the Risers). The nav is sticky with a fading
backdrop. The hero is a flex row (128 px ghost, text); the ask form is a flex row (field, Ask
button 62 px high); the tombstones are a four-column grid; the cards use the pumpkin border and glow.
Below 700 px the hero, tombstones and nav wrap into one column. z-order: sky and stars 0; fog and
Scenery 1; Spotlight and Floaters 2; shell 3; Risers 4; nav 6 (inside the shell).

### Tests for Requirement 8

| Req | Test |
|---|---|
| 8.1 | `css.test` (fixed layers, `.shell` max width 1080 px, kit breakpoint `max-width: 1099.98px` for `.rail`) |
| 8.2, 8.4 | `NavBar.test` (names, order, one `aria-current`, Tab order, Enter and Space) |
| 8.3, 8.5 | `App.nav.test` (no `history` or storage use; Home aborts: the fetch signal is aborted, view is the Empty_State, sound stopped) |
| 8.6, 8.7, 8.8 | `HowItWorks.test`, `CaseFile.test`, `App.nav.test` (Back keeps the answer; pending request untouched; focus returns) |
| 8.9 | `OuijaLoading.test` (aria-hidden decoration, "Summoning..." by text and not hidden, joke rotation at 2000 ms with fake timers, timers cleared) |
| 8.10 | `floaterRules.test` (the oracle above), `Floaters.test` (caps over a long run, delays 6000 to 14000, nothing before 6000, nothing while hidden, nothing under reduced motion, timers cleared) |
| 8.11 | `EmptyState.test` (four buttons with the exact texts and names, hidden epitaphs) |
| 8.12 | `AnswerCard.test`, `AbstainedCard.test`, `lines.test` (`splitLines(s).join("") === s`) |
| 8.13 | `spotlight.test` (one write per frame, none when disabled, cleanup) |
| 8.14 | `font.test` (import in `main.tsx`, no `@import`, fallback stack, `THIRD_PARTY.md`, package list) |
| 8.15, 8.16 | `App.test` (one label and one `h1` in each of empty, loading, answered, abstained, error, cleared, how, case) |
| 8.17 | `App.test` (every SVG inside an `aria-hidden` element; no focusable element inside decorative layers); `css.test` (`pointer-events: none` on Backdrop, Scenery, Floaters, Risers) |
| 8.18 | `hygiene.test`, `css.test` (keyframes use only `transform` and `opacity`; no animation cycle shorter than 334 ms), build sizes |
| 8.19 | `contrast.test`, `css.test` (no colour literal in `styles.css`) |

### Open Questions and Additions (Requirement 8)

33. **Edit to the kit: `:root` removed from `halloween.css`.** The user asked for the variables to
    be merged into `tokens.css` without duplicates, so the block is deleted there. `--display`
    moves to `styles.css`.
34. **Edit to the kit: breakpoint.** The kit hides `.rail` at `max-width: 1100px`, which hides it at
    exactly 1100 px, but Requirement 8.1 says visible at 1100 px and wider. The kit media query is
    changed to `max-width: 1099.98px`, and a CSS test pins it.
35. **Contrast corrections to the preview.** Values below 4.5:1 or 3:1 were adjusted: tombstone top
    #625c8a to #4a4570 (the epitaph is 21 px, not large text), nav and citation border #4b3a7a to
    #7b66b8, tombstone border #8f89bb to #a8a2d0, input border #6a4cc2 to #7a5cd6, the seal is a solid #c2263a instead of a gradient
    (white number), text colours #cbbff0, #a79dc8 and #9d93bf are merged into `--muted`, and the
    foot line uses the exact label text instead of the preview's "Beware: ..." sentence.
36. **Spotlight uses two variables.** The kit's CSS reads `--mx` and `--my`. The hook writes both in
    one frame callback. Requirement 8.13 is worded "CSS custom properties". It is one update per
    frame; switching to a single variable would need a change to the kit rule.
37. **Home keeps the draft.** Choosing Home clears the result and aborts the request but leaves the
    text in the input, which is less destructive.
38. **Back does not reset.** "Back to the seance" returns to the Home page as it was, including a
    pending request; "Home" resets. A pending request keeps running while a panel is open.
39. **Focus.** A panel moves focus to its `h1`. Back returns focus to the button that opened the
    panel. Choosing Home leaves focus where it was.
40. **Hidden `h1`.** Non-empty Home views have a visually hidden `h1` "Recromancer" so that every
    view has exactly one.
41. **Epitaph outside the button.** The preview puts the epitaph inside the button. Here it is a
    sibling, positioned over it, so the button text and name stay exactly the question.
42. **Floater timing.** The first Floater appears after the first random delay (6 to 14 s), not at
    once. Removal is by a timer (lifetime plus 0.5 s) because `animationend` does not fire in tests.
    A floater that is mid-flight when the tab is hidden is still removed on time.
43. **Answer lines.** "Lines" are sentences, split after `.`, `!` or `?` (and any citation markers
    that follow) when whitespace or the end comes next. The split keeps every character, so the
    text content equals the answer.
44. **Risers under reduced motion** are shown still (the kit sets `transform: none`).
45. **`color-mix()`** is used in `styles.css` for translucent panels and glows so that no colour
    literal is needed there. It needs a browser from 2023 or later.
46. **Bundle budget** is 320 KB of JavaScript and 60 KB of CSS; the font file is separate. This
    replaces the earlier 300 KB budget (Open Question 32).
47. **Requirement 7.14 (every animation 1 second or longer)** cannot hold with the kit (wing flaps
    last 0.28 s per half cycle). It is replaced by "no cycle shorter than 334 ms, only transform and
    opacity" (Requirement 8.18). Nothing flashes: the fastest change is a wing flap of 1.8 cycles per
    second, and it is a shape change, not a brightness change.
48. **Task 17 is superseded.** Its polish checks are part of Task 25.
49. **File name.** The pure Floater module is `floaterRules.ts`, not `floaters.ts`: on Windows a file
    `floaters.ts` and the component `Floaters.tsx` differ only in case and TypeScript rejects the pair.
50. **Task 16 was finished first.** It was still open when Requirement 8 arrived, and the Nav_Bar needs
    the Sound_Toggle, so the toggle, the App wiring and the sound tests were completed before Task 18.
51. **Built sizes (Task 25).** JavaScript 263.8 KB, CSS 18.5 KB, font files separate (27.5 KB woff2 and
    31.9 KB woff; the woff is a fallback that Vite also emits).
52. **Layout under 720 px of height.** The preview's home scene is about 730 px tall at 1280 wide, so the
    gravestones may sit partly below the fold at 1280 by 720. This is reasoned from the CSS and is to be
    checked by eye (Task 12).
53. **Panels do not keep component state.** Back returns to the Home view in App state (the answer, the
    question, any pending request), but an open source panel inside the answer card is closed, because
    the card is unmounted while a panel is shown.

## Rollback and a few spooky touches (Requirement 9)

### Rollback and the copy

Rollback is the host ghost, "the ledger ghost". He is the narrator of the interface, never the
subject of the record: the answer heading, the Hero line "Priya's ghost.", the
Reconstruction_Label and the abstention sentence are untouched. All lines are generic ghost chatter
about the work of fetching, not about Priya.

| Where | Text |
|---|---|
| Hero intro (under the tagline) | Rollback will fetch Priya's ghost for you. |
| Riser bubble | Rollback's on it! |
| Loading_Lines (rotate every 2 s) | Rollback is dusting off the old commits... / Rollback is whispering to the pull requests... / Rollback is knocking three times on the issue tracker... / Rollback is blowing on the Ouija board... / Rollback is asking the review comments to speak up... |
| Abstained_Card, second line (after the fixed sentence, not announced) | Rollback shrugs. Try another question, or pick a gravestone. |
| Kafka epitaph | Kafka: Silence |

How it works (title "How it works", four steps, plain language, no forbidden word):

1. **Rollback gathers the notes.** Rollback, the ledger ghost, gathers every note, commit and review
   Priya left behind and tears them into small scraps, so nothing hides in the long ones.
2. **Your question wakes the pages.** The scraps that sound most like your question wake up and
   rattle forward. Everything else keeps sleeping.
3. **Only real quotes may speak.** The ghost may only speak with a quote taken word for word from
   those pages. No quote, no words.
4. **Fakes are banished.** Any line the ghost cannot back with a real quote is banished. If nothing
   is left, the spirits stay silent.

Accuracy: step 1 is ingest and chunking; step 2 is the nearest-chunk search; step 3 is the
claims-with-exact-quotes contract; step 4 is the verifier dropping unverified claims and the
abstention when no claim survives. A copy test fails if any of Claude, AI, LLM, model, embedding,
embed, vector, JSON, chunk, token, API, parser, verifier, retrieval, database or prompt appears as
a whole word, in any case, in the title, the steps or the Back button of the panel, and the same
check runs on the rendered panel text.

### The five touches

Everything is decorative, `aria-hidden`, transform and opacity only, with no new dependency, request
or storage. Colour literals for the two new SVGs are in `HalloweenArt.tsx` (Open Question 54); the
CSS uses tokens and `color-mix()` only.

| Touch | Where it lives | Behaviour |
|---|---|---|
| a) Raven | `Raven` in the kit file, placed on the end of the tree's right branch inside `.tree` (a `.rail` piece, so it hides below 1100 px) | `useAmbience` adds the class `turning` for 1600 ms (CSS `raven-turn`, a `scaleX` flip of the head and back) after a random 12 to 20 s |
| b) Eyes | `Eyes` in the kit file; one `div.eyes.rail` in `.scenery`, at one of three dark gaps (19% 62%, 80% 54%, 8% 28%) | shown for 2600 ms (CSS `eyes-blink`: fade in, two blinks as `scaleY`, fade out) after a random 15 to 30 s; one pair at a time |
| c) Wisps | `Wisps` in the Backdrop: fixed layer `.wisps` of `span.wisp` | on `pointermove`, at most one wisp per animation frame, at most 8 alive, each removed after 700 ms (CSS `wisp-fade`); none when the event target is inside `.ask`, a `button`, `a`, `input`, `label` or `.answer-card` |
| d) Pop | `Floaters` | a `click` listener on the floaters layer finds the `.floater[data-floater]` that holds the clicked ghost body; the ghost is removed (its removal timer too), a `span.boo` "Boo!" is shown at the ghost's rectangle for 700 ms, and `onPop` is called (App plays the chime, which does nothing when sound is off) |
| e) Mist | `Mist`, a sibling after the answer card in the result area | `div.mist`, a blurred band that drifts (CSS `mist-drift`, 16 s alternate) while the view is `answered` and motion is not reduced |

Timing constants (`ambience.ts`): `RAVEN_MIN_MS` 12000, `RAVEN_MAX_MS` 20000, `TURN_MS` 1600,
`EYES_MIN_MS` 15000, `EYES_MAX_MS` 30000, `BLINK_MS` 2600, `WISP_MAX` 8, `WISP_LIFE_MS` 700,
`RETRY_MS` 1000. `delayBetween(random, min, max)` is an integer from `min` to `max` inclusive, with
the random value clamped below 1. Intervals run from the end of one occurrence to the start of the
next, and the first one starts after a random delay (Open Question 56).

Only one of a), b), c) moves at a time. A small pure lock (`createMotionLock()`: `acquire(effect)`,
`release(effect)`, `holder()`) is created once in the Backdrop and shared. The raven and the eyes
acquire it for the length of their animation and retry every `RETRY_MS` when it is busy. Wisps
acquire it when they spawn and keep it until the last wisp is gone; a wisp is not spawned while the
raven or the eyes hold it. `acquire` is true when the lock is free or already held by the same
effect; `release` does nothing for an effect that does not hold it.

The floaters of Requirement 8 stay below the content (z-index 2 against 3), so they never cover a
control. Because the content column is above them, a ghost can be popped only where it is visible and
not covered by the column (Open Question 58). Bats do not pop. CSS: `.floater .g-body` takes
`pointer-events: visiblePainted` and `cursor: pointer`; it is the only rule with a pointer-events
value other than `none`, and a CSS test enforces that.

Reduced motion (`usePrefersReducedMotion`): the raven is rendered still and never gets `turning`;
`useAmbience` sets no timer; `Wisps`, `Mist` and `Floaters` render nothing; no eyes.

### Tests for Requirement 9

| Req | Test |
|---|---|
| 9.1 to 9.3 | `copy.test` (fixed strings still exact; Rollback appears in the intro, bubble, every loading line, How it works step 1 and the abstained aside; no line contains a word that gives Priya a feeling, opinion or quote); `Hero.test`, `OuijaLoading.test`, `AbstainedCard.test` |
| 9.4, 9.5 | `copy.test` forbidden-word test over `howTitle`, `howSteps` and `back`; `HowItWorks.test` over the rendered text |
| 9.6 | `EmptyState.test` (epitaphs, exact question texts) |
| 9.7, 9.8 | `ambience.test` (lock, `delayBetween`); `Backdrop.test` with fake timers (raven turns after 12000 to 20000 ms for `random` 0 and 0.999999 and then again; eyes appear after 15000 to 30000 ms, one pair, then go; never both at once; retry while the lock is held); `Wisps.test` (cap 8, one per frame, 700 ms removal, none over the blocked targets, none while the raven or the eyes hold the lock, timers and listener cleared); `Mist.test`; `App` test that nothing was added inside `.answer-card`, `.ask` or `.nav` |
| 9.9 | `Floaters.test` (click pops the ghost, shows "Boo!" for 700 ms, calls `onPop`; Enter and Space do nothing; bats do not pop); `App.sound` test (chime only when sound is on); `css.test` (one pointer exception) |
| 9.10 | `Backdrop.test`, `Wisps.test`, `Floaters.test`, `Mist.test` and `App` test with a mocked `matchMedia`: raven present and never turning, nothing else rendered |
| 9.11 | `css.test` (keyframes, flash rate), `hygiene.test`, build size |

### Open Questions and Additions (Requirement 9)

54. **The raven and the eyes are both added to `HalloweenArt.tsx`.** You asked for the raven there;
    the eyes need colour literals too, and the rule is that decorative literals live in the kit
    files. A hygiene test now fails if any other TypeScript file contains a hex colour.
55. **Reduced motion keeps the raven, as static art,** and removes the other four. Your list said
    "none under reduced motion except static art"; the raven is the only static piece.
56. **Intervals run from the end of one occurrence to the start of the next,** and the first
    occurrence comes after a random delay too, so nothing happens in the first 12 seconds.
57. **The one-at-a-time rule is a lock, not luck.** Wisps are skipped while the raven or the eyes
    move, and the raven and the eyes wait (retrying each second) while wisps are alive.
58. **Ghosts are popped only where they are visible.** The ghost layer stays below the content so it
    can never cover a control, which means a ghost that is over the content column cannot be
    clicked. At 1280 px wide the open margins are about 100 px each; at 1920 px they are about 420
    px. Raising the layer above the content would make every ghost clickable but would let a ghost
    cover a button for a moment, which Requirement 8.17 forbids. To be checked by eye.
59. **Bats do not pop;** they are not "floating ghosts".
60. **The mist is a sibling after the answer card (and its source panel),** not inside the card.
61. **The old loading line about reading Priya's comments is gone.** The lines are now generic
    chatter by Rollback, as asked.
62. **The abstained aside is not announced.** The live region keeps the fixed abstention sentence only.
63. **The `Boo!` label is decoration** (`aria-hidden`, no pointer events) and is not announced.
64. **Test timeout.** The App tests render a lot of SVG in jsdom and took 2 to 3 times longer when the
    machine was busy, so `vite.config.ts` sets `testTimeout` to 20 s. The long-run tests also use bigger
    time steps (the four-minute test steps one second at a time).
65. **Built sizes (Task 30).** JavaScript 269.1 KB, CSS 20.6 KB, font files separate; both within budget.

## Requirement-to-design-to-test mapping

Test files are named for the module under test. "App.test" means `src/App.test.tsx` with a mocked
`fetch` through `createApiClient({ fetch })`.

| Req | Design element | Test |
|---|---|---|
| 1.1 | QuestionBox form, label, input, button | `QuestionBox.test` (label query, button click and Enter submit) |
| 1.2 | trimmed length guard, disabled button | `QuestionBox.test` (0, whitespace only, 1, 1000, and 1001 pasted-then-limited) |
| 1.3 | counter, `maxLength` | `QuestionBox.test` (counter text, typing beyond 1000 stops at 1000) |
| 1.4 | `submit` calls `askQuestion` | `client.test` (URL, method, header, body is exactly `{question}` as given; the client does not trim); `QuestionBox.test` and `App.test` (the submitted text is trimmed) |
| 1.5 | LoadingState, pending button text, disabled controls | `App.test` (pending promise: "Summoning..." text, button label, input and button disabled) |
| 1.6 | reducer transitions | `App.test` (each outcome leaves exactly one of the three cards and no loading text) |
| 1.7 | no persistence or logging; one network path | `hygiene.test` (no console, storage); `App.test` (`fetch` called only with `/api/ask` or `/api/evidence/...`, body only in the POST) |
| 2.1 | EmptyState, GhostHeader, tagline, label | `App.test` (initial render) |
| 2.2 | `examples.ts`, four buttons | `EmptyState.test` (four buttons with the four constants, in order) |
| 2.3 | click sets draft and submits | `EmptyState.test`, `App.test` (fetch called with the example text) |
| 2.4 | disabled while pending | `App.test` (examples disabled in the pending render) |
| 2.5 | ReconstructionLabel placement | `App.test` (exactly one label in each view: empty, loading, answered, abstained, error, cleared) |
| 3.1 | AnswerCard heading and text | `AnswerCard.test` |
| 3.2 | `splitMarkers`, marker buttons | `markers.test` (boundary table, round-trip oracle); `AnswerCard.test` (in-range is a button, out-of-range is not) |
| 3.3 | marker focuses list item | `AnswerCard.test` (focus assertion via `toHaveFocus`) |
| 3.4 | CitationList content | `AnswerCard.test` (badge, author, date `YYYY-MM-DD`, verbatim quote) |
| 3.5 | Open source button per entry | `AnswerCard.test` (one button per citation, accessible name includes number) |
| 3.6 | `parseAskResponse` rejects empty citations | `validate.test`; `App.test` (answered with `[]` shows the error card) |
| 4.1 | AnswerCard `onOpen`, `getEvidence`, loading state | `SourcePanel.test`, `client.test` (URL is `/api/evidence/` plus the encoded id, including an id with `/` and `?`) |
| 4.2 | SourcePanel loaded view | `SourcePanel.test` (title, author, date, body, `code` text, no `<a>`) |
| 4.3 | `splitAtQuote`, `<mark>` | `highlight.test` (boundary table, oracle); `SourcePanel.test` (mark text equals the original body span, including a quote that spans a line break) |
| 4.4 | no-match branch | `SourcePanel.test` (no `mark`, quote shown above body) |
| 4.5 | text-node rendering only | `hygiene.test`; `SourcePanel.test` and `AnswerCard.test` (`<img src=x onerror=alert(1)>` renders as visible text, no `img` element) |
| 4.6 | failed state, Retry | `SourcePanel.test` (500, 404, network error, malformed body; fixed text; no raw text; Retry refetches) |
| 4.7 | Close, Escape, focus return | `SourcePanel.test` (Close and Escape both return focus to the opener) |
| 5.1 | AbstainedCard | `AbstainedCard.test`, `App.test` (the API `answer` text is not shown) |
| 5.2 | `tryExample`, `askAgain` | `AbstainedCard.test` and `App.test` (examples appear; Ask again clears result and focuses input, draft kept) |
| 5.3 | ErrorCard on any `ApiFailure` | `App.test` (500, 404, rejected fetch, invalid JSON, wrong shape, timeout with fake timers) |
| 5.4 | Retry resends `lastQuestion` | `App.test` (second `fetch` has the same body; edited draft does not change it) |
| 5.5 | fixed copy, no API text | `App.test` (mocked raw error text such as `SECRET-RAW-ERROR` and the status code are absent from `document.body`) |
| 5.6 | LiveRegion | `App.test` (region text per outcome, cleared on submit, `document.activeElement` unchanged) |
| 6.1 | labels, focus styles, jsx-a11y | `App.test` (keyboard-only flow with `userEvent.tab`/`keyboard`; role and name queries); `hygiene.test` (`:focus-visible` rule); `npm run lint` |
| 6.2 | tokens and `contrast.ts` | `contrast.test` |
| 6.3 | no external hosts, no secrets | `hygiene.test`; `npm run build` output search in Task 11 |
| 6.4 | `vite.config.ts` proxy, relative paths | `config.test` (imports `vite.config.ts`, asserts `server.proxy["/api"].target === "http://127.0.0.1:8000"`); `client.test` |
| 6.5 | test suite | Tasks 3 to 9: one test per state listed in 6.5 |
| 6.6 | listed cases | 1.2 in `QuestionBox.test`; injection in `AnswerCard.test` and `SourcePanel.test`; out-of-range in `markers.test` and `AnswerCard.test`; raw error in `App.test` |
| 6.7 | package scripts | Tasks 2 and 11 run `npm run lint`, `npm run typecheck`, `npm test -- --run` and time each |
| 7.1 to 7.16 | "Atmosphere (Requirement 7)" | See the test table at the end of that section. Requirement 8 replaces parts of it |
| 8.1 to 8.19 | "Haunted shell (Requirement 8)" | See "Tests for Requirement 8" in that section |

## Risks

1. **Facts from memory.** Package versions, ESLint flat-config option names, Vitest config keys
   (`test.environment`, `test.setupFiles`, `css`), Vitest fake-timer and `user-event`
   `advanceTimers` options, `?raw` and `import.meta.glob` options, and Vite proxy option names are
   verified in Tasks 1 and 2 against installed packages, not assumed.
2. **Example questions need live confirmation.** The first three are written from the fixture text
   and the fourth from the absence of Kafka. Retrieval and the verifier decide what the real
   backend returns. Mark them "confirm against live results". Task 12 (manual) records what the
   user sees. If one misbehaves, only `examples.ts` changes.
3. **Windows.** All commands are PowerShell 5.1 (no `&&`), run one at a time from `frontend/`. The
   root `.gitattributes` has no rule for `frontend/`, so line endings follow Git's local setting;
   no BOM is written. Vitest's default reporter may print non-ASCII symbols that PowerShell 5.1
   garbles; Task 2 checks the output and sets an ASCII-safe reporter in the config if needed.
   `npm install` can approach 60 s on a cold cache; Task 2 installs in batches (see tasks).
4. **jsdom limits.** jsdom does not compute `:focus-visible` or contrast, so those are verified
   from the CSS text and token values, not rendered pixels. Manual review in Task 12 covers the
   look.
5. **Dev-only proxy.** A deployed build on another origin needs a rewrite or reverse proxy. Out of
   scope.
6. **No property-testing library.** The pure functions (`splitMarkers`, `splitAtQuote`,
   `contrastRatio`) use table-driven boundary cases with explicit oracles, as listed above. Adding
   `fast-check` is possible later and is not needed to meet the requirements.

## Open Questions and Additions Beyond the Approved Requirements

These design decisions go beyond or interpret the approved requirements. They are listed so the
reviewer can accept them or ask for a requirements amendment.

1. **Extra dev dependencies:** `user-event`, `jest-dom`, `typescript-eslint`,
   `eslint-plugin-react-hooks`, `eslint-plugin-jsx-a11y`.
2. **45 s timeout** for ask requests, as requested, treated as an `ApiFailure` that shows the Error
   card. The same timeout also applies to evidence requests, so a hung request cannot leave the
   Source_Panel loading forever. Requirement 4 does not mention it.
3. **Answered with an empty `answer` string** is treated as a shape mismatch (Error_Card), like the
   empty-citations case in 3.6.
4. **Keeping `lastQuestion` in memory.** Requirement 1.7 says the question is not "stored". The
   design reads this as no persistent storage, no logging and no sending elsewhere. Retry needs the
   last question in component memory. It is dropped on reload.
5. **Focus on "Try an example".** Requirement 5.2 does not say where focus goes. The button that
   was activated is removed, so focus moves to the first Example_Question to avoid losing focus.
6. **Focus on opening a source.** Focus moves to the Source_Panel heading so keyboard and
   screen-reader users reach the content (Requirement 4 only specifies focus on close).
7. **Escape listener** is attached to `document` only while the panel is open.
8. **New ask closes the panel.** The Source_Panel belongs to the Answer_Card, so submitting a new
   question removes it.
9. **Reduced motion.** Animations stop under `prefers-reduced-motion: reduce`.
10. **Header is always visible**, and the Empty_State carries the large ghost, tagline and
    Reconstruction_Label as Requirement 2.1 states. For other views the label is rendered once
    below the Result_Area (Requirement 2.5).
11. **Dates** show `YYYY-MM-DD` taken from the UTC timestamp string, not converted to local time.
12. **`kind`** is validated as a non-empty string, not against a fixed list.
13. **Hygiene test** (`hygiene.test.ts`) enforces Requirements 1.7, 4.5, 6.1 (focus rule) and 6.3
    in code, in addition to the PowerShell checks in Task 11.
14. **Whitespace-tolerant highlight.** `splitAtQuote` matches after collapsing whitespace runs in
    both strings and returns the original body span (see "Source panel and highlighting").
    Requirement 4.3 says the mark "holds the quote" and 4.4 says "verbatim". The design reads
    "verbatim" as verbatim after whitespace normalisation, which is how the backend verifier
    accepts quotes. The mark holds the original body span, which may differ from the quote only in
    whitespace. The "not found" branch (4.4) is unchanged. `requirements.md` is not edited; if the
    reviewer wants the wording aligned, 4.3 and 4.4 need an amendment.
15. **Examples during loading.** Requirement 2.4 says the Example_Questions are disabled while a
    request is pending. The Loading_State replaces the Empty_State, so they are absent rather than
    disabled. The `disabled` prop exists and is tested on the component, and the pending guard in
    `App.submit` is tested. If a visibly disabled list is wanted, the Loading_State must render the
    examples too.
16. **Theme tokens and contrast pairs changed in Task 11.** Buttons are outlined (dark fill, accent
    border) and the submit button is filled with the accent. The pair "`--button-bg` on `--surface`
    (button boundary)" is replaced by `--button-border` and `--primary-bg` on `--bg`, `--surface`
    and `--surface-raised` at 3.0, because the boundary of a dark button is its border. New tokens:
    `--button-border`, `--primary-bg`, `--primary-text`. `--text-muted` and `--accent-text` are also
    checked on `--surface-raised`, and `--primary-text` on `--primary-bg` at 4.5. One test asserts
    the single accent: `--accent-text`, `--focus`, `--primary-bg`, `--mark-bg` and `--button-border`
    all equal `--accent`. The focus ring is not checked against `--primary-bg`: it has the same
    value, so the ring on the submit button is drawn 3px outside the button, against the surface.
17. **Stricter CSS hygiene.** The hygiene test rejects any `@import`, `@font-face` or `url(` in CSS,
    not only remote ones, because the page bundles no font or image.
18. **Vitest and CSS `?raw`.** Vitest replaces CSS files, including `?raw` imports, with an empty
    string by default. `vite.config.ts` sets `test.css.include` to the two files in `src/theme/` so
    the contrast and hygiene tests read the real text. Without it the tests read an empty string.

### Added with Requirement 7 (decisions beyond the requirements)

19. **Toggle name states the current state.** "Sound off" and "Sound on" are the accessible names
    you specified, so the name says what is true now and there is no `aria-pressed`. A screen
    reader user hears the state, then activates it to change it.
20. **Toggle is disabled, not hidden,** when there is no `AudioContext` or reduced motion is on,
    with a hidden explanation. A missing control would be harder to understand than a disabled one.
21. **Sound mapping.** Creak on submit, chime on an answer, whoosh on an abstention, thump on an
    error. Nothing plays when the toggle is switched on (no confirmation sound), to avoid a sound
    nobody asked for.
22. **Toggle placement.** It sits in the row under the Question_Box, not in the header, so keyboard
    order matches visual order and the first Tab stop stays on the question input.
23. **Loading_Line keeps rotating under reduced motion.** It is a text change, not motion. The
    order is fixed and starts at the first line, with no randomness.
24. **Planchette and lines are React state with `setInterval`,** 700 ms and 2000 ms, so they can be
    tested with fake timers and stopped for reduced motion.
25. **Epitaphs live in `copy.ts`,** are hidden from assistive technology and sit outside the
    button, so the button's name is exactly the example question.
26. **Amber is a second colour,** limited to glows, flames, the epitaph and the board. Interactive
    controls and focus stay mint.
27. **Fog and vignette are one fixed `aria-hidden` layer behind the content,** with
    `pointer-events: none`. Fog is contrast-tested at full strength, the worst case.
28. **The no-flash rule is enforced as "every CSS animation lasts at least 1 second,"** which is a
    stricter and simpler test than counting flashes. The settle animation therefore lasts 1 s.
29. **A test locks `package.json`.** It compares dependencies and devDependencies with the pinned
    lists so a new dependency fails the suite (Requirement 7.15).
30. **Layout budget.** The candle ghost sits beside the tagline and the tombstones are a two-column
    grid, so the empty view should still fit in 1280 by 720. This is reasoned from the CSS and is
    to be checked by eye.
31. **Group 5 is placed before the manual Task 12,** and Task 12 should be run last, after the
    polish, so the walk-through sees the final page.
32. **Bundle budget.** The built JavaScript must stay under 300 KB; the size is reported after
    Task 17.

## Pinned versions

Filled in by Task 1 from `npm view <package> version`. Do not fill from memory.

Environment at Task 1: Node v24.21.0, npm 11.19.0 (npm itself reports a newer major, 12.2.3; not
installed, not needed).

| Package | Version | Checked on | Note |
|---|---|---|---|
| react | 19.3.1 | 2026-12-03 | |
| react-dom | 19.3.1 | 2026-12-03 | peer `react ^19.3.1` |
| vite | 8.4.1 | 2026-12-03 | node `^20.19.0 \|\| >=22.12.0` |
| @vitejs/plugin-react | 6.3.1 | 2026-12-03 | peer `vite ^8`; other peers optional |
| typescript | 6.0.3 | 2026-12-03 | npm `latest` is 7.0.2, not used (see conflicts) |
| vitest | 5.1.2 | 2026-12-03 | peer `vite ^6.4 \|\| ^7 \|\| ^8` |
| jsdom | 31.0.1 | 2026-12-03 | node `^22.22.2 \|\| ^24.15.0 \|\| >=26` |
| @testing-library/react | 16.3.3 | 2026-12-03 | peers `react`, `@testing-library/dom ^10` |
| @testing-library/dom | 10.4.2 | 2026-12-03 | |
| @testing-library/user-event | 14.6.14 | 2026-12-03 | |
| @testing-library/jest-dom | 8.0.0 | 2026-12-03 | peer `vitest >=5 <6`, node >=22 |
| eslint | 9.39.5 | 2026-12-03 | npm `latest` is 10.16.0, not used (see conflicts) |
| @eslint/js | 9.39.5 | 2026-12-03 | matches eslint 9 |
| typescript-eslint | 8.74.0 | 2026-12-03 | peer `typescript >=4.8.4 <6.1.0`, `eslint ^8.57 \|\| ^9 \|\| ^10` |
| eslint-plugin-react-hooks | 7.1.1 | 2026-12-03 | |
| eslint-plugin-jsx-a11y | 6.10.2 | 2026-12-03 | peer `eslint ^3 ... ^9` |
| globals | 17.15.0 | 2026-12-03 | |
| @types/react | 19.3.3 | 2026-12-03 | |
| @types/react-dom | 19.3.0 | 2026-12-03 | |

Peer conflicts found and resolved in Task 1:

1. `typescript-eslint@8.74.0` requires `typescript <6.1.0`, but npm `latest` is 7.0.2. Resolved by
   pinning `typescript` 6.0.3, the newest 6.0.x release.
2. `eslint-plugin-jsx-a11y@6.10.2` allows `eslint` up to `^9`, but npm `latest` is 10.16.0.
   Resolved by pinning `eslint` 9.39.5 and `@eslint/js` 9.39.5, the newest 9.x releases. Other
   plugins accept ESLint 9.

If Task 2 shows either choice fails in practice, record it here and change the pin before
continuing.
