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

- [x] 10. Dark theme, ghost header art and copy pass
  - Notes: `npm run build` took 1.6 s and wrote `dist/` (3 files). No browser is available to the
    agent, so the 1280x720 layout was reasoned from the CSS, not seen; Task 12 covers the look. The
    token set gained `--button-border`, `--primary-bg` and `--primary-text` (design Open Question
    16).
  - Requirements: 6.1, 6.2, 6.3, 2.1
  - Create `src/theme/tokens.css` (hex colours only, all tokens named in the design), `styles.css`
    (system fonts, layout, card, badge, `mark`, visible `:focus-visible` outline, reduced-motion
    block, `.visually-hidden`), import both in `main.tsx`, and finish the inline SVG ghost. Review
    every string in `copy.ts` for the mischievous-ghost tone with a next action in each state, with
    no invented feelings, opinions or private facts. Do not add fonts, images or remote URLs.
  - Run the standard checks.
  - Expected: all three exit 0; `npm run build` (run once, one command) finishes under 60 s and
    writes `dist/` (the folder is ignored by git).

- [x] 11. Contrast test, hygiene test and final checks
  - Notes (2026-12-03): the first test run read `tokens.css?raw` as an empty string because Vitest
    blanks CSS by default; fixed with `test.css.include` (design Open Question 18). The `dist`
    check used a match-listing command instead of `-List`, because the minified bundle is one huge
    line. Final timings: lint 6.3 s, typecheck 2.6 s, test 9.3 s; 303 tests in 14 files. Both
    source searches printed nothing (27 files scanned). The only `https?://` strings in `dist`
    are React's error-page base and XML namespace identifiers; no host is called.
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

### Group 5: Spooky polish (Requirement 7)

Same rules as above. Run Task 12 last, after this group. No new npm dependencies, no files outside
`frontend/` and `.kiro/specs/seance-ui/`, no console, storage, hosts, images, fonts or `url()`.

- [x] 13. Foundations: tokens, copy, reduced-motion hook, atmosphere layer, Whisper_Line
  - Requirements: 7.4, 7.8, 7.13, 7.15, 7.16
  - Add tokens `--amber`, `--board-bg`, `--board-text`, `--fog`, `--tombstone-bg` and extend
    `contrast.test.ts` with the pairs in `design.md` (including a check that amber is not the
    accent). Add `copy.loadingLines`, `copy.whispers`, `copy.epitaphs`, `copy.soundOn`,
    `copy.soundOff`, `copy.soundUnavailable`. Create `src/motion.ts`
    (`prefersReducedMotion`, `usePrefersReducedMotion` with `useSyncExternalStore`),
    `Atmosphere.tsx` (fog layers and vignette, `aria-hidden`), `WhisperRow.tsx` (line only for
    now), and wire them into `App.tsx` and `styles.css`.
  - Tests: `motion.test.ts` (no `matchMedia` gives false; a stub gives true and reacts to a change
    event); `App.test.tsx` (Whisper_Line text per view: empty, loading, answered, abstained, error,
    cleared; atmosphere layer is `aria-hidden` and has no role); contrast pairs.
  - Run the standard checks.
  - Expected: all three exit 0.

- [x] 14. Ouija loading view
  - Requirements: 7.1, 7.2, 7.3, 7.4, 7.13
  - Create `components/ouija.ts`, `OuijaBoard.tsx`, a `RisingGhost` in `Ghosts.tsx`, and rewrite
    `LoadingState.tsx` as in `design.md`. Add the stage, creak, rise and planchette CSS.
  - Tests: `OuijaBoard.test.tsx` and `LoadingState.test.tsx` (design table rows 7.1 to 7.4, 7.13),
    and an `App.test.tsx` check that the pending view still shows "Summoning..." by text.
  - Run the standard checks.
  - Expected: all three exit 0.

- [x] 15. Ghost art for the empty, answer, abstained and error views
  - Requirements: 7.4, 7.5, 7.6, 7.7
  - Add `CandleGhost`, `PeekingGhost`, `ShrugGhost`, `KnockedCandleGhost` to `Ghosts.tsx`; rebuild
    `EmptyState.tsx` (hero, tombstone list with epitaphs), add the ghosts and the `settle` class to
    `AnswerCard`, `AbstainedCard` and `ErrorCard`; add the CSS. Keep every fixed string.
  - Tests: update `EmptyState.test.tsx`, `AnswerCard.test.tsx`, `AbstainedCard.test.tsx` and
    `App.test.tsx` as in `design.md`. All existing tests must still pass unchanged in meaning.
  - Run the standard checks.
  - Expected: all three exit 0.

