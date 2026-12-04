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
- **Decoration**: Any element added by Requirement 7 that carries no information beyond what is already available as text: the Ouija_View, the Loading_Line, every ghost, the candle, the fog, the vignette and the epitaph labels.
- **Ouija_View**: The inline-SVG Ouija board, planchette and rising ghost shown while an ask request is pending.
- **Loading_Line**: One short funny line shown under "Summoning..." and replaced every 2 seconds.
- **Whisper_Line**: The short friendly line under the Question_Box that depends on the current view.
- **Sound_Toggle**: The button that turns synthesised sound on and off.
- **Backdrop**: The fixed layers behind the content: sky, stars, fog, spotlight, scenery and Floaters.
- **Scenery**: The fixed art at the sides and corners of the window (moon, tree, gravestones, pumpkins, candles, cauldron, cobwebs, spiders).
- **Floater**: A ghost or a bat that drifts across the window and then disappears.
- **Riser**: A ghost that rises from the bottom of the window during loading, with an optional speech bubble.
- **Nav_Bar**: The bar at the top of every view with the brand button, the view buttons and the Sound_Toggle.
- **Page**: One of the three in-page views held in App state: Home, How it works and Case file.
- **Hero**: The large ghost, the heading "Who you gonna call? Priya's ghost.", the tagline and the Reconstruction_Label chip, shown only in the Empty_State.
- **Spotlight**: A soft light that follows the pointer.
- **Display_Font**: The one bundled font used for headings, with a fallback stack.
- **Rollback**: The host ghost ("Rollback, the ledger ghost"): the mascot and narrator. Not Priya.
- **Wisp**: A small fading light in the trail behind the pointer.
- **Mist**: The thin low band that drifts under the Answer_Card.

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

### Requirement 7: Atmosphere

**User Story:** As a team member, I want the page to feel like a friendly haunting, so that waiting and reading the record is enjoyable without making it harder to use.

*Requirement 8 replaces the art and layout of criteria 7.1, 7.2, 7.5, 7.6 and 7.7, moves the Sound_Toggle of 7.9 into the Nav_Bar, and replaces 7.14 with its own flashing and animation rules. The other criteria of this requirement still apply.*

#### Acceptance Criteria

1. WHILE an ask request is pending, THE App SHALL show the Ouija_View in addition to the text "Summoning..." required by Requirement 1.5. The Ouija_View SHALL consist of an inline SVG board (rounded board, an arc of the letters A to Z, YES, NO, a sun, a moon and GOODBYE), a planchette that moves between letters to spell "HELLO STRANGER" in a loop, and a ghost that rises from the bottom of the view with a wobble.
2. WHILE an ask request is pending, THE Ouija_View SHALL turn the board slowly in jerky steps with pauses, never more than 8 degrees to either side of upright.
3. WHILE an ask request is pending, THE App SHALL show one Loading_Line below "Summoning..." and SHALL replace it with the next line of a fixed list every 2 seconds.
4. THE text "Summoning..." SHALL stay visible and exposed to assistive technology for the whole loading state, and every Decoration SHALL be hidden from assistive technology with `aria-hidden="true"`.
5. THE Empty_State SHALL show a larger floating ghost holding a flickering candle, over slowly drifting fog layers and a soft vignette, and SHALL show each Example_Question as a tombstone-shaped button with a short epitaph label above it. THE text and accessible name of each button SHALL remain exactly the Example_Question.
6. WHEN an Answer_Card appears, THE App SHALL fade it in with a brief settle animation and a small ghost peeking over its top-right corner, and SHALL keep all content required by Requirement 3.
7. THE Abstained_Card SHALL show a shrugging ghost and THE Error_Card SHALL show a ghost that has knocked over a candle, and both SHALL keep the exact texts and buttons required by Requirement 5.
8. THE App SHALL show one Whisper_Line under the Question_Box, chosen by the current view (empty, loading, answered, abstained, error, cleared), and each Whisper_Line SHALL point to a next action.
9. THE App SHALL provide a Sound_Toggle with the accessible name "Sound off" while sound is off and "Sound on" while sound is on, with a visible focus indicator. Sound SHALL be off when the page loads, and the on or off state SHALL be kept in memory only.
10. THE App SHALL NOT create an AudioContext before the user activates the Sound_Toggle, SHALL NOT load any audio file, and SHALL synthesise with WebAudio only: a creak (about 1 second), a wind whoosh, a soft chime when an answer arrives, and a low thump when an error occurs, all at low gain.
11. WHEN the page unmounts, the Sound_Toggle is turned off, or a new request settles, THE App SHALL stop every sound that is still playing.
12. IF the browser has no AudioContext, or the user prefers reduced motion, THEN THE App SHALL play no sound, SHALL create no AudioContext, and SHALL show the Sound_Toggle disabled.
13. WHERE the user prefers reduced motion, THE App SHALL keep the board still, SHALL NOT move the planchette, bob or drift any element, SHALL NOT animate the rising ghost, candle or fog, and SHALL play no sound.
14. THE App SHALL NOT flash more than 3 times per second: every CSS animation SHALL have a cycle of at least 1 second.
15. THE additions of this requirement SHALL make no network request, SHALL NOT use `localStorage`, `sessionStorage`, cookies or any other persistence, SHALL NOT add npm dependencies, and SHALL NOT use images, font files, `url()` or external hosts.
16. THE colours added for this requirement SHALL be defined as tokens, and each text or boundary pair that uses them SHALL meet the contrast limits of Requirement 6.2.

