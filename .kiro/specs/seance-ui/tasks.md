# Implementation Plan

## Rules for every task

- Shell is Windows PowerShell 5.1. Do not use `&&`; use separate commands. Run **one command at a
  time**, never in parallel, from `frontend/` unless a task says otherwise (use the tool's working
  directory setting, not `cd`).
- Each command must finish in under 60 seconds. If one does not, stop, report it and do not retry
  in parallel or raise the limit silently.
- Write files only under `frontend/` and `.kiro/specs/seance-ui/`. Do not touch `backend/`. Do not
  read `.env` or any secret file. Do not edit the root `.gitignore` or `.gitattributes`.
- Versions come from `npm view <package> version`, never from memory (Task 1). Use exact versions.
- Console output from anything you write is ASCII only.
- A task is ticked only when its own checks pass. "The standard checks" means these three commands,
  run one at a time, each exiting 0:
  1. `npm run lint`
  2. `npm run typecheck`
  3. `npm test -- --run`
- There is no coverage floor in this spec. Every requirement is instead mapped to named tests in
  `design.md`, and each task adds the tests for the requirements it lists.
- No test touches the real network. All tests use a mocked `fetch`.
- If a command, option or API behaves differently from what the design assumes, stop and record the
  finding in the "Pinned versions" section or a note under the task, then fix the design text
  before continuing. Do not guess.

## Tasks

### Group 1: Toolchain and scaffold

- [x] 1. Check Node and npm, and pin versions
  - Requirements: 6.7 (prerequisite), 6.5
  - Run, one at a time: `node --version`, then `npm --version`.
  - If either command is missing or fails, stop and report plainly: "Node.js and npm are not
    installed or not on PATH. Install Node.js LTS from nodejs.org and reopen the terminal." Do not
    continue and do not try to install them.
  - Run `npm view <package> version`, one package per command, for: `react`, `react-dom`, `vite`,
    `@vitejs/plugin-react`, `typescript`, `vitest`, `jsdom`, `@testing-library/react`,
    `@testing-library/dom`, `@testing-library/user-event`, `@testing-library/jest-dom`, `eslint`,
    `@eslint/js`, `typescript-eslint`, `eslint-plugin-react-hooks`, `eslint-plugin-jsx-a11y`,
    `globals`, `@types/react`, `@types/react-dom`.
  - For each package also run `npm view <package> peerDependencies` where a peer range is plausible
    (`@testing-library/react`, `@vitejs/plugin-react`, `vitest`, `typescript-eslint`,
    `eslint-plugin-react-hooks`, `eslint-plugin-jsx-a11y`) and choose versions whose peer ranges
    are compatible with each other and with the chosen `eslint`, `vite` and `react`. Record any
    conflict.
  - Fill the "Pinned versions" table in `design.md` with package, exact version and today's date.
  - Expected: every package has a version in the table, no peer conflicts remain unresolved, and
    nothing exists yet under `frontend/`.

