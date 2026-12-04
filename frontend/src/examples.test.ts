import { describe, expect, it } from "vitest";
import {
  EXAMPLE_IDEMPOTENCY,
  EXAMPLE_KAFKA,
  EXAMPLE_MULTI_CURRENCY,
  EXAMPLE_QUESTIONS,
  EXAMPLE_REDIS,
} from "./examples";

describe("EXAMPLE_QUESTIONS", () => {
  it("has exactly four questions in the design order", () => {
    expect(EXAMPLE_QUESTIONS).toEqual([
      EXAMPLE_REDIS,
      EXAMPLE_IDEMPOTENCY,
      EXAMPLE_MULTI_CURRENCY,
      EXAMPLE_KAFKA,
    ]);
  });

  it("has non-empty, distinct questions that fit the 1000 character limit", () => {
    for (const question of EXAMPLE_QUESTIONS) {
      expect(question.trim().length).toBeGreaterThan(0);
      expect(question.length).toBeLessThanOrEqual(1000);
    }
    expect(new Set(EXAMPLE_QUESTIONS).size).toBe(4);
  });

  it("asks about Redis, idempotency keys, multi-currency and Kafka in that order", () => {
    expect(EXAMPLE_QUESTIONS[0]).toMatch(/redis/i);
    expect(EXAMPLE_QUESTIONS[1]).toMatch(/idempotency/i);
    expect(EXAMPLE_QUESTIONS[2]).toMatch(/multi-currency/i);
    expect(EXAMPLE_QUESTIONS[3]).toMatch(/kafka/i);
  });
});
