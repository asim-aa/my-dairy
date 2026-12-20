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
curl -X POST localhost:8000/request -H 'content-type: application/json' -d '{"prompt":"how many tasks do I have?"}'
```

Optional: add sample tasks with `PYTHONPATH=src .venv/bin/python -m database.seed`.

Warning: the model's SQL is executed as-is, so a prompt like "delete all tasks" will run. Use on your own machine only.