- [x] 2. Scaffold the empty project and prove the toolchain
  - Notes (2026-12-03): a single `npm install` timed out at 58 s with nothing installed, so the
    install ran in three batches by growing `package.json` (runtime and build 22 s, test tools
    11 s, lint tools 57 s); `package.json` ends with the full pinned list. Timings with
    `Measure-Command`: lint 3.8 s, typecheck 1.3 s, test 2.3 s, all exit 0. A temporary type error
    made `typecheck` exit 2, then the file was deleted. npm prints a deprecation warning for
    `eslint@9.39.5` (end of support); it is pinned because `eslint-plugin-jsx-a11y` allows only
    ESLint up to 9. The root `.gitattributes` has no rule for `frontend/`; left alone.
  - Requirements: 6.4, 6.7
  - Create under `frontend/`: `package.json` (exact pinned versions, `"private": true`, `"type":
    "module"`, scripts `dev` = `vite`, `build` = `vite build`, `lint` = `eslint .`, `typecheck` =
    `tsc --noEmit`, `test` = `vitest`), `index.html` (no external links or scripts), `tsconfig.json`
    (strict, `noUncheckedIndexedAccess`, `noUnusedLocals`, `noUnusedParameters`, `jsx: react-jsx`,
    `types: ["vite/client"]`, include `src` and `vite.config.ts`), `vite.config.ts`,
    `eslint.config.js`, `.gitignore` (`node_modules`, `dist`, `coverage`), `src/main.tsx`,
    `src/App.tsx` (renders only an `<h1>`), `src/test/setup.ts`, one trivial passing test
    `src/App.test.tsx`, and `src/config.test.ts`.
  - `vite.config.ts` uses the pinned packages' documented config helpers, the React plugin, a
    `server.proxy` entry mapping `/api` to `http://127.0.0.1:8000`, and a `test` block with the
    `jsdom` environment and `src/test/setup.ts`. Use `127.0.0.1`, not `localhost` (avoids IPv6
    resolution on Windows).
  - `eslint.config.js` (flat config) enables the recommended rules of `@eslint/js`,
    `typescript-eslint`, `react-hooks` and `jsx-a11y`, and adds `no-restricted-imports` overrides
    for the import edges in `design.md` ("Layout and import edges"): files in `src/components/**`
    must not import `**/api/client` or `**/api/validate` as values; `src/api/**` must not import
    from `components`; `src/text/**` and `src/theme/contrast.ts` import nothing from `src`.
  - `config.test.ts` imports `../vite.config` and asserts the `/api` proxy target is exactly
    `http://127.0.0.1:8000`.
  - Check the installed packages' documentation or `node_modules` typings for every config key used
    (risk 1) and fix the design text if a key differs.
  - Run, one at a time: `npm install --no-audit --no-fund`. If it exceeds 60 s, stop, report, and
    instead install in four batches (runtime; build and types; test tools; lint tools), each its own
    command. Then run the standard checks.
  - Check line endings: report whether `.gitattributes` has a rule for `frontend/` (it has none) and
    leave it alone. No file written has a BOM.
  - If the default Vitest reporter prints characters PowerShell 5.1 shows as `?` or garbage, set an
    ASCII reporter in the `test` block and record it.
  - Expected: install succeeds; lint, typecheck and test all exit 0 on the scaffold; each takes
    under 60 s (use `Measure-Command { npm run lint }` and likewise for the other two, one at a
    time, and record the seconds in a note under this task).

### Group 2: Types, validation and API client

- [x] 3. Contract types, validators and client
  - Notes (2026-12-03): `ApiFailure` lives in `api/types.ts` (re-exported by `client.ts`) to avoid
    a validate/client import cycle. The client does not trim the question; trimming is tested in
    Tasks 4 and 5. Timings: lint 2.9 s, typecheck 1.2 s, test 2.2 s, all exit 0; 92 tests in 4 files.
    Temporary probe files confirmed the three import-edge lint rules fire, then were deleted.
  - Requirements: 1.4, 1.7, 3.6, 4.1, 4.6, 5.3, 6.3, 6.4
  - Create `src/api/types.ts`, `src/api/validate.ts`, `src/api/client.ts` exactly as in
    `design.md` ("API boundary"), and `src/test/fixtures.ts` with a valid answered body (three
    citations: one `url`, two `path` or mixed), an abstained body, and a valid evidence item.
  - `src/api/validate.test.ts`: valid answered, abstained and evidence bodies pass. Each of these is
    rejected with `reason "shape"`: not an object, `null`, array; missing or wrong-typed `status`,
    `answer`, `citations`; unknown `status`; `answered` with empty `citations`; `answered` with
    empty `answer`; citation with empty `quote` or `chunk_id`; bad timestamp (no `Z`, date only,
    extra characters); both `url` and `path`; neither; `url: null`; non-string `url`; evidence with
    `item_id` different from the requested id; non-array `references`; chunk with non-integer
    `position`. Extra unknown keys are accepted.
  - `src/api/client.test.ts` (mock `fetch`, fake timers): `askQuestion` calls `fetch` once with
    `/api/ask`, method `POST`, JSON content type and a body that parses to exactly `{question}`;
    `getEvidence` calls `/api/evidence/` plus `encodeURIComponent(id)` (include ids with `/`, `?`,
    `#` and `%`); status 400, 404, 422, 500, 503 each give `reason "http"` and the failure message
    does not contain the mocked response text; a rejected `fetch` gives `network`; invalid JSON
    gives `shape`; a fetch that never resolves and honors `signal` gives `timeout` after exactly
    45 000 ms of fake time (and not at 44 999); a caller abort gives `aborted`; the timer is cleared
    after success (no pending timers); the response body of a non-200 is never read (the mock's
    `json` and `text` are spies that must not be called).
  - Run the standard checks.
  - Expected: all three exit 0 and the new tests pass; no real network use.

