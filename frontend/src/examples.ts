// The four Example_Questions, in display order. Confirm against live results (design.md, Risk 2).
// The first three are answerable from the Ledgerline bundle; the fourth asks about Kafka, which the
// record never mentions, so it should make the ghost abstain.

export const EXAMPLE_REDIS = "Why did Priya remove the Redis balance cache?";
export const EXAMPLE_IDEMPOTENCY = "Why do the posting endpoints require an Idempotency-Key header?";
export const EXAMPLE_MULTI_CURRENCY = "What was Priya's objection to the multi-currency ledger RFC?";
export const EXAMPLE_KAFKA = "Why did the team choose Kafka for event streaming?";

export const EXAMPLE_QUESTIONS: readonly string[] = [
  EXAMPLE_REDIS,
  EXAMPLE_IDEMPOTENCY,
  EXAMPLE_MULTI_CURRENCY,
  EXAMPLE_KAFKA,
];