- [x] 16. Sound
  - Requirements: 7.9, 7.10, 7.11, 7.12, 7.13, 7.15
  - Create `audio/sound.ts`, `test/fakeAudio.ts`, `SoundToggle.tsx`; wire the controller into
    `App` and `WhisperRow`; add an ESLint `no-restricted-imports` override so `src/audio/**` and
    `src/motion.ts` import nothing from `components`, `api` or `App`.
  - Tests: `sound.test.ts` and the App toggle tests listed in `design.md` (rows 7.9 to 7.12),
    using a fake `AudioContext` class and no real audio.
  - Run the standard checks.
  - Expected: all three exit 0.
  - Notes: the toggle is placed in the whisper row for now; Task 21 moves it into the Nav_Bar
    (Requirement 8.2). The App sound tests are in `App.sound.test.tsx`.

17. (Superseded.) The final polish checks of Requirement 7 are folded into Task 25, because
    Requirement 8 replaces the stylesheet, the loading view and the animation rules they checked.
### Group 6: Haunted shell (Requirement 8)

Same rules as above, plus: the only new npm dependency is `@fontsource/creepster`. Decorative colours
stay in the kit files; `styles.css` has no colour literal. Run Task 12 last.

- [x] 18. Display font: verify, add, import, document
  - Notes: verified `@fontsource/creepster` 5.3.0, OFL-1.1, `files/creepster-latin-400-normal.woff2`
    (28.1 kB) and `latin-400.css` (270 B) with `npm view` and `npm pack --dry-run`; installed
    exactly. The `LICENSE` copyright line is Font Diner, Inc.
  - Requirements: 8.14
  - Verify with `npm view @fontsource/creepster version license` and
    `npm pack @fontsource/creepster@<version> --dry-run` that the package exists, is OFL-1.1 and
    ships woff2 files and `latin-400.css`. If any check fails, skip the rest of this task, keep the
    fallback stack and say so.
  - `npm install --save-exact @fontsource/creepster@<version> --no-audit --no-fund`. Add
    `import "@fontsource/creepster/latin-400.css";` to `main.tsx`. Write `frontend/THIRD_PARTY.md`
    with the package, version, license and the copyright line copied from the package `LICENSE`.
  - Tests: `font.test.ts` (import in `main.tsx` as a JavaScript import, no `@import` or `http` in
    any source CSS, `--display` fallback stack, `THIRD_PARTY.md` names Creepster and the license,
    `package.json` lists the package).
  - Run the standard checks.
  - Expected: all three exit 0.

- [x] 19. Tokens, stylesheet and CSS tests
  - Notes: the contrast test found three values below the limit and they were changed (design
    Open Question 35): `--stone-edge` is #a8a2d0 (2.72 against the tombstone top at #8f89bb),
    disabled tombstone text is `--ink` instead of `--muted` (4.28), and the earlier ones.
    `--bubble-bg` was dropped: the speech bubble colours are literals in the kit.
  - Requirements: 8.1, 8.17, 8.18, 8.19
  - Edit the kit: remove the `:root` block of `halloween.css`; change its `.rail` breakpoint to
    `max-width: 1099.98px`. Rewrite `tokens.css` (merged, hex only) and `styles.css` (shell, nav,
    hero, ask form, tombstones, stage, cards, citations, source panel, panels, line fade, sail
    keyframes, focus, `visually-hidden`, tokens only). Import `halloween.css` in `main.tsx` before
    `styles.css`.
  - Tests: rewrite `contrast.test.ts` for the merged tokens (pairs in `design.md`); `css.test.ts`
    (no colour literal in `styles.css`; every `var()` defined; kit breakpoint; `.shell` max width;
    keyframes in both files change only `transform` and `opacity`; no animation cycle shorter than
    334 ms; reduced-motion block; `pointer-events: none` on the Backdrop, Scenery, Floaters and
    Risers; `:focus-visible` rule; no `outline: none`).
  - Run the standard checks.
  - Expected: all three exit 0.

- [x] 20. Backdrop, Scenery, Spotlight and Floaters
  - Notes: the pure module is `floaterRules.ts` (Windows file-name case clash, design Open Question
    49). `Backdrop` owns the spotlight hook and reads reduced motion itself.
  - Requirements: 8.1, 8.10, 8.13, 8.17, 8.18
  - Create `Backdrop.tsx`, `Scenery.tsx`, `spotlight.ts`, `floaterRules.ts`, `Floaters.tsx`; delete
    `Atmosphere.tsx`. Mount them in `App` (the rest of `App` is rewritten in Task 21).
  - Tests: `floaterRules.test.ts`, `Floaters.test.tsx`, `spotlight.test.tsx`, `Backdrop.test.tsx` (as in
    `design.md`).
  - Run the standard checks.
  - Expected: all three exit 0.