### Group 3: Components and their tests

- [x] 4. Question_Box, copy and examples
  - Requirements: 1.1, 1.2, 1.3, 2.2, 6.1
  - Create `src/copy.ts` (all strings from the design table plus the others), `src/examples.ts`
    (four constants in the design's order), and `src/components/QuestionBox.tsx`.
  - `QuestionBox.test.tsx`: the input is found by its label; Enter and button click both submit
    through `onSubmit` with the trimmed text; submit is disabled and `onSubmit` is not called for
    empty and whitespace-only text; allowed at length 1 and 1000; typing or pasting beyond 1000
    leaves 1000 characters; the counter reads the current length out of 1000; a `pending` prop shows
    "Summoning..." on the button and disables input and button.
  - `src/examples.test.ts`: exactly four strings, each non-empty and at most 1000 characters, all
    distinct, in the design's order.
  - Run the standard checks.
  - Expected: all three exit 0.

- [x] 5. Result_Area: Empty_State, Loading_State and App state machine
  - Notes: during loading the examples are absent rather than disabled; see design Open Question
    15. `App` uses `useState`, not a reducer.
  - Requirements: 1.4, 1.5, 1.6, 1.7, 2.1, 2.3, 2.4, 2.5
  - Create `GhostHeader.tsx` (inline SVG, `aria-hidden`), `Header.tsx`, `EmptyState.tsx`,
    `LoadingState.tsx`, `ReconstructionLabel.tsx`, and the `App.tsx` reducer with the views `empty`,
    `loading`, `cleared` and stub renderings for the other views (completed in Tasks 6 to 8). `App`
    takes an `api: ApiClient` prop. `main.tsx` passes `createApiClient()`.
  - `EmptyState.test.tsx` and `App.test.tsx` (mocked `fetch`): initial render shows the ghost
    header, tagline, label and four example buttons; clicking an example puts its text in the input
    and calls `fetch` once with that text; while a promise is pending the view shows "Summoning...",
    the input, submit button and example buttons are disabled, and a second submit is ignored;
    exactly one Reconstruction_Label is on the page in the `empty`, `loading` and `cleared` views;
    `fetch` is only ever called with `/api/ask`.
  - Run the standard checks.
  - Expected: all three exit 0.

- [x] 6. Answer_Card with citation markers and Citation_List
  - Notes: the empty-citations case (3.6) is asserted at the validator (Task 3) and gets its App
    test in Task 8, when the Error card exists. `text/format.ts` (`formatDate`) was added for the
    `YYYY-MM-DD` date.
  - Requirements: 3.1, 3.2, 3.3, 3.4, 3.5, 3.6, 4.5, 6.6
  - Create `src/text/markers.ts`, `AnswerCard.tsx`, `CitationList.tsx`; wire the `answered` view in
    `App`.
  - `markers.test.ts`: every boundary case listed in `design.md` ("Answer markers") with the
    round-trip oracle (joined segments equal the input) and the expected marker or text type.
  - `AnswerCard.test.tsx`: heading "Priya's ghost says:"; the answer appears as text; in-range
    markers are buttons named "Citation n"; out-of-range markers (`[0]`, `[4]` with three citations)
    are not buttons; activating a marker focuses list item n (`toHaveFocus`); each entry shows its
    number, kind badge, author, `YYYY-MM-DD` date and verbatim quote; one "Open source for citation
    n" button per entry; an answer and quote containing `<img src=x onerror=alert(1)>` render as
    visible text with no `img` element in the document; the empty-citations case reaches the Error
    card in `App.test.tsx` (Requirement 3.6, added here once Task 8 supplies the card, otherwise
    asserted at the validator).
  - Run the standard checks.
  - Expected: all three exit 0.

- [x] 7. Source_Panel
  - Requirements: 4.1, 4.2, 4.3, 4.4, 4.5, 4.6, 4.7, 6.6
  - Create `src/text/highlight.ts` and `SourcePanel.tsx`; connect to `AnswerCard` as designed
    (event-handler fetch, abort on replace and unmount, focus to heading on open, Escape listener
    only while open).
  - `highlight.test.ts`: every boundary case listed in `design.md` ("Source panel and
    highlighting") with the oracle (`before + match + after === body`, `collapse(match) ===
    collapse(quote.trim())`, `null` when the quote is empty, all whitespace or absent), including
    the whitespace cases: a quote spanning a newline in the body, a body with double spaces or tabs
    where the quote has single spaces, and leading or trailing whitespace in the quote.
  - `SourcePanel.test.tsx` (mocked `fetch`): opening a citation requests the encoded evidence URL
    and shows a loading state; the loaded panel shows title, author, date, body, and the `url` or
    `path` inside a `code` element with no `a` element anywhere in the panel; `mark` text equals
    the original body span (also when the quote spans a line break in the body) and surrounding
    text nodes are the rest of the body; quote not in body gives no `mark`
    and the quote is shown above the body; a body containing `<img src=x onerror=alert(1)>` shows
    visible text and creates no `img`; failures (500, 404, rejected fetch, invalid JSON, wrong
    shape, timeout) each show exactly "The spirits could not fetch that record. Try again?" and a
    Retry that repeats the request, and none shows the mocked raw error text or a status code;
    Close button and Escape both close the panel and return focus to the opener button; opening a
    second citation aborts the first and a late first response is ignored.
  - Run the standard checks.
  - Expected: all three exit 0.

- [x] 8. Abstained_Card and Error_Card with Retry
  - Requirements: 5.1, 5.2, 5.3, 5.4, 5.5, 3.6, 6.6
  - Create `AbstainedCard.tsx` and `ErrorCard.tsx`; complete the `abstained`, `error`, `tryExample`
    and `askAgain` transitions in `App`.
  - `AbstainedCard.test.tsx` and `App.test.tsx`: an abstained response shows exactly the abstention
    text with the two buttons and does not show the response's `answer` text; "Try an example" shows
    the four examples and moves focus to the first one; "Ask again" clears the Result_Area, focuses
    the input and keeps the draft; each failure (500, 404, 422, rejected fetch, invalid JSON, wrong
    shape, answered with empty citations, timeout with fake timers) shows exactly "Something went
    bump in the night. Try again?" with a Retry button; Retry sends a second request with the same
    question even after the draft was edited; the page text never contains the mocked raw error
    text (use a marker such as `SECRET-RAW-ERROR`), a status code, or a request id.
  - Run the standard checks.
  - Expected: all three exit 0.

- [x] 9. Live region and full keyboard flow
  - Notes: the live region repeats the card text, so `App.test.tsx` scopes text queries to the
    Result_Area (`inResult()`) to avoid "multiple elements" matches. Tests that use fake timers
    drive the page with `fireEvent` plus `act(advanceTimersByTimeAsync)`, not `user-event`.
  - Requirements: 5.6, 6.1, 1.6, 1.7
  - Create `LiveRegion.tsx`; `App` sets its text on each outcome and clears it on submit. No card has
    `aria-live` or `role="alert"`.
  - `App.test.tsx` additions: the single `role="status"` element holds the answered, abstained or
    error text after each outcome and is empty after a new submit; `document.activeElement` is
    unchanged by the announcement; exactly one element with `aria-live` exists; a keyboard-only
    run with `userEvent` (Tab, Enter, Escape, no pointer) goes: type a question, submit, activate
    marker, open a source, close it with Escape, and ends with focus on the opener; every `button`
    and the `input` has an accessible name; `fetch` is called only with `/api/ask` and
    `/api/evidence/...` over the whole flow, and the question text appears only in the POST body.
  - Run the standard checks.
  - Expected: all three exit 0.

### Group 4: Theme, copy review and hygiene checks

- [ ] 10. Dark theme, ghost header art and copy pass
  - Requirements: 6.1, 6.2, 6.3, 2.1
  - Create `src/theme/tokens.css` (hex colours only, all tokens named in the design), `styles.css`
    (system fonts, layout, card, badge, `mark`, visible `:focus-visible` outline, reduced-motion
    block, `.visually-hidden`), import both in `main.tsx`, and finish the inline SVG ghost. Review
    every string in `copy.ts` for the mischievous-ghost tone with a next action in each state, with
    no invented feelings, opinions or private facts. Do not add fonts, images or remote URLs.
  - Run the standard checks.
  - Expected: all three exit 0; `npm run build` (run once, one command) finishes under 60 s and
    writes `dist/` (the folder is ignored by git).

- [ ] 11. Contrast test, hygiene test and final checks
  - Requirements: 6.1, 6.2, 6.3, 6.4, 6.5, 6.7, 1.7, 4.5
  - Create `src/theme/contrast.ts` and `contrast.test.ts` (function checks and every pair in the
    design table at the stated limits; failure when a token is missing or not 6-digit hex). Adjust
    token values in `tokens.css` until all pairs pass.
  - Create `src/hygiene.test.ts` as specified in `design.md`, including the self-check table of
    known-bad strings.
  - Run, one at a time, these PowerShell checks and record the output (each must print nothing):
    - `Get-ChildItem -Recurse -File src,index.html | Where-Object { $_.Name -notmatch '\.test\.' -and $_.FullName -notmatch '\\test\\' } | Select-String -Pattern 'dangerouslySetInnerHTML|innerHTML|outerHTML|http://|https://|console\.|localStorage|sessionStorage|sk-[A-Za-z0-9_-]{10,}'`
    - The same pipeline ending in `Select-String -Pattern '(?i)(api[_-]?key|secret|password|bearer)\s*[:=]'`.
    - `Select-String -Path dist\assets\*.js,dist\index.html -Pattern 'https?://' -List` and review
      each hit: only strings inside React's own library code are acceptable, and none may be a host
      the app calls. Run `npm run build` first if `dist/` is missing. Record every hit and why it is
      acceptable.
  - Run the standard checks and time each with `Measure-Command`, one at a time.
  - Tick every box in this file only when its own checks passed.
  - Expected: all three standard commands exit 0, each under 60 s; the two source searches print
    nothing; every `dist` hit is explained; `design.md` mapping rows all have a passing test.

### Final task (MANUAL)

- [ ] 12. MANUAL: walk through the four examples against the live API
  - Requirements: 2.2, 2.3, 5.1, 3.x, 4.x (observed), 6.2 (look)
  - This task is done by the user, not by the agent.
  - In PowerShell, from the repo root with the venv active, start the API in the way the project's
    backend docs describe (bound to `127.0.0.1:8000`). Then in a second terminal, from `frontend/`,
    run `npm run dev` and open the URL it prints.
  - Click each Example_Question in turn and record below what you see: answered or abstained, the
    first sentence of the answer, the number of citations, and whether opening one citation shows
    the quote highlighted.
  - Expected: examples 1 to 3 answer with citations and example 4 (Kafka) abstains. If any differs,
    only `src/examples.ts` should change (or the backend, which is outside this spec). Also look at
    the page for readability, visible focus when using Tab, and the ghost tone.

  | Example | Answered or abstained | First sentence | Citations | Highlight OK |
  |---|---|---|---|---|
  | 1 Redis | | | | |
  | 2 Idempotency | | | | |
  | 3 Multi-currency | | | | |
  | 4 Kafka | | | | |

  Notes:
