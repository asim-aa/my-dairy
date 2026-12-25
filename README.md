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
curl -X POST localhost:8000/agent -H 'content-type: application/json' -d '{"prompt":"Show finance tasks assigned to Ali"}'   # the agent (see docs/AGENTS_PLAN.md); it can change tasks after you say yes
curl -X POST localhost:8000/chat -H 'content-type: application/json' -d '{"prompt":"how many tasks do I have?"}'
```

## Database (from the project root)
```
scripts/db.sh reset      # rebuild database.db from schema.sql + sample-data.sql (deletes current data)
scripts/db.sh console    # open the SQLite console; end with .quit
PYTHONPATH=src .venv/bin/python -m database.embeddings   # embed tasks for search (needs OpenAI key; run after reset)
PYTHONPATH=src .venv/bin/python scripts/rag_eval.py          # measure search quality on the labelled questions (calls OpenAI, takes a few minutes)
```

## Tests
```
.venv/bin/pytest                        # offline: fake model SQL, temp database
RUN_LIVE=1 .venv/bin/pytest -m live     # real model calls (costs money)
```

## Postman
Import `postman/my-dairy.postman_collection.json`, start the server, and send the requests.

Warning: the model's SQL is executed as-is, so a prompt like "delete all tasks" will run. Use on your own machine only.