### Requirement 8: Haunted shell and navigation

**User Story:** As a team member, I want a full-window haunted stage with a simple navigation bar, so that the page looks like the approved visual target and I can always find my way back.

#### Acceptance Criteria

1. THE App SHALL draw the sky, stars, fog and Scenery as fixed layers that cover the whole window behind the content, SHALL centre the content column with a maximum width of 1080 px, SHALL show the side Scenery (tree, gravestones, pumpkins, candles, cauldron) when the window is 1100 px wide or wider, and SHALL hide it below 1100 px.
2. THE App SHALL show a Nav_Bar at the top of every view with a brand button that returns Home, the buttons "Home", "How it works" and "Case file", and the Sound_Toggle of Requirement 7.9.
3. THE Pages SHALL be in-page views held in App state only: THE App SHALL NOT use URL routing, history entries or storage, and a reload SHALL return to Home.
4. THE Nav_Bar button of the current Page SHALL have `aria-current="page"` and no other button SHALL have it, and every Nav_Bar control SHALL be operable with the keyboard and SHALL show a visible focus indicator.
5. WHEN the user chooses Home (the brand button or the "Home" button) from any view, THE App SHALL abort any pending ask request, stop any sound, and show the Empty_State.
6. THE "How it works" Page SHALL show four short, funny and accurate steps: the record is ingested and chunked; the question is embedded locally and similar chunks are retrieved; Claude must answer as JSON claims with exact quotes; a verifier throws away every claim whose quote is not in the evidence, and if nothing survives the ghost stays silent.
7. THE "Case file" Page SHALL say that Priya Raman and the Ledgerline codebase are fictional, that the record holds 31 items (commits, pull requests, reviews, issues and docs), and that nothing in it is real.
8. THE "How it works" Page and the "Case file" Page SHALL each have a "Back to the seance" button that returns to the Home Page as it was, with the current question, result and any pending request untouched.
9. WHILE an ask request is pending, THE App SHALL show the Ouija board with a planchette that slides between letters and a board that creaks, one or two Risers rising from the bottom of the window (one with a speech bubble), and one Loading_Line that rotates every 2 seconds, and THE text "Summoning..." of Requirement 1.5 SHALL stay visible and exposed to assistive technology.
10. THE App SHALL show at most 3 ghost Floaters and 2 bat Floaters at a time, drifting across the window at random heights, SHALL spawn a new one after a random delay between 6 and 14 seconds, SHALL NOT spawn while the document is hidden, and SHALL NOT show any Floater when the user prefers reduced motion (the Scenery stays, without motion).
11. THE Example_Questions of Requirement 2.2 SHALL be shown as tombstone-shaped buttons with a short epitaph label above the text, and THE text and accessible name of each button SHALL stay exactly the Example_Question.
12. THE Answer_Card SHALL have a cobweb in its corner and two peeking ghosts, and its answer lines SHALL fade in one after another (all at once under reduced motion); THE Abstained_Card SHALL show a shrugging (winking) ghost; THE Error_Card SHALL show a ghost next to a toppled candle; and every fixed string of Requirements 3 and 5 SHALL stay exactly as written.
13. THE Spotlight SHALL follow the pointer by updating CSS custom properties at most once per animation frame, without any React state update, and SHALL stay still under reduced motion.
14. THE App SHALL use one bundled Display_Font for headings, imported from `main.tsx` as a JavaScript import (never a CSS `@import` and never a remote URL), SHALL keep a fallback stack, SHALL keep body text in system fonts, and SHALL name the font and its license in `frontend/THIRD_PARTY.md`. IF the font package, its license or its woff2 files cannot be verified, THEN the App SHALL use the fallback stack only.
15. THE App SHALL show exactly one Reconstruction_Label in every view: the chip inside the Hero in the Empty_State, and a footer line in every other view.
16. THE Hero SHALL appear only in the Empty_State; THE other views SHALL show the compact question box under the Nav_Bar; and every view SHALL have exactly one `h1`.
17. THE Backdrop and every other Decoration SHALL be `aria-hidden`, SHALL ignore the pointer (`pointer-events: none`), SHALL NOT receive keyboard focus, and SHALL NOT cover or block any control.
18. THE additions of this requirement SHALL make no network request beyond the two endpoints, SHALL NOT use storage or `console`, SHALL NOT flash more than 3 times per second, SHALL animate only `transform` and `opacity`, and SHALL build to less than 320 KB of JavaScript and less than 60 KB of CSS (font files excluded).
19. THE decorative colours of the art kit and the Backdrop SHALL live as literals in the kit files, and every text, border and focus colour SHALL be a token in `tokens.css` whose pairs meet the limits of Requirement 6.2.

