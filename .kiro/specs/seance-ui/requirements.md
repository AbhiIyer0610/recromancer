# Requirements Document

## Introduction

Seance UI is a one-page web app in `frontend/` (React, Vite, strict TypeScript) for the finished
grounded-chat API. A team member asks a question of a departed engineer (Priya Raman, from the
Ledgerline bundle). The page shows an answer built only from recorded work, with citations the user
can open, or a clear abstention when the record is silent. Tagline: "Their code lives on. So does
their reasoning." Tone: a mischievous ghost guide, spooky and funny, and every state offers a next
action.

The page calls two existing endpoints and nothing else:

- `POST /api/ask` with `{question}` returns `{status, answer, citations[]}`. `status` is
  `answered` or `abstained`. Each citation has `chunk_id`, `item_id`, `quote`, `kind`, `author`,
  `timestamp` (UTC `YYYY-MM-DDTHH:MM:SSZ`) and exactly one of `url` or `path`.
- `GET /api/evidence/{item_id}` returns an item (`item_id`, `kind`, `author`, `timestamp`, `title`,
  `body`, one of `url` or `path`, `references`) and its `chunks`.

In development, the Vite dev server proxies `/api` to `http://127.0.0.1:8000`, so the backend needs
no CORS change. Commands are Windows PowerShell, run from `frontend/`, and each finishes in under
60 seconds.

**Scope out:** routing, authentication, streaming, persistence of any kind (no storage, cookies or
history), Playwright, axe, CI, any backend change, and any network call other than the two
endpoints above.

## Glossary

- **App**: The single page rendered by `frontend/`.
- **Question_Box**: The text input and submit button used to ask a question.
- **Result_Area**: The region below the Question_Box that shows exactly one of: the Empty_State, the Loading_State, an Answer_Card, an Abstained_Card or an Error_Card.
- **Empty_State**: The initial view with the ghost header, tagline, Reconstruction_Label and Example_Questions.
- **Reconstruction_Label**: The text "A reconstruction from the record, never the person".
- **Example_Questions**: The four clickable questions listed in Requirement 2.
- **Answer_Card**: The card shown when `status` is `answered`.
- **Citation_Marker**: A `[n]` token in the answer text, where n is a positive integer.
- **Citation_List**: The ordered list of citations under the answer; entry n is `citations[n-1]`.
- **Source_Panel**: The panel that shows one evidence item after a citation is opened.
- **Abstained_Card**: The card shown when `status` is `abstained`.
- **Error_Card**: The card shown when an ask request fails.
- **API_Failure**: Any HTTP status other than 200, a network failure, a response body that is not valid JSON, or a 200 body that does not match the shape above.
- **Plain_Text**: Text rendered as React text nodes, never as HTML.

## Requirements

### Requirement 1: Ask a question

**User Story:** As a team member, I want to type a question and submit it, so that I get an answer from the record.

#### Acceptance Criteria

1. THE Question_Box SHALL provide a labelled text input and a submit button, and SHALL accept submission by button click and by the Enter key.
2. WHILE the trimmed question is shorter than 1 or longer than 1000 characters, THE Question_Box SHALL disable the submit button and SHALL NOT send a request.
3. THE Question_Box SHALL show the current character count out of 1000 and SHALL prevent typing beyond 1000 characters.
4. WHEN the user submits a valid question, THE App SHALL send one `POST /api/ask` request with a JSON body containing only the trimmed `question`.
5. WHILE an ask request is pending, THE App SHALL show the Loading_State with the text "Summoning...", SHALL label the submit button "Summoning...", and SHALL disable the input and the submit button.
6. WHEN an ask request settles, THE App SHALL replace the Loading_State with exactly one of the Answer_Card, Abstained_Card or Error_Card.
7. THE App SHALL NOT log, store or send the question text anywhere other than the `POST /api/ask` body.

### Requirement 2: Empty state and example questions

**User Story:** As a first-time user, I want to see what this is and what to ask, so that I can start within seconds.

#### Acceptance Criteria

