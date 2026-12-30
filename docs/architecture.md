# Food Search API - Architecture

## Architecture Flow
Client -> FastAPI -> Authentication -> Search and Validation -> SQLite Database

## Database
- 12 outlets and 100,000+ menu records.
- Foreign key links menu items to outlets.
- Indexes on outlet_id, category, price_paise and created_at/id.
- SQLite FTS5 supports full-text search.

## Reliability
- Cursor pagination provides stable page navigation.
- Idempotency keys make repeated create requests retry-safe.
- WAL mode and busy timeout help with concurrent database access.

## Trade-offs
- SQLite is used for this verified local implementation.
- PostgreSQL integration is not yet implemented.
- The measured latency is a local test, not a production load benchmark.