- [x] 21. Nav_Bar, Pages and navigation state
  - Notes: `Header.tsx` and `GhostHeader.tsx` were deleted here. Until Task 22 every Home view,
    including the Empty_State, has the visually hidden `h1`. The keyboard test now tabs through the
    four nav buttons before the question input. A late response from a request that Home already
    aborted no longer clears the pending flag of a newer request.
  - Requirements: 8.2 to 8.8, 8.15, 8.16
  - Create `NavBar.tsx`, `PanelFrame.tsx`, `HowItWorks.tsx`, `CaseFile.tsx`; add `page` state,
    `goHome()` (abort, reset `pending`, stop sound), the footer label and the hidden `h1` to `App`;
    move the Sound_Toggle into the Nav_Bar; add the copy.
  - Tests: `NavBar.test.tsx`, `HowItWorks.test.tsx`, `CaseFile.test.tsx`, `App.nav.test.tsx`
    (Home resets and aborts, panels open and Back works, `aria-current`, keyboard, one label and one
    `h1` in the how and case views). Update `App.sound.test.tsx` if needed.
  - Run the standard checks.
  - Expected: all three exit 0.

- [x] 22. Home page: Hero, tombstones, question box and Ouija loading
  - Notes: the epitaphs are the preview's ("R.I.P. Redis", "Keys of Fate", "Currency Curse",
    "Ghost of Kafka"); the earlier epitaphs and the `intro` copy were dropped. `Ghosts.tsx` keeps
    only the three card ghosts until Task 23 replaces them with the kit.
  - Requirements: 8.9, 8.11, 8.15, 8.16, 8.17
  - Create `Hero.tsx`, `TombstoneButton.tsx`, `OuijaLoading.tsx`; restyle `QuestionBox` markup to the
    preview (`.ask`, `.field`, `.count`, `.primary`); `EmptyState` renders the stones; delete
    `Header.tsx`, `GhostHeader.tsx`, `Ghosts.tsx`, my `OuijaBoard.tsx`, `ouija.ts`,
    `LoadingState.tsx` and their tests; update copy (epitaphs, examples heading, riser bubble).
  - Tests: `Hero.test.tsx`, `EmptyState.test.tsx`, `OuijaLoading.test.tsx`, `QuestionBox.test.tsx`
    (updated), App tests for the Empty_State and loading views.
  - Run the standard checks.
  - Expected: all three exit 0.

- [x] 23. Cards: answer, citations, source, abstained, error
  - Notes: `Ghosts.tsx` is deleted; the cards use the kit (`Cobweb`, `Ghost`, `GhostBoo`,
    `GhostWink`, `Candle`). The `SourcePanel` markup is unchanged; it is restyled by `styles.css`.
    The citation number is now a hidden seal; the list numbering and the button names carry it.
  - Requirements: 8.12, 8.17
  - Create `text/lines.ts`; rebuild `AnswerCard` (cobweb, two peeking ghosts, fading lines),
    `CitationList` (seal, meta, quote), restyle `SourcePanel`, `AbstainedCard` (`GhostWink`) and
    `ErrorCard` (`Ghost` and a rotated `Candle`). Keep every fixed string.
  - Tests: `lines.test.ts`, and updates to `AnswerCard.test.tsx`, `SourcePanel.test.tsx`,
    `AbstainedCard.test.tsx` and `App.test.tsx`.
  - Run the standard checks.
  - Expected: all three exit 0.

- [x] 24. Update shared tests and remove what Requirement 8 replaced
  - Notes: added `copy.test.ts` (fixed strings, ASCII only), `App.decor.test.tsx` (no focusable
    element inside any aria-hidden element, in every view and after floaters appear) and two
    hygiene checks (the kit files are scanned and clean; no image or font file is referenced).
  - Requirements: 8.17, 8.18, 8.19
  - Update `hygiene.test.ts` (it must still reject `url(`, `@import` and any host; the kit files
    pass), `copy` checks, `examples.test.ts` and `App.test.tsx` expectations that changed
    deliberately. Check that no file still imports a deleted component.
  - Run the standard checks.
  - Expected: all three exit 0.