1. WHEN the App first loads, THE Result_Area SHALL show the Empty_State with a ghost header, the tagline "Their code lives on. So does their reasoning.", and the Reconstruction_Label.
2. THE Empty_State SHALL show four Example_Questions as buttons about: why Redis was removed, idempotency keys, the multi-currency objection, and Kafka (a topic the record cannot answer).
3. WHEN the user activates an Example_Question, THE App SHALL put its text in the Question_Box and submit it as in Requirement 1.4.
4. WHILE an ask request is pending, THE App SHALL disable the Example_Questions.
5. THE App SHALL show the Reconstruction_Label on every view, not only in the Empty_State.

### Requirement 3: Answered card and citations

**User Story:** As a team member, I want each claim tied to its source, so that I can trust and check the answer.

#### Acceptance Criteria

1. WHEN the response `status` is `answered`, THE App SHALL show an Answer_Card headed "Priya's ghost says:" followed by the `answer` as Plain_Text.
2. THE Answer_Card SHALL render each Citation_Marker whose n satisfies 1 <= n <= number of citations as a button, and SHALL render any other `[n]` token as Plain_Text.
3. WHEN the user activates a Citation_Marker button, THE App SHALL move keyboard focus to entry n of the Citation_List.
4. THE Citation_List SHALL show, for each citation, its number, a badge with the `kind`, the `author`, the date taken from `timestamp`, and the verbatim `quote`, all as Plain_Text.
5. THE Citation_List SHALL give each entry a control to open that citation in the Source_Panel (Requirement 4).
6. IF `status` is `answered` and `citations` is empty, THEN THE App SHALL show the Error_Card, because an uncited answer is not shown.

### Requirement 4: Source panel

**User Story:** As a team member, I want to read the original record around a quote, so that I can judge the context myself.

#### Acceptance Criteria

1. WHEN the user opens a citation, THE App SHALL send one `GET /api/evidence/{item_id}` request with the citation's `item_id` URL-encoded, and SHALL show the Source_Panel in a loading state until it settles.
2. WHEN the evidence request returns 200 with a valid item, THE Source_Panel SHALL show the `title`, `author`, date and `body` as Plain_Text, and the `url` or `path` as Plain_Text that is not a link.
3. THE Source_Panel SHALL highlight the first occurrence of the cited `quote` inside `body` using a text-mark element that holds the quote as a text node.
4. IF the `quote` does not occur verbatim in `body`, THEN THE Source_Panel SHALL show the `body` without a highlight and SHALL show the quote above it as Plain_Text.
5. THE App SHALL NOT use `dangerouslySetInnerHTML`, `innerHTML`, or any HTML or Markdown renderer for any text from the API.
6. IF the evidence request fails in any way (including 404), THEN THE Source_Panel SHALL show "The spirits could not fetch that record. Try again?" with a Retry button, and SHALL NOT show raw error text, status codes or response bodies.
7. WHEN the Source_Panel closes (by its Close button or the Escape key), THE App SHALL return keyboard focus to the control that opened it.

### Requirement 5: Abstention and error

**User Story:** As a team member, I want a clear, friendly result when the record is silent or something breaks, so that I know what to do next.

#### Acceptance Criteria

1. WHEN the response `status` is `abstained`, THE App SHALL show an Abstained_Card with the text "The spirits are silent. Nothing in the record answers that." and the buttons "Try an example" and "Ask again".
2. WHEN the user activates "Try an example", THE App SHALL show the Empty_State's Example_Questions; WHEN the user activates "Ask again", THE App SHALL clear the Result_Area and move focus to the Question_Box with its text kept.
3. WHEN an ask request ends in an API_Failure, THE App SHALL show an Error_Card with the text "Something went bump in the night. Try again?" and a Retry button.
4. WHEN the user activates Retry, THE App SHALL resend the last submitted question.
5. THE App SHALL NOT show raw error text, stack traces, status codes, response bodies or request ids in any card.
6. WHEN a new Answer_Card, Abstained_Card or Error_Card appears, THE App SHALL announce it through a polite live region and SHALL NOT steal focus from the Question_Box except as stated in 5.2.

