import { describe, expect, it } from "vitest";
import config from "../vite.config";

describe("vite.config", () => {
  it("proxies /api to the local backend on 127.0.0.1:8000", () => {
    const proxy = config.server?.proxy;
    expect(proxy).toBeDefined();
    const entry = proxy?.["/api"];
    expect(typeof entry).toBe("object");
    if (typeof entry === "object" && entry !== null) {
      expect(entry.target).toBe("http://127.0.0.1:8000");
    }
  });

  it("proxies only /api", () => {
    expect(Object.keys(config.server?.proxy ?? {})).toEqual(["/api"]);
  });
});
