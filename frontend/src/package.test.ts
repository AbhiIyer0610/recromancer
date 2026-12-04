import { describe, expect, it } from "vitest";
import packageJson from "../package.json?raw";

// Requirement 8.18: the only dependency added by the haunted shell is the one font package.
// A new package fails this test until the list below is changed on purpose.

const EXPECTED_DEPENDENCIES: Record<string, string> = {
  "@fontsource/creepster": "5.3.0",
  react: "19.3.1",
  "react-dom": "19.3.1",
};

const EXPECTED_DEV_DEPENDENCIES: Record<string, string> = {
  "@eslint/js": "9.39.5",
  "@testing-library/dom": "10.4.2",
  "@testing-library/jest-dom": "8.0.0",
  "@testing-library/react": "16.3.3",
  "@testing-library/user-event": "14.6.14",
  "@types/react": "19.3.3",
  "@types/react-dom": "19.3.0",
  "@vitejs/plugin-react": "6.3.1",
  eslint: "9.39.5",
  "eslint-plugin-jsx-a11y": "6.10.2",
  "eslint-plugin-react-hooks": "7.1.1",
  globals: "17.15.0",
  jsdom: "31.0.1",
  typescript: "6.0.3",
  "typescript-eslint": "8.74.0",
  vite: "8.4.1",
  vitest: "5.1.2",
};

const pkg = JSON.parse(packageJson) as {
  dependencies: Record<string, string>;
  devDependencies: Record<string, string>;
  scripts: Record<string, string>;
};

describe("package.json", () => {
  it("lists exactly react, react-dom and the one font package as dependencies", () => {
    expect(pkg.dependencies).toEqual(EXPECTED_DEPENDENCIES);
  });

  it("lists exactly the pinned development tools", () => {
    expect(pkg.devDependencies).toEqual(EXPECTED_DEV_DEPENDENCIES);
  });

  it("pins every version exactly, with no range", () => {
    for (const [name, version] of [...Object.entries(pkg.dependencies), ...Object.entries(pkg.devDependencies)]) {
      expect(version, name).toMatch(/^\d+\.\d+\.\d+$/);
    }
  });

  it("has the three scripts the checks use", () => {
    expect(pkg.scripts.lint).toBe("eslint .");
    expect(pkg.scripts.typecheck).toBe("tsc --noEmit");
    expect(pkg.scripts.test).toBe("vitest");
  });
});
