import { describe, expect, it } from "vitest";

// Source hygiene: enforces Requirements 1.7, 4.5, 6.1 (focus rule) and 6.3 in code.
// It scans every non-test file under src/ plus index.html as raw text.

const sourceFiles = import.meta.glob<string>(
  ["./**/*.{ts,tsx,css}", "!./**/*.test.{ts,tsx}", "!./test/**"],
  { query: "?raw", import: "default", eager: true },
);
const pageFiles = import.meta.glob<string>("../index.html", {
  query: "?raw",
  import: "default",
  eager: true,
});

const FILES: Record<string, string> = { ...sourceFiles, ...pageFiles };

const CLIENT_PATH = "./api/client.ts";
const KIT_ART_PATH = "./art/HalloweenArt.tsx";

interface Rule {
  name: string;
  pattern: RegExp;
  /** Return false to skip a file. Default: every file. */
  applies?: (path: string) => boolean;
}

const RULES: Rule[] = [
  { name: "HTML injection API", pattern: /dangerouslySetInnerHTML|innerHTML|outerHTML|insertAdjacentHTML|document\.write/ },
  { name: "absolute http URL", pattern: /https?:\/\// },
  { name: "protocol-relative URL in markup", pattern: /(?:src|href)\s*=\s*["']\/\//, applies: (p) => p.endsWith(".html") },
  {
    name: "network API outside the client",
    pattern: /\bfetch\s*\(|XMLHttpRequest|WebSocket|EventSource|sendBeacon/,
    applies: (p) => p !== CLIENT_PATH,
  },
  { name: "console, storage or cookie use", pattern: /console\.|localStorage|sessionStorage|document\.cookie|indexedDB/ },
  { name: "sk- style key", pattern: /sk-[A-Za-z0-9_-]{10,}/ },
  { name: "AWS style key", pattern: /AKIA[0-9A-Z]{16}/ },
  { name: "long unbroken token", pattern: /[A-Za-z0-9+/=_-]{40,}/ },
  { name: "secret-like assignment", pattern: /(?:api[_-]?key|secret|password|bearer)\s*[:=]/i },
  { name: "CSS import, font-face or url()", pattern: /@import|@font-face|\burl\(/, applies: (p) => p.endsWith(".css") },
  { name: "outline removed", pattern: /outline\s*:\s*(?:none|0)\b/, applies: (p) => p.endsWith(".css") },
  {
    // Decorative colours live in the art kit and the two stylesheets only (design.md, Open Question 54).
    name: "hex colour outside the art kit",
    pattern: /#[0-9a-fA-F]{6}\b/,
    applies: (p) => /\.(ts|tsx)$/.test(p) && p !== KIT_ART_PATH,
  },
];

function violations(path: string, text: string): string[] {
  return RULES.filter((rule) => (rule.applies?.(path) ?? true) && rule.pattern.test(text)).map(
    (rule) => rule.name,
  );
}

describe("source hygiene", () => {
  it("scans the real source tree (the glob is not empty)", () => {
    const paths = Object.keys(FILES);
    expect(paths.length).toBeGreaterThan(40);
    for (const expected of [
      "./App.tsx",
      "./api/client.ts",
      "./components/SourcePanel.tsx",
      "./copy.ts",
      "./theme/styles.css",
      "./theme/tokens.css",
      "./theme/halloween.css",
      "./art/HalloweenArt.tsx",
      "./components/NavBar.tsx",
      "./components/Floaters.tsx",
      "./audio/sound.ts",
      "./spotlight.ts",
      "./motion.ts",
      "../index.html",
    ]) {
      expect(paths, `${expected} was not scanned`).toContain(expected);
    }
    expect(paths.some((p) => p.endsWith(".test.ts") || p.endsWith(".test.tsx"))).toBe(false);
    expect(paths.some((p) => p.startsWith("./test/"))).toBe(false);
  });

  it("finds no violation in any scanned file", () => {
    const found = Object.entries(FILES).flatMap(([path, text]) =>
      violations(path, text).map((name) => `${path}: ${name}`),
    );
    expect(found).toEqual([]);
  });

  it("scans the art kit and its stylesheet, and they are clean (no host, no url(), no @import)", () => {
    const kitCss = FILES["./theme/halloween.css"] ?? "";
    const kitArt = FILES["./art/HalloweenArt.tsx"] ?? "";
    expect(kitCss.length).toBeGreaterThan(3000);
    expect(kitArt.length).toBeGreaterThan(10000);
    expect(violations("./theme/halloween.css", kitCss)).toEqual([]);
    expect(violations("./art/HalloweenArt.tsx", kitArt)).toEqual([]);
    expect(kitCss).not.toMatch(/url\(|@import|https?:\/\//);
    expect(kitArt).not.toMatch(/https?:\/\/|xlink:href|<image|<foreignObject|<script|href=/);
  });

  it("loads no image, no font file and no script from anywhere but the bundle", () => {
    for (const [path, text] of Object.entries(FILES)) {
      expect(text, path).not.toMatch(/<img\b|new Image\(|\.(png|jpe?g|gif|webp|svg|woff2?|ttf|otf|mp3|wav|ogg)["')]/i);
    }
  });
  it("keeps fetch inside api/client.ts only", () => {
    expect(FILES[CLIENT_PATH]).toMatch(/fetch\s*\(/);
  });

  it("styles.css has a :focus-visible rule", () => {
    expect(FILES["./theme/styles.css"]).toMatch(/:focus-visible\s*[,{]/);
  });

  it("uses no external script, link or image in index.html", () => {
    const html = FILES["../index.html"] ?? "";
    expect(html).not.toMatch(/<link\b/i);
    expect(html).not.toMatch(/<img\b/i);
    for (const match of html.matchAll(/<script\b[^>]*\bsrc\s*=\s*"([^"]*)"/gi)) {
      expect(match[1]).toMatch(/^\/src\//);
    }
  });
});

describe("hygiene rules catch what they should", () => {
  const bad: [string, string, string][] = [
    ["HTML injection API", "./x.tsx", "<div dangerouslySetInnerHTML={{ __html: a }} />"],
    ["HTML injection API", "./x.ts", "el.innerHTML = a;"],
    ["HTML injection API", "./x.ts", "el.outerHTML = a;"],
    ["HTML injection API", "./x.ts", "el.insertAdjacentHTML('beforeend', a);"],
    ["HTML injection API", "./x.ts", "document.write(a);"],
    ["absolute http URL", "./x.ts", "const u = 'http://example.com/a';"],
    ["absolute http URL", "./x.ts", "const u = 'https://example.com/a';"],
    ["protocol-relative URL in markup", "./x.html", '<script src="//cdn.example.com/a.js"></script>'],
    ["network API outside the client", "./x.ts", "await fetch('/api/ask');"],
    ["network API outside the client", "./x.ts", "new XMLHttpRequest();"],
    ["network API outside the client", "./x.ts", "new WebSocket(a);"],
    ["network API outside the client", "./x.ts", "new EventSource(a);"],
    ["network API outside the client", "./x.ts", "navigator.sendBeacon(a);"],
    ["console, storage or cookie use", "./x.ts", "console.log(a);"],
    ["console, storage or cookie use", "./x.ts", "localStorage.setItem(a, b);"],
    ["console, storage or cookie use", "./x.ts", "sessionStorage.clear();"],
    ["console, storage or cookie use", "./x.ts", "document.cookie = a;"],
    ["console, storage or cookie use", "./x.ts", "indexedDB.open(a);"],
    ["sk- style key", "./x.ts", "const k = 'sk-abcdefghijklmnop';"],
    ["AWS style key", "./x.ts", "const k = 'AKIAABCDEFGHIJKLMNOP';"],
    ["long unbroken token", "./x.ts", `const k = '${"a1B2".repeat(10)}';`],
    ["secret-like assignment", "./x.ts", "const api_key = a;"],
    ["secret-like assignment", "./x.ts", "headers: { Bearer: a }"],
    ["secret-like assignment", "./x.ts", "password = a"],
    ["secret-like assignment", "./x.ts", "SECRET: a"],
    ["CSS import, font-face or url()", "./x.css", '@import "a.css";'],
    ["CSS import, font-face or url()", "./x.css", "@font-face { font-family: a; }"],
    ["CSS import, font-face or url()", "./x.css", "a { background: url(a.png); }"],
    ["outline removed", "./x.css", "a:focus { outline: none; }"],
    ["hex colour outside the art kit", "./components/X.tsx", '<path fill="#ff8a1f" />'],
    ["hex colour outside the art kit", "./x.ts", "const colour = '#0d0b14';"],
    ["outline removed", "./x.css", "a:focus { outline: 0; }"],
  ];

  it.each(bad)("flags %s in %s: %s", (rule, path, text) => {
    expect(violations(path, text)).toContain(rule);
  });

  it("every rule has at least one known-bad sample", () => {
    const covered = new Set(bad.map(([rule]) => rule));
    for (const rule of RULES) {
      expect(covered.has(rule.name), `${rule.name} has no known-bad sample`).toBe(true);
    }
  });

  const good: [string, string][] = [
    ["./x.ts", "Why do the posting endpoints require an Idempotency-Key header?"],
    ["./x.ts", "idempotency keys make retries safe"],
    ["./x.css", "a:focus-visible { outline: 3px solid var(--focus); outline-offset: 2px; }"],
    ["./x.css", "a { outline-offset: 0; }"],
    ["./x.ts", "const fetchEvidence = () => 1; // not a call to the global"],
    ["./x.ts", "const t: typeof fetch = f;"],
    ["./x.ts", "const text = copy.error;"],
    ["./x.html", '<script type="module" src="/src/main.tsx"></script>'],
    ["./api/client.ts", "const r = await globalThis.fetch(url, init);"],
    ["./art/HalloweenArt.tsx", '<path fill="#ff8a1f" />'],
    ["./theme/tokens.css", ":root { --pumpkin: #ff8a1f; }"],
    ["./x.tsx", "<a href=\"#top\">top</a>"],
  ];

  it.each(good)("does not flag %s: %s", (path, text) => {
    expect(violations(path, text)).toEqual([]);
  });
});
