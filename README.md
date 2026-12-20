# my-dairy

Ask questions about your tasks in plain English. An LLM turns the question into SQL, SQLite runs it, and the LLM turns the rows back into a sentence.

## Setup (Python 3.12)
```
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp src/.env.example src/.env      # then put your own OpenAI API key in src/.env
```

## Run (from the project root)
```
PYTHONPATH=src .venv/bin/uvicorn server.sever:app
curl -X POST localhost:8000/chat -H 'content-type: application/json' -d '{"prompt":"how many tasks do I have?"}'
```

## Database (from the project root)
Build the database from the schema and sample data, then open the SQLite console:
```
sqlite3 src/database/database.db < src/database/schema.sql
sqlite3 src/database/database.db < src/database/sample-data.sql
sqlite3 src/database/database.db        # console: type .headers on / .mode column / SELECT ...;
```
`schema.sql` uses `CREATE TABLE` without `IF NOT EXISTS`, so delete `src/database/database.db` before loading again.

Warning: the model's SQL is executed as-is, so a prompt like "delete all tasks" will run. Use on your own machine only.