### Requirement 6: Quality, theme and tests

**User Story:** As a maintainer, I want an accessible, self-contained, tested front end, so that it ships without surprises.

#### Acceptance Criteria

1. THE App SHALL be fully operable with the keyboard alone, SHALL show a visible focus indicator on every interactive element, and SHALL give every input and icon-only control an accessible name.
2. THE App SHALL use a dark theme in which body text has a contrast ratio of at least 4.5:1 and interactive element boundaries and focus indicators have at least 3:1 against their background.
3. THE App SHALL use system fonts or one font bundled in `frontend/`, SHALL make no request to any external host at build or run time other than `/api/ask` and `/api/evidence/{item_id}`, and SHALL contain no secret or API key.
4. THE `frontend/vite.config.ts` SHALL proxy `/api` to `http://127.0.0.1:8000` in development, and THE App SHALL call relative `/api/...` paths only.
5. THE App SHALL use Vitest and React Testing Library with a mocked `fetch` (no real network) and SHALL include a test for each of these states: Empty_State, Loading_State, Answer_Card, Abstained_Card, Error_Card, and Source_Panel (loaded, highlighted quote, quote not found, and failed).
6. THE tests SHALL also prove: the input limits of Requirement 1.2; that a body containing `<img src=x onerror=alert(1)>` renders as visible text with no element created; that out-of-range `[n]` is not a button; and that no card text contains the mocked raw error text.
7. WHEN `npm run lint`, `npm run typecheck` (`tsc --noEmit`, strict) and `npm test -- --run` are run from `frontend/` on Windows PowerShell, THEY SHALL pass, and each SHALL finish in under 60 seconds.

## Traceability

| Requirement | Verified by |
|---|---|
| 1.1-1.6 | Component tests: empty, loading, answered, abstained, error; limit tests (6.6) |
| 1.7 | Test asserting no `console.*`, `localStorage` or `sessionStorage` calls and that `fetch` is called only with `/api/ask` and `/api/evidence/...` |
| 2.1-2.5 | Empty_State test; example click test; pending-disabled test |
| 3.1-3.6 | Answered test; marker focus test; out-of-range test (6.6); empty-citations test |
| 4.1-4.7 | Source_Panel tests (6.5); injection test (6.6); a source-grep check for `dangerouslySetInnerHTML` and `innerHTML`; focus-return test |
| 5.1-5.6 | Abstained and error tests; raw-error-text test (6.6); live-region test |
| 6.1 | Keyboard-only tests (Tab, Enter, Escape) and role/name queries; contrast checked by manual review of the theme tokens, listed as a risk below |
| 6.2-6.4 | Theme tokens file review; grep for `http://`, `https://` and key-like strings in `frontend/src`; config review |
| 6.5-6.7 | The test suite itself and the three PowerShell commands |

## Risks and Open Questions

1. **Facts from memory.** Versions and options for Vite, Vitest, React, React Testing Library, jsdom and the Vite proxy configuration are not assumed. The first task pins them from the registry and proves lint, typecheck and tests on the empty scaffold.
2. **Example wording.** The exact text of the four Example_Questions must match the Ledgerline bundle so that the first three are answerable and the Kafka one abstains. The design must confirm this against the bundle and the grounded-chat behavior.
3. **Subject name.** "Priya's ghost says:" is hard-coded because the API returns no subject name. If the bundle changes, the heading must come from configuration. No backend change is in scope.
4. **Contrast.** Automated contrast checking (axe) is out of scope, so 6.2 is verified by computing ratios for the theme tokens in a unit test or a documented table in the design.
5. **Windows.** Text files in `frontend/` follow the repository `.gitattributes` for line endings. Console output from any script is ASCII only. Node and npm must be installed; the first task checks this and reports it plainly if missing.
6. **Layering.** The frontend imports nothing from `backend/`. The only shared contract is the JSON shape in the Introduction; the design should mirror it in one TypeScript types module and validate responses at that boundary (API_Failure on mismatch).
7. **Dev-only proxy.** A deployed build served from another origin needs a rewrite or reverse proxy. That is outside this spec.
