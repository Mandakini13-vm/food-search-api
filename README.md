# Food & Beverage Search API

## Overview
REST API for a cloud kitchen network with 12 outlets and 100,000+ menu records.

## Technology
- Python 3.13
- FastAPI
- SQLite and FTS5
- Pytest
- Uvicorn

## Features
- Full-text search
- Category and outlet filters
- Price sorting
- Cursor pagination
- Bearer token authentication
- Idempotent menu creation

## API Documentation
Open /docs for interactive Swagger documentation.

## Run
uvicorn main:app --host 127.0.0.1 --port 8013

## Tests
python -m pytest .\tests\test_api.py -v

Latest verified result: 12 tests passed.

## Database
The seed script generates data across 12 outlets. SQLite indexes and FTS5 support search.

## Performance
A local 10-request test recorded approximately 10.01 ms average latency. This is not a production concurrency benchmark.

## Limitation
The verified implementation uses SQLite. PostgreSQL integration has not been completed.
