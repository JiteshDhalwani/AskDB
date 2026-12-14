-- Run once when initializing PostgreSQL (Docker runs this automatically).
-- Creates the pgvector extension and a restricted read-only role for the AI agent.

CREATE EXTENSION IF NOT EXISTS vector;

DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'askdb_readonly') THEN
        CREATE ROLE askdb_readonly LOGIN PASSWORD 'askdb_readonly_pass';
    END IF;
END
$$;

-- Hard safety net at the database level: read-only transactions + 5s timeout
ALTER ROLE askdb_readonly SET default_transaction_read_only = on;
ALTER ROLE askdb_readonly SET statement_timeout = '5s';

GRANT CONNECT ON DATABASE askdb TO askdb_readonly;
GRANT USAGE ON SCHEMA public TO askdb_readonly;
