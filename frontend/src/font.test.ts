import { describe, expect, it } from "vitest";
import mainSource from "./main.tsx?raw";
import packageJson from "../package.json?raw";
import thirdParty from "../THIRD_PARTY.md?raw";
import styles from "./theme/styles.css?raw";
import tokens from "./theme/tokens.css?raw";
import kit from "./theme/halloween.css?raw";

describe("display font (Requirement 8.14)", () => {
  it("is a JavaScript import in main.tsx, from the bundled package", () => {
    expect(mainSource).toMatch(/^import "@fontsource\/creepster\/latin-400\.css";$/m);
  });

  it("is never loaded by a CSS @import or from a remote URL", () => {
    for (const [name, css] of [
      ["styles.css", styles],
      ["tokens.css", tokens],
      ["halloween.css", kit],
    ]) {
      expect(css, `${name} has @import`).not.toMatch(/@import/);
      expect(css, `${name} has a remote URL`).not.toMatch(/https?:\/\/|\/\/fonts\./);
      expect(css, `${name} has @font-face`).not.toMatch(/@font-face/);
    }
    expect(mainSource).not.toMatch(/https?:\/\//);
  });

  it("is listed as the one extra runtime dependency, pinned exactly", () => {
    const pkg = JSON.parse(packageJson) as { dependencies: Record<string, string> };
    expect(pkg.dependencies["@fontsource/creepster"]).toMatch(/^\d+\.\d+\.\d+$/);
  });

  it("is named, with its license, in THIRD_PARTY.md", () => {
    expect(thirdParty).toContain("Creepster");
    expect(thirdParty).toContain("@fontsource/creepster");
    expect(thirdParty).toContain("OFL-1.1");
    expect(thirdParty).toContain("SIL Open Font License");
    expect(thirdParty).toMatch(/Copyright \(c\) 2011/);
  });
});
