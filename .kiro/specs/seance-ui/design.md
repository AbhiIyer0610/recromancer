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
`--button-bg`, `--button-text`, `--mark-bg`, `--mark-text`, `--badge-bg`, `--badge-text`.
`styles.css` uses only these tokens for colour. `:root { color-scheme: dark; }`. System font stack
only. Direction: near-black blue-violet backgrounds, pale text, one ghost-green or violet accent.

`theme/contrast.ts` exports `hexToRgb`, `relativeLuminance` and `contrastRatio(a, b)` using the
WCAG 2.x formulas. `contrast.test.ts` loads `tokens.css` as a string (`import css from
"./tokens.css?raw"`), parses `--name: #rrggbb;` pairs, and asserts:

| Pair (foreground on background) | Minimum |
|---|---|
| `--text` on `--bg`, `--surface`, `--surface-raised` | 4.5 |
| `--text-muted` on `--bg`, `--surface` | 4.5 |
| `--accent-text` on `--bg`, `--surface` | 4.5 |
| `--danger-text` on `--bg`, `--surface` | 4.5 |
| `--button-text` on `--button-bg` | 4.5 |
| `--badge-text` on `--badge-bg` | 4.5 |
| `--mark-text` on `--mark-bg` | 4.5 |
| `--button-bg` on `--surface` and `--bg` (button boundary) | 3.0 |
| `--border` on `--bg` and `--surface` | 3.0 |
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
- `@import`, `url(` pointing outside the bundle, or `@font-face` with a remote source in CSS
- `styles.css` lacking a `:focus-visible` rule, or containing `outline: none` or `outline: 0`

It also asserts that the checker works: a small table of known-bad strings is run through the same
matcher functions and each must be flagged, so the test cannot pass by matching nothing.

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
15. **Examples during loading.** Requirement 2.4 says the Example_Questions are disabled while a
    request is pending. The Loading_State replaces the Empty_State, so they are absent rather than
    disabled. The `disabled` prop exists and is tested on the component, and the pending guard in
    `App.submit` is tested. If a visibly disabled list is wanted, the Loading_State must render the
    examples too.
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