### Requirement 9: Rollback and a few spooky touches

**User Story:** As a team member, I want a friendly host ghost and a calm, slightly haunted page, so that the app is fun and a non-technical person understands how it works.

#### Acceptance Criteria

1. THE App SHALL present a host ghost called Rollback, "the ledger ghost", as the mascot and narrator, and Rollback SHALL NOT be Priya: the answer heading "Priya's ghost says:", the Hero line "Priya's ghost.", the Reconstruction_Label and the abstention sentence SHALL stay exactly as written in earlier requirements.
2. THE App SHALL use the name Rollback in: a short intro line under the Hero tagline ("Rollback will fetch Priya's ghost for you."); the speech bubble of the rising ghost (at most five words); the Loading_Lines; the "How it works" Page; and a second line on the Abstained_Card, shown after the fixed abstention sentence.
3. EVERY funny line SHALL be generic ghost chatter, and no line SHALL attribute a feeling, an opinion or a quote to Priya.
4. THE "How it works" Page SHALL explain, in plain and spooky language for a non-technical reader, four steps that are accurate: the record (notes, commits, reviews) is gathered and cut into small scraps; the question wakes the scraps that sound most like it; the ghost may speak only with a quote taken word for word from them; any line it cannot back with a real quote is banished, and if nothing is left the spirits stay silent. Each step SHALL have a short title and one or two sentences.
5. THE "How it works" Page SHALL NOT contain any of these words, as whole words in any letter case: Claude, AI, LLM, model, embedding, embed, vector, JSON, chunk, token, API, parser, verifier, retrieval, database, prompt.
6. THE four Example_Questions SHALL keep their exact texts, and THE epitaph of the Kafka gravestone SHALL be "Kafka: Silence", to show that the spirits may stay silent.
7. THE App SHALL show at most these five decorations beyond Requirement 8, all `aria-hidden`: (a) a raven perched on the dead tree that turns its head once every 12 to 20 seconds; (b) one pair of glowing eyes at a time that blink in a dark gap between Scenery items, appearing every 15 to 30 seconds; (c) a trail of at most 8 fading wisps behind the pointer, spawned at most once per animation frame, each removed after 700 ms, with none spawned while the pointer is over the question box, a button or the Answer_Card; (d) a floating ghost that pops when clicked, with a small "Boo!" label and, if sound is on, the chime; (e) a thin low mist band that drifts under the Answer_Card only while an answer is shown.
8. THE App SHALL keep the page calm: never more than one of (a), (b) and (c) SHALL move at a time; nothing new SHALL be placed inside the Answer_Card, the question box or the Nav_Bar; and the contrast tests SHALL pass unchanged.
9. THE decorations (a) to (e) SHALL ignore the pointer, except the ghost body of a floating ghost in (d), which takes clicks; the floating ghosts SHALL stay below the content, so that no ghost covers a control, SHALL NOT be focusable, and SHALL NOT respond to the keyboard. This narrows Requirement 8.17 for ghost bodies only.
10. WHERE the user prefers reduced motion, THE raven SHALL be shown still and SHALL NOT turn, and THE eyes, the wisps, the floating ghosts and the mist SHALL NOT be shown.
11. THE decorations SHALL animate only `transform` and `opacity`, SHALL NOT flash more than 3 times per second, SHALL make no network request, SHALL NOT use storage or `console`, SHALL add no npm dependency, and SHALL leave the built JavaScript under 320 KB.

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
| 7.1-7.4 | Loading_State and OuijaBoard tests: aria-hidden decorations, "Summoning..." found by text, planchette spelling, line rotation with fake timers |
| 7.5-7.7 | EmptyState, AnswerCard and card tests: aria-hidden ghosts, tombstone button names, epitaphs hidden |
| 7.8 | App test: Whisper_Line per view |
| 7.9-7.12 | Sound controller tests with a fake AudioContext class; App tests for the toggle (default off, no context until activated, stop on unmount, disabled when unsupported or reduced motion) |
| 7.13-7.14 | styles.css tests: reduced-motion block, every animation duration at least 1 second; matchMedia tests for the planchette |
| 7.15 | Hygiene test (no console, storage, hosts, `url()`); test that `package.json` dependencies are unchanged |
| 7.16 | Contrast test over the new tokens |
| 8.1 | CSS tests (fixed layers, 1080 px column, 1100 px breakpoint); Backdrop component tests |
| 8.2-8.5 | NavBar and App navigation tests (Home resets and aborts, aria-current, keyboard) |
| 8.6-8.8 | HowItWorks and CaseFile tests; App test for Back |
| 8.9 | Loading view tests (aria-hidden, "Summoning..." by text, joke rotation under fake timers) |
| 8.10 | Floaters tests (caps, delay 6000 to 14000 ms, hidden document, reduced motion, timer cleanup); `nextSpawn` unit tests |
| 8.11 | Tombstone tests (button text and accessible name unchanged, epitaph hidden) |
| 8.12 | AnswerCard, AbstainedCard and ErrorCard tests; line splitting unit test |
| 8.13 | Spotlight hook tests (one update per frame, none under reduced motion) |
| 8.14 | Font tests (import in `main.tsx`, no `@import`, fallback stack, `THIRD_PARTY.md`, dependency list) |
| 8.15, 8.16 | App tests (one label and one `h1` per view) |
| 8.17 | Tests that every SVG sits inside an `aria-hidden` element and that decorative layers have no focusable child; CSS test for `pointer-events: none` |
| 8.18 | Hygiene test; CSS tests (keyframe properties, flash rate, reduced-motion block); `npm run build` sizes |
| 8.19 | Contrast test over the merged tokens; CSS test that `styles.css` has no colour literal |
| 9.1-9.3 | Copy tests (fixed strings unchanged, Rollback in each place, no Priya feeling words); Hero, OuijaLoading and AbstainedCard tests |
| 9.4, 9.5 | Copy test with the forbidden-word list over every How it works string; HowItWorks test over the rendered panel |
| 9.6 | EmptyState test (exact question texts and the Kafka epitaph) |
| 9.7, 9.8 | `ambience` tests (lock, timing); Backdrop, Wisps, Floaters and Mist tests under fake timers |
| 9.9 | Floaters tests (click pops, chime only when sound is on, keyboard inert); CSS test for the one pointer exception |
| 9.10 | Reduced-motion tests with a mocked `matchMedia` |
| 9.11 | CSS tests (keyframes, flash rate); hygiene test; `npm run build` size |