- [x] 25. Final checks and bundle size
  - Notes (2026-12-03): lint 4.3 s, typecheck 2.1 s, test 9.8 s (528 tests in 31 files), build 1.0 s.
    Built JavaScript 263.8 KB (270.10 kB), CSS 18.5 KB (18.99 kB), plus two Creepster font files
    (woff2 27.5 KB, woff 31.9 KB). Source greps: 43 files, no hit for HTML injection, hosts,
    console, storage, key-like strings, secret assignments, url(, @import or @font-face. In the
    built JavaScript the only hosts are React's error-page base and XML namespace identifiers, and the
    six console.error calls are inside React's own code.
  - Requirements: 8.14, 8.18, 8.19
  - Add `package.test.ts` (dependencies are react, react-dom and `@fontsource/creepster`;
    devDependencies are the pinned list). Run the two PowerShell source greps from Task 11 and
    `npm run build` once. Time lint, typecheck and test.
  - Record the JavaScript and CSS sizes. JavaScript under 320 KB, CSS under 60 KB.
  - Expected: all three exit 0; both greps print nothing; the sizes are within budget.

### Group 7: Rollback and a few spooky touches (Requirement 9)

Same rules as above. No new npm dependency. Decorative colour literals only in `HalloweenArt.tsx` and
`halloween.css`. Run Task 12 last.

- [x] 26. Rollback and the copy
  - Requirements: 9.1, 9.2, 9.3, 9.4, 9.5, 9.6
  - `copy.ts`: Hero intro, riser bubble, five loading lines, How it works steps, abstained aside,
    Kafka epitaph (strings in `design.md`). `Hero` shows the intro; `AbstainedCard` shows the aside
    after the fixed sentence.
  - Tests: forbidden-word test in `copy.test.ts` (and over the rendered panel in
    `HowItWorks.test.tsx`), Rollback in every place, fixed strings unchanged, and the updated
    `OuijaLoading`, `EmptyState`, `Hero` and `AbstainedCard` tests.
  - Run the standard checks.
  - Expected: all three exit 0.

- [x] 27. Ambience: raven and eyes
  - Notes: `Raven` and `Eyes` are both added to `HalloweenArt.tsx` (design Open Question 54). The
    pure rules are in `src/ambience.ts` and the timing hook in `src/useAmbience.ts`.
  - Requirements: 9.7 (a, b), 9.8, 9.10, 9.11
  - `ambience.ts` (lock, `delayBetween`, constants), `Raven` and `Eyes` in `HalloweenArt.tsx`,
    `useAmbience`, `Scenery` and `Backdrop` changes, CSS and keyframes.
  - Tests: `ambience.test.ts`, `Backdrop.test.tsx` additions with fake timers and a mocked
    `matchMedia`.
  - Run the standard checks.
  - Expected: all three exit 0.

- [x] 28. Wisps and mist
  - Notes: the App-level restraint test uses `fireEvent` under fake timers, because `user-event`
    with fake timers hung the test.
  - Requirements: 9.7 (c, e), 9.8, 9.10, 9.11
  - `Wisps.tsx`, `Mist.tsx`, mounting in `Backdrop` and `App`, CSS.
  - Tests: `Wisps.test.tsx`, `Mist.test.tsx`, App checks (nothing new inside the answer card, the
    question box or the nav).
  - Run the standard checks.
  - Expected: all three exit 0.

- [x] 29. Pop the floating ghosts
  - Notes: ghosts pop on a click on the body path only (CSS `visiblePainted`), through one `click`
    listener on the layer, so no `onClick` sits on a non-interactive element (jsx-a11y). The layer
    stays below the content (design Open Question 58).
  - Requirements: 9.7 (d), 9.9, 9.10, 9.11
  - Click handling and the "Boo!" label in `Floaters`, `onPop` wired to the chime in `App`, CSS for
    the one pointer exception.
  - Tests: `Floaters.test.tsx` additions, `App.sound.test.tsx` addition, decor test still green.
  - Run the standard checks.
  - Expected: all three exit 0.

- [x] 30. Update the CSS and hygiene tests, final checks and sizes
  - Notes (2026-12-03): 611 tests in 35 files. Timings on a busy machine: lint 9.3 s, typecheck 2.8 s,
    test 26.9 s (the same checks took 4.3, 2.1 and 9.8 s earlier in the session, so the Vitest
    `testTimeout` is now 20 s). Built JavaScript 269.1 KB (275.57 kB), CSS 20.6 KB (21.08 kB), plus the two
    font files. Source greps: 47 files, no hit for HTML injection, hosts, console, storage, key-like
    strings, secret assignments, url(), @import, @font-face or a hex colour outside the art kit. In the
    built JavaScript the only hosts are React's error-page base and XML namespace identifiers, and the six
    console.error calls are inside React's own code (unchanged from Task 25).
  - Requirements: 9.9, 9.10, 9.11
  - `css.test.ts` (pointer-events exception, new classes pointer-transparent, keyframes, flash
    rate), `hygiene.test.ts` (no hex colour outside the kit), reduced-motion test of all five. Run
    the source greps and `npm run build` once; record sizes (JavaScript under 320 KB).
  - Run the standard checks and time each.
  - Expected: all three exit 0; greps print nothing.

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
