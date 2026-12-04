# Third-party material

The front end bundles one third-party font. Everything else (the art, the scenery and the
sounds) is original code in this repository: inline SVG, CSS and WebAudio synthesis.

## Creepster (display font for headings)

- Package: `@fontsource/creepster` 5.3.0 (npm). Files used: `latin-400.css` and
  `files/creepster-latin-400-normal.woff2`, bundled by Vite into `dist/assets`. Nothing is loaded
  from a remote host.
- License: SIL Open Font License, Version 1.1 (SPDX: OFL-1.1). The full text is in
  `node_modules/@fontsource/creepster/LICENSE` and at <https://openfontlicense.org>.
- Copyright line, copied from the package `LICENSE` file:
  Copyright (c) 2011, Font Diner, Inc (diner@fontdiner.com), with Reserved Font Names "Creepster"
- Use: headings and the brand only. Body text uses the system font stack. If the font fails to
  load, the stack falls back to Chiller, Papyrus, Georgia and the system serif.
