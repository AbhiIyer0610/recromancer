-- Lexical indexes for hybrid retrieval: full-text (tsvector) and trigram (pg_trgm).
-- pg_trgm is a contrib extension shipped in pgvector/pgvector:pg16; verified in the task notes.
-- Generated STORED columns need PostgreSQL 12 or later; the image is pg16.
-- No CREATE INDEX CONCURRENTLY: this file runs in the runner's single transaction.

CREATE EXTENSION IF NOT EXISTS pg_trgm;

ALTER TABLE evidence_chunks
    ADD COLUMN text_tsv tsvector
    GENERATED ALWAYS AS (to_tsvector('english', text)) STORED;

CREATE INDEX evidence_chunks_text_tsv_gin ON evidence_chunks USING gin (text_tsv);

CREATE INDEX evidence_chunks_text_trgm_gin ON evidence_chunks USING gin (text gin_trgm_ops);
