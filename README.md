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

## Database and search reliability
On first startup, the application creates 12 sample outlets and menu items when the database is empty. If menu records already exist, it rebuilds the FTS5 search index so older records remain searchable. Public menu search and outlet listing do not require an API token. Search input is treated as plain text, supports partial words, and safely handles punctuation.

## Deployment
Live app: https://foodfinder-xflz.onrender.com
Health check: https://foodfinder-xflz.onrender.com/health
API documentation: https://foodfinder-xflz.onrender.com/docs

After pushing to the main branch, wait for the Render deployment to finish before testing the live site.

## Performance
A local 10-request test recorded approximately 10.01 ms average latency. This is not a production concurrency benchmark.

## Limitation
The verified implementation uses SQLite. PostgreSQL integration has not been completed.