## Risks and Open Questions

1. **Facts from memory.** Versions and options for Vite, Vitest, React, React Testing Library, jsdom and the Vite proxy configuration are not assumed. The first task pins them from the registry and proves lint, typecheck and tests on the empty scaffold.
2. **Example wording.** The exact text of the four Example_Questions must match the Ledgerline bundle so that the first three are answerable and the Kafka one abstains. The design must confirm this against the bundle and the grounded-chat behavior.
3. **Subject name.** "Priya's ghost says:" is hard-coded because the API returns no subject name. If the bundle changes, the heading must come from configuration. No backend change is in scope.
4. **Contrast.** Automated contrast checking (axe) is out of scope, so 6.2 is verified by computing ratios for the theme tokens in a unit test or a documented table in the design.
5. **Windows.** Text files in `frontend/` follow the repository `.gitattributes` for line endings. Console output from any script is ASCII only. Node and npm must be installed; the first task checks this and reports it plainly if missing.
6. **Layering.** The frontend imports nothing from `backend/`. The only shared contract is the JSON shape in the Introduction; the design should mirror it in one TypeScript types module and validate responses at that boundary (API_Failure on mismatch).
7. **Dev-only proxy.** A deployed build served from another origin needs a rewrite or reverse proxy. That is outside this spec.
