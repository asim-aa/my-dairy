# Project concepts

Plain-language notes on the pieces of my-dairy: what we built, how each piece works, and what it means for the app.

Every section uses the same three parts:
- **What we did:** the change we made, in plain words.
- **How it works:** the mechanics, with a diagram where it helps.
- **What it means:** why it matters, and what to check when something goes wrong.

## 0. Timeline

| Commit | What changed |
|---|---|
| `9e92cbe` | Renamed the endpoint from `/request` to `/chat` |
| `50d6dbc` | Taught the model that "kal" means yesterday |
| `1606857` | Moved sample data from Python into `sample-data.sql` |
| `4be8782` | Added a task due today and one due yesterday to the sample data |
| `815ebc6` | Switched the model calls to LangChain |
| `1bceb0b`, `11f29db` | Automated tests for the test cases, plus "mere kaam dikhao" |
| `7be5d5a`, `d0cfb45`, `ec8d2a4` | Postman collection, `scripts/db.sh`, README |
| `63a55fa` | Turned LangSmith tracing off in offline tests |
| `16924de` to `756802c` | This document, with the Client sections |
| `4008fef`, `0756bc1` | Moved date and task-word rules into code; simplified the rules module |
| `fd9da94`, `4107318` | Improved the SQL prompt; fixed the timezone bug |
| `7983e3a` | Moved the SQL prompt into `src/llm/sys_prompt.md` |
| `1a5162e` | Removed `rows` from the response; answers are now bullets |
| `2f914e6`, `a220439` | Added `assignee`; added 8 model-generated sample tasks |
| `32a7f3a` | Added 10 complex live tests with hand-written reference SQL |
| `915547f` | Updated this document for the changes above |
| `a067282` | Added task status (`open` or `closed`) |
| `efeb0f0` | Added search by meaning over task descriptions (first version) |
| `a40afd7` | Embedded the question's topic instead of the whole question |
| `9cc43d4` | Fixed the Demo search: similarity cutoff, temperature 0, clearer rules and answer |

## 1. The big picture

**What we did.** Built a single endpoint, `POST /chat`. You send a question in plain language, and the app answers it from the database.

**How it works.** Two model calls and one database query per request:

```mermaid
flowchart LR
    U[You] -->|prompt| C[Client: Postman or curl]
    C -->|POST /chat| S[Server: FastAPI]
    S -->|1. question| L1[LLM: write SQL]
    L1 -->|SQL| S
    S -->|2. SQL| DB[(SQLite database)]
    DB -->|rows| S
    S -->|3. rows| L2[LLM: write answer]
    L2 -->|answer| S
    S -->|JSON answer, sql| C
    S -.->|traces| LS[LangSmith]
```

**What it means.** The model never touches the database directly. It writes one SQL statement, the app runs it, and the model only reads the result. Each arrow can be checked on its own: the schema says what the database should hold, the console shows what it does hold, and LangSmith shows what the model did. Section 8 adds one step before the SQL: a search by meaning that picks candidate tasks.

## 2. Client

**What we did.** Set up Postman, the tool we use to send test requests, with a collection of four `POST /chat` requests in `postman/`.

**How it works.** The client sends a JSON body with a `prompt`. The server replies with an `answer` and the `sql` it ran.

```json
{"prompt": "mere kaam dikhao"}
```

"mere kaam dikhao" is Hinglish for "show my tasks". The app accepts any wording that the model can turn into SQL.

```mermaid
sequenceDiagram
    participant P as Postman
    participant S as Server /chat
    P->>S: POST /chat {"prompt": "mere kaam dikhao"}
    S-->>P: 200 {"answer", "sql"}
    Note over P,S: If the SQL is invalid, the server replies 400 with the error.
```

**What it means.** The client doesn't need to know anything about SQL or the model. Postman, curl and the automated tests all send the same request, so a Postman result and a test result mean the same thing.

## 3. Server

### Endpoint (`/chat`)

**What we did.** Renamed `/request` to `/chat`, then wired it to the model and the database.

**How it works.** `run_user_prompt` in `src/server/sever.py` runs three steps in order: `text_to_sql`, then `query` (runs the SQL), then `rows_to_text`. It returns `{"answer", "sql"}`. If SQLite rejects the SQL, the endpoint returns 400 with the error message. A missing `prompt` returns 422.

**What it means.** The response has no `rows` field. The rows are used to build the answer, but they aren't sent back. The `sql` field is there so you can see what the model wrote.

### Business logic

**What we did.** Moved the rules out of the prompt text and into code: "kaam means all tasks" and "kal means yesterday". They live in `src/services/rules.py`.

**How it works.** `ALL_TASK_WORDS` lists the words that mean the whole table. `day_facts()` computes today's date and yesterday's date in Python and writes them as a sentence for the model, such as `Today is 2026-12-20. The word "kal" means 2026-12-19.`

**What it means.** The model doesn't work out dates, so it can't get them wrong by guessing. A rule change is a one-line edit in one place. Tests in `tests/test_rules.py` check the date sentence and that the prompt includes the rules.

### The SQL prompt

**What we did.** Moved the prompt into `src/llm/sys_prompt.md` so the text can be read and edited on its own. We also rewrote the rules so each one covers one decision.

**How it works.** `sql_instructions()` in `src/llm/text2sql.py` fills three placeholders:
1. `{task_words}` and `{day_facts}` come from `rules.py`.
2. `{schema}` comes from `src/database/schema.sql`.

The rules in the file, in order:
1. Every row is a task. Words like "tasks" or "kaam" mean no filter.
2. Filter by date only when the question names a day.
3. `due_date` is the deadline. `created_at` is not a deadline.
4. Filter by `assignee` only when the question names a person.
5. Filter by `status` only when the question asks about done or not done.
6. (Removed.) A subject in the question is now handled in code, not by the model: code writes the `WHERE id IN (...)` filter from the search results (section 8, round 5).

```mermaid
flowchart LR
    RULES["services/rules.py: ALL_TASK_WORDS, day_facts()"] --> INS["sql_instructions()"]
    SCH["schema.sql"] --> INS
    INS --> SYS["System prompt (sys_prompt.md + values)"]
    Q["Your question"] --> LLM["Model: gpt-4.1-mini"]
    SYS --> LLM
    LLM --> SQL["One SELECT statement"]
```

**What it means.** The order of rules matters. Early on, a date line placed before the task-word rule made "mere kaam dikhao" filter by today's date. Putting the task-word rule first fixed it. When a live test fails, read the rules in this order first.

### Assignee rule

**What we did.** Added an `assignee` column and a rule for it. Before the rule, "List my kaams" became `WHERE assignee = 'me'` and returned nothing.

**How it works.** `assignee` is a plain text name. An empty value means nobody. The rule says to filter by assignee only when a person is named. "my", "mine", "mere" and "me" don't count as a person.

```mermaid
flowchart TD
    Q["Question"] --> P{"Does it name a person, e.g. Sara?"}
    P -->|yes| F["WHERE assignee = 'Sara'"]
    P -->|no: my, mere, me, or none| N["No assignee filter"]
```

**What it means.** A plain text name is the simplest design. The trade-off is that "Sara" and "sara" are different values to SQLite, and there's no list of valid people to check against. A separate `people` table would fix that, and it hasn't been built.

### Answer step

**What we did.** Changed the answer to a short opening line followed by one bullet per row. Each bullet shows the description, the status, and the due date or `(no due date)`.

**How it works.** `ANSWER_INSTRUCTIONS` in `text2sql.py` gives the model the rows and the column order: id, description, due_date, created_at, assignee, status. The model writes the answer from those rows only. The "No tasks found." reply applies only when the rows list is empty `[]`. If there is any row, the model must list it.

```mermaid
flowchart LR
    ROWS["Rows from SQLite"] --> A["Model: write answer"]
    A --> B["Short line, then one bullet per row"]
    B --> RESP["Response: answer + sql"]
```

**What it means.** The answer is only as good as the rows. If the rows are right and the answer is wrong, the fault is in this step. Two known faults are described in section 5. The answer model also depends on the rows being in the column order we describe. The model usually writes `SELECT *`, but nothing enforces it.

### LangChain

**What we did.** Switched the model calls to LangChain's `ChatOpenAI`, pinned to `langchain-openai==1.8.11`.

**How it works.** `ask(system, user)` in `text2sql.py` sends a system message and a user message and returns the text. The model is `gpt-4.1-mini`, set in `.env`. `text_to_sql` and `rows_to_text` both call `ask`.

**What it means.** LangChain gives every model the same interface, so changing providers means changing one line. The cost of that is one more dependency to keep pinned.

### Model

**What we did.** Used the model for two jobs, and kept them separate.

**How it works.** One call turns the question into SQL. A second call turns the rows into an answer. Neither call sees the other's prompt. Search by meaning (section 8) adds a topic call before the SQL call, and an embedding model that turns text into numbers. All model calls use `temperature=0`, which is set once on the shared `ChatOpenAI` object in `text2sql.py`.

**What it means.** The jobs fail differently. Bad SQL shows up as a wrong or empty result. A bad answer with correct rows shows up as a wrong sentence. LangSmith tells them apart. Temperature 0 makes the same question give the same answer more often. It doesn't guarantee an identical answer every time.

### LangSmith traces

**What we did.** Added `@traceable` to the endpoint and to both model steps. LangChain calls are traced automatically when tracing is on.

**How it works.** A trace is one record per request: each step, its inputs and outputs, its duration and its token use. The offline tests set `LANGSMITH_TRACING=false`, so they send nothing.

```mermaid
flowchart TD
    R["my-dairy-request (one POST /chat)"] --> T1["text_to_sql"]
    T1 --> M1["ChatOpenAI: write SQL"]
    R --> Q["SQLite runs the SQL"]
    R --> T2["rows_to_text"]
    T2 --> M2["ChatOpenAI: write answer"]
```

**What it means.** When an answer is wrong, open the trace and check the SQL step first, then the rows, then the answer step. We verified traces after the live tests ran. A few runs stayed "pending", which we didn't explain.

## 4. Database

### Relational database (SQLite)

**What we did.** Stored tasks in one SQLite file, `src/database/database.db`. It's ignored by Git.

**How it works.** SQLite keeps the whole database in one file and needs no server. Data lives in tables made of rows and columns.

**What it means.** The file is the real data, so it stays out of Git. Tests never touch it: the test fixture builds a fresh copy in a temporary folder and points the app there with `MY_DAIRY_DB`.

### Schema

**What we did.** Wrote the table definition in `src/database/schema.sql`. It has grown over time: the assignee column (`2f914e6`), the status column (`a067282`), the `tags` column, and the `task_embeddings` table for search by meaning (section 8).

**Richer sample data.** Each sample description now starts with the task name and adds detail, for example "Buy milk from the supermarket for the week". The tags add the words people use to ask about the task, such as "groceries, shopping, food, dairy". Five tasks were added, in areas the RAG questions don't cover. The tags are hand-written labels, so review them if you change the data.

**How it works.**

```mermaid
erDiagram
    TASKS {
        INTEGER id PK
        TEXT description "required"
        TEXT due_date "YYYY-MM-DD, may be empty"
        TEXT created_at "defaults to today (local date)"
        TEXT assignee "person's name, may be empty"
        TEXT status "open or closed, defaults to open"
        TEXT tags "comma-separated words people use to ask about the task, may be empty"
    }
    TASK_EMBEDDINGS {
        INTEGER task_id PK "references tasks.id"
        TEXT vector "JSON list of numbers"
    }
    TASKS ||--o| TASK_EMBEDDINGS : "has one vector"
```

**What it means.** The model can only use columns that exist here, so the schema is the first thing to check when a query fails. A `CHECK` constraint on `status` rejects any value except `open` or `closed`, so a typo like `maybe` fails in the database.

### Dates and time zones

**What we did.** Fixed a bug where the database and the model disagreed about today's date. Both now use your computer's date.

**How it works.** SQLite's `date('now')` returns the UTC date. Python's `date.today()` returns your local date. Near midnight they differ. The fix is `date('now', 'localtime')` in `schema.sql` and `sample-data.sql`.

```mermaid
flowchart TD
    CLK["Clock: 17:11 PST on Dec 20 (UTC is already Dec 21)"] --> LT["Local date: 2026-12-20"]
    CLK --> UTC["SQLite date('now'): 2026-12-21"]
    LT --> PY["Python date.today() and date('now', 'localtime') agree"]
    UTC --> BAD["Sample data one day off from the model's today"]
```

**What it means.** Any new date default must say `'localtime'`. Otherwise the same bug comes back, and it only appears in the hours around midnight.

### Sample test data

**What we did.** Moved the sample tasks from Python into `src/database/sample-data.sql`. We kept seven hand-written rows, then added eight rows that the model generated from the schema. We reviewed the generated rows before saving them. Three tasks are marked closed, so the status queries have rows to find.

**How it works.** The file has 15 rows. Due dates are written as offsets from today, such as `date('now', 'localtime', '+1 day')`, so "due today", "kal" and "due in five days" always have matching rows. Some rows have no due date or no assignee, so the edge cases are covered.

**What it means.** The sample data is the expected answer. The tests count on these exact rows, so a change here can break tests. The generated rows were chosen to avoid the dates the test cases use. The model's output changes from run to run, so the saved file is the record of what we reviewed, not a fresh generation.

### SQL

**What we did.** Used SQL for every database operation. This is the language the model writes.

**How it works.** The four everyday operations:

| Command | Does | Example |
|---|---|---|
| `SELECT` | reads rows | `SELECT * FROM tasks;` |
| `INSERT` | adds rows | `INSERT INTO tasks (description) VALUES ('Buy milk');` |
| `UPDATE` | changes rows | `UPDATE tasks SET status = 'closed' WHERE id = 1;` |
| `DELETE` | removes rows | `DELETE FROM tasks WHERE id = 1;` |

**What it means.** The app only reads with `SELECT` at the moment. The model only writes `SELECT`. Changes (`INSERT`, `UPDATE`, `DELETE`) happen in the console, or in the sample data, which is how task status is changed today.

### SQL console

**What we did.** Added `scripts/db.sh`, with two commands: `reset` and `console`.

**How it works.** `console` opens SQLite with headers and columns, so you can type SQL and see the result. `reset` deletes the database file, then rebuilds it from `schema.sql` and `sample-data.sql`. It deletes any data you added, so run it only when that's what you want.

```mermaid
flowchart LR
    SC[schema.sql] --> DB[(database.db)]
    SD[sample-data.sql] --> DB
    DB --> CON[SQL console]
    DB --> APP[Server reads rows]
```

**What it means.** The console is the quickest way to see what the database holds. It's also where you check a question by hand: run the SQL the model wrote and compare the result with the answer.

## 5. Tests

### Offline tests

**What we did.** Wrote tests that replace the model with fixed SQL and fixed answers.

**How it works.** The `fake_llm` fixture in `tests/test_chat.py` swaps out `text_to_sql` and `rows_to_text`. Each test gives the endpoint a fixed SQL statement and checks which tasks reached the answer. The fake answer lists one task per line, so the test can see exactly which rows came back.

**What it means.** These tests check the endpoint and the database, not the model. They run in under a second and cost nothing, so they're the ones to run on every change. They also cover the status filter, the `CHECK` constraint in `tests/test_schema.py`, the date rules in `tests/test_rules.py`, and the search by meaning in `tests/test_embeddings.py`. That file uses a fake 2-number embedding, so it doesn't call OpenAI.

### Live tests

**What we did.** Wrote tests that call the real model. They run only when `RUN_LIVE=1` is set.

**How it works.** Each test sends a prompt to `/chat` and checks that the names in the answer match the expected tasks. A name counts as mentioned if it appears in the answer text.

The live Demo test in `tests/test_embeddings.py` checks the synonym case against the real model.

**What it means.** They cost money, and the model isn't deterministic. A single pass doesn't prove much, so we run them more than once. Two passes on the same day still isn't a guarantee.

### Complex live tests

**What we did.** Asked the model to write 10 complex questions, then adjusted them to fit the sample data. Names that aren't in the data were swapped. Status and count questions were dropped, because the endpoint answers in text and not as rows. The rest are in `tests/test_complex_questions.py`.

**How it works.** Each expected answer is a reference SQL query written by hand, not taken from the model's answer. That matters: a model answer that's wrong can't pass by matching itself. The test runs the reference SQL on the same database, then compares the names.

**What it means.** The reference SQL is the test's source of truth. If a complex test fails, first check that the reference SQL is right, then check the model's SQL and answer.

```mermaid
flowchart LR
    Q["Question"] --> SQL["Model: SQL"] --> DB[(SQLite)]
    DB --> ANS["Model: answer"]
    REF["Reference SQL, written by hand"] --> EXP["Expected names"]
    ANS --> CHK{"Names match?"}
    EXP --> CHK
```

### Known failures

**What we did.** Left the failing complex tests failing, on purpose, so the real problems stay visible. On the last runs, 4 or 5 of the 10 failed each time.

**How it works.** The failures come from two places:
- The model's SQL sometimes adds `OR due_date IS NULL` to "due today or earlier". That pulls in tasks with no deadline.
- The answer step sometimes drops rows, or contradicts them. One answer said "Maya has no tasks due today or earlier" and then listed two tasks.

Two prompt changes were tried and didn't help. One added "include every row" to the answer prompt, and the failures didn't drop. It was reverted.

**What it means.** The app isn't reliable on harder questions yet. The next step is to fix the prompts, then rerun the live tests several times to confirm the fix holds.

## 6. Test cases

**What we did.** Chose six prompts that cover the checklist: list all tasks, due today, yesterday, a Hinglish phrase, and done or not done.

**How it works.** Each prompt has a fixed set of expected tasks, shown below. The last row is the synonym case from section 8, which is tested separately.

| Prompt | Meaning | Expected tasks |
|---|---|---|
| `List my kaams` | all tasks ("kaam" = task) | all 15 |
| `List my tasks due today` | `due_date = today` | Team standup notes |
| `kal ka kaam` | `due_date = yesterday` | Send invoice |
| `mere kaam dikhao` | "show my tasks" | all 15 |
| `Which tasks are done?` | `status = 'closed'` | Call dentist, Send invoice, Backup database |
| `Which tasks are not done yet?` | `status = 'open'` | the other 12 |
| `are there any Demo task` | "demo" means "presentation" (search by meaning) | Prepare presentation slides |

**What it means.** These are the tests that tell you the app works for the cases you care about. The complex tests in section 5 go further, but these six are the ones to trust first.

## 7. Task status

**What we did.** Added a `status` column with two allowed values, `open` and `closed`. Three sample tasks are closed: Call dentist, Send invoice and Backup database. The SQL prompt learned to filter by status.

**How it works.** A new task starts as `open`, because that's the column's default. The `CHECK` constraint rejects any other value. Rule 5 in the SQL prompt maps words to values: done, finished, complete and closed mean `closed`; not done, pending, open and remaining mean `open`. The rule filters by status only when the question asks about done or not done.

```mermaid
stateDiagram-v2
    [*] --> open: task created (default)
    open --> closed: marked done (UPDATE in the SQL console, for now)
    closed --> open: reopened (UPDATE in the SQL console, for now)
```

```mermaid
flowchart TD
    Q["Question"] --> D{"Asks about done or not done?"}
    D -->|"done, finished, closed"| C["WHERE status = 'closed'"]
    D -->|"not done, pending, open"| O["WHERE status = 'open'"]
    D -->|no| A["No status filter"]
```

**What it means.** The app can read status but can't change it. Nothing in the server or the chat marks a task done. That's the next thing to build if you want to change status from the app. Until then, use the console. The rule only filters when status is asked about, so "List my kaams" still returns all 15 tasks.

## 8. Finding tasks by meaning (embeddings)

**What we did.** Added a search by meaning. "Demo" should find "Prepare presentation slides", even though the words don't match. Each task description is turned into a list of numbers (an embedding) and stored in a `task_embeddings` table. For each question, the subject is compared with those numbers, and the closest tasks are handed to the SQL step as candidates. The work is on branch `feature/semantic-search` (draft PR #2).

### The concept

**The problem.** The SQL step works on words. Ask for "Demo" and it searches for the text "demo". The task is stored as "Prepare presentation slides", so there's no match. A person knows the two mean the same thing. The database doesn't.

**What an embedding is.** An embedding turns text into a list of numbers (a vector) so that texts with similar meaning get similar lists. "Demo" and "presentation" point in roughly the same direction. "Buy milk" points somewhere else.

**How two embeddings are compared.** Cosine similarity measures the angle between two vectors:
- 1.0 means the same direction (same meaning).
- Near 0 means unrelated.

The score is relative. It tells you which tasks are closest, not whether a task is a real match. That's why there's a cutoff.

**The shape of the idea.**
- **Once per task:** embed each description and store the vector. This is the backfill.
- **Once per question:** embed the question's subject, score it against every stored vector, and keep the closest ones above the cutoff.
- **Then:** pass those candidate ids to the SQL step, so the model filters on real ids instead of guessing words.

Search by meaning doesn't replace the SQL. It only chooses which rows the SQL should look at.

### How it works

Three steps for each question:
1. **Topic.** `topic_of()` asks the model for the subject and its synonyms. "are there any Demo task" becomes `demo presentation`. Filler words like "are there any" and "task" are gone, so they don't dilute the search.
2. **Compare.** `similar_tasks()` embeds the topic and computes a cosine score against every stored vector.
3. **Cutoff.** Only tasks scoring at least `MIN_SIMILARITY = 0.30`, and within `MARGIN = 0.20` of the best score, are kept (round 8). For the Demo question, "Prepare presentation slides" scores about 0.53 and the next task about 0.37. For the RAG questions, the expected tasks score about 0.35 to 0.57. Code then writes the SQL itself, `WHERE id IN (...)` on those ids (round 5), so the model can't pick a subset or match descriptions with `LIKE`.

```mermaid
flowchart TD
    Q["Question: are there any Demo task"] --> T["Topic call: 'demo presentation'"]
    T --> E["Embed topic (text-embedding-3-small)"]
    E --> C["Cosine score against each stored task vector"]
    C --> K{"At least 0.30 and within 0.20 of the best?"}
    K -->|yes| ID["Candidate ids: 8"]
    K -->|no| NONE["No candidates"]
    ID --> SQL["Code writes the SQL: WHERE id IN (8)"]
    SQL --> ANS["Answer call: list the rows"]
```

Vectors are stored as JSON text, because SQLite has no vector type. `json.loads` turns them back into lists of floats when they're read.

### Files

| File | Job |
|---|---|
| [src/llm/embeddings.py](src/llm/embeddings.py) | `embed(text)`: sends text to OpenAI `text-embedding-3-small` and returns the vector. |
| [src/database/embeddings.py](src/database/embeddings.py) | `cosine()`, `save_missing()` (backfill), `similar_tasks()` (search with cutoff). |
| [src/database/schema.sql](src/database/schema.sql) | Adds the `task_embeddings(task_id, vector)` table. |
| [src/llm/text2sql.py](src/llm/text2sql.py) | `topic_of()`, the topic step in `text_to_sql()`, the candidate list in `sql_instructions()`, and `temperature=0`. |
| [src/llm/sys_prompt.md](src/llm/sys_prompt.md) | The SQL rules for questions with no subject. Rule 6 was removed in round 5. |
| [tests/test_embeddings.py](tests/test_embeddings.py) | Offline tests with a fake 2-number embedding, plus the live Demo test. |
| [README.md](README.md) | The backfill command. |

### Commands

Run the backfill after every database reset, and after adding tasks:

```bash
PYTHONPATH=src .venv/bin/python -m database.embeddings
```

`save_missing()` only embeds tasks that don't have a vector yet, so running it twice does no extra work. Each embedding call costs money, so the live Demo test calls OpenAI only when `RUN_LIVE=1` is set.

### Key code

```python
# src/database/embeddings.py
MIN_SIMILARITY = 0.30

def similar_tasks(topic):
    if not topic:
        return []
    q = embed(topic)
    rows = execute_query("SELECT t.id, t.description, e.vector FROM tasks t JOIN task_embeddings e ON e.task_id = t.id")
    scored = [(cosine(q, json.loads(vector)), task_id, description) for task_id, description, vector in rows]
    related = sorted((s for s in scored if s[0] >= MIN_SIMILARITY), reverse=True)
    return [(task_id, description) for _, task_id, description in related]
```

### How we got here

Each fix answers one failure we saw:

| What failed | Fix |
|---|---|
| Embedding the whole question: filler words drowned out "demo". | Embed only the topic the model extracts. |
| Short task descriptions gave weak vectors ("Buy milk" vs "grocery shopping"). | Richer descriptions and a `tags` column. Tags are embedded with the description. |
| The single word "demo" scored the presentation task below unrelated tasks. | The topic step also adds synonyms: "demo presentation". |
| A fixed top 3 always sent unrelated tasks to the SQL step. | Cutoff. It started at 0.45, was lowered to 0.33 after the RAG questions (round 3), and to 0.30 in round 7. |
| The topic sometimes came back without "presentation". | `temperature=0` on the model. |
| The SQL sometimes ignored the candidate ids and used `LIKE '%Demo task%'`. | Rule 6 forbids `LIKE` when candidate ids are given. |
| The answer sometimes said "No Demo tasks found." and then listed a row. | "No tasks found." applies only when the rows list is empty. |
| `text-embedding-3-large` didn't put the presentation task in the top 4. | Kept `text-embedding-3-small`; the large model did worse on this data. |

### Testing

Results on commit `9cc43d4`, run 2026-12-22:

| Check | Result |
|---|---|
| Offline suite (`pytest -q`) | 17 passed, 17 skipped (the live tests) |
| Live Demo test, repeated | 5 of 5 passed in a row, after the fixes. Earlier runs, before the fixes, failed. |
| Full live suite (`RUN_LIVE=1 pytest -q`) | 29 passed, 5 failed. All 5 failures are complex-question tests from section 5, which were already intermittent. |

The complex tests weren't rerun on this branch before the fixes, so we can't say whether the same 5 fail on `main`.

### What it means

- **Similarity is a score, not a rule.** The 0.30 cutoff comes from the scores for these questions and this data. A different question or a larger task list may need another value. Check the scores again before you change it.
- **The topic step is a model call, so it can still vary.** `temperature=0` makes that rarer, not impossible. Live tests are the only check on it.
- **Names in descriptions.** Descriptions now start with the task name and add words. Tests that check names use `startswith`, so a longer description still counts as its task.
- **The vectors and the model must match.** Changing the embedding model means running the backfill for every task again.
- **It costs more than the synonym rule.** Each question makes a topic call and an embedding call on top of the SQL and answer calls. The synonym rule in PR #1 is a fixed rule with no extra calls. It's simpler and more predictable, but it only covers the synonyms someone wrote down.
- **Not merged.** PR #2 is a draft. It depends on the same rule-6 and SQL-prompt files as PR #1, so the two may conflict if both are merged.

### Round 2: the RAG questions

**The issue.** We added five questions that should find tasks by meaning, not by words: grocery shopping, financial obligations, communicating with customers, business materials, and IT infrastructure maintenance. At first none of them passed (0 of 5). For each question, the candidate list was empty, so the SQL step had nothing to filter on and the answer named no tasks.

**Why it happened.** The 0.45 cutoff was chosen from the "Demo" case, where one task scored 0.53. The other questions scored between about 0.28 and 0.41, so every task fell below the cutoff. The cutoff was tuned on one case and didn't hold for the others.

**What we tried, and what each showed.**

| Try | Where | What it showed |
|---|---|---|
| Keyword expansion: the model writes about 6 related phrases per task, and we embed them with the description. | Scratch scripts, not in the repo | "Buy milk" scored 0.50 for grocery shopping, up from 0.38. "Demo" passed at a 0.35 cutoff. No single cutoff passed all six questions. |
| Recall check: does the top 5 contain every expected task? | Scratch scripts | Yes, for all six questions. Retrieval was not the problem; choosing among the candidates was. |
| Model judge: give the model the top 5 and ask which match. | Scratch scripts | 2 of 6 right on both runs. For "Demo" it returned nothing, because the prompt said "reply with nothing if none match" and the model didn't count "presentation" as a match for "demo". |
| Richer data: fuller descriptions, a `tags` column, and 5 new tasks. | Committed in `49e113c` | Scores went up. "Pay electricity bill" reached 0.57 for financial obligations. 3 of 6 RAG questions passed. |

Only the data change is in the repo. The keyword and judge experiments were scratch scripts. We decided against building them until the data change was tested.

**How we resolved what we could.**
- **Data.** Descriptions now start with the task name and add detail, and each task has tags. The tags are embedded with the description. This was the most direct fix, because it gave the vectors more words that match how people ask. The tags are hand-written, so they need review when the data changes.
- **A test bug we found.** After the data change, 8 complex-question tests failed. The expected names came from the full descriptions, but the answer check looks for the short names. Each description now maps back to its name with `startswith`. Complex failures went back to 4, the known intermittent group.

**What is still open.** Three RAG questions still fail, and none of them is resolved yet.
- **Financial obligations.** "Pay electricity bill" is a real match that the expected set doesn't include. The expected set needs a decision.
- **Communicating with customers.** "Send invoice" scores 0.39, just below the cutoff.
- **Business materials.** The best scores are about 0.39, so the cutoff drops all of them.

The options are a model judge over the top 5, a relative cutoff, or a lower absolute cutoff. A lower cutoff would also let in tasks the expected sets don't list.

**Latest results** (commit `49e113c`):

| Check | Result |
|---|---|
| Offline suite | 17 passed, 22 skipped (the live tests) |
| Full live suite | 32 passed, 7 failed: 4 complex-question tests (the known intermittent group), 3 RAG questions (open) |

### Round 3: lowering the cutoff and loosening the checks

**The issue.** Round 2 left three RAG questions failing. Their expected tasks scored below 0.45, so the cutoff dropped them.

**What we did.**
- **Cutoff 0.45 → 0.33.** Measured on the current data, every expected task scored above 0.33 for all five RAG questions and the Demo question. The lower value lets in some related extras, such as "Pay electricity bill" and "Renew car insurance" for the financial question.
- **Checks from "exactly these" to "must include".** The RAG and Demo tests now pass if the answer contains every expected task. Related extras don't fail the test. Helper: `assert_answer_includes` in `tests/test_embeddings.py`. The complex-question tests still check exact sets.

**Why.** Exact sets can't pass with this data. "Pay electricity bill" is a real financial obligation and scores higher than "Pay rent", so an exact set would fail whenever it's included. The "must include" check tests recall, which is what the search is for.

**What we tried, and reverted.** Two prompt edits in the live test runs. (1) Rule 6 applies whenever the candidate list is not "none", not only when the question names a subject. (2) The answer step must include every row. Results across repeated runs didn't improve, so we reverted both.

**What the live runs show.** After the cutoff and check changes, the RAG and Demo tests fail 1 to 2 of 6 per run. These failures are not the cutoff. The scores stayed above 0.33 in repeated samples, but the chat pipeline still lost a task in two places:
- **The answer step drops rows.** In one run, the SQL returned "Send invoice" (id 6), and the answer left it out.
- **The SQL step sometimes ignores the candidates.** It wrote `SELECT * FROM tasks` instead of `WHERE id IN (...)`. That still returns the expected tasks, but it sends the whole table to the answer step.

**Status.** Not yet clean. The cutoff and checks are in place, and the offline suite passes (17 passed). The live RAG and Demo tests are still flaky. The next fix is in the answer step, because it's the one that drops rows. The model can't guarantee a complete list, so the next option is to have code render the rows directly, not the model.

### Round 4: code renders the answer rows

**The issue.** The answer step sometimes left out rows it had been given. The fix is to let code write the task lines and the model write only the opening line.

**What we did.**
- `rows_to_text` in `src/llm/text2sql.py` now writes one line per row in code: `- description: status, due date or (no due date)`. The model writes one short opening line from the question, and nothing else. An empty result returns "No tasks found." without a model call.
- `task_line()` handles the 7-column `SELECT *` (id, description, due_date, created_at, assignee, tags, status). A query with a different number of columns is joined as-is, so complex queries still produce a line.
- Offline tests in `tests/test_answer.py` check the line format, the no-due-date case, the one-column case, and the empty case.
- Rule 6 now says to use all of the candidate ids and not pick a subset. This lowered the failures, but didn't remove them.

**What the live runs show.** The answer step is no longer the cause. The remaining failures come from the SQL step: the model sometimes writes `WHERE id IN (8)` for the business-materials question, even when the candidates are 8, 15 and 2. Across repeated runs, the RAG and Demo tests now pass 6 of 6 on some runs and fail one test on others.

**Next option.** Have code write the `WHERE id IN (...)` clause when the candidate list is not empty, instead of asking the model to write it. That makes the subject filter deterministic. The trade-off is that other filters in the same question, such as a status or date filter, would have to be combined in code too.

### Round 5: code pins the subject filter, and the answer is checked

**The issue.** With the model writing `WHERE id IN (...)`, it sometimes chose a subset of the retrieved tasks, and the RAG and Demo tests failed on some runs. See round 4. This is the grounding problem from `docs/RAG_PLAN.md`: the model wasn't required to use all of the retrieved context.

**What we did.**
- **Code writes the SQL when there is a subject.** `text_to_sql()` in `src/llm/text2sql.py` asks the topic step for the subject, runs the search, and if any tasks come back, returns `SELECT * FROM tasks WHERE id IN (...)` itself, with no model call. If there is no subject, the model writes the SQL from rules 1 to 5 as before. Rule 6 and the `{similar}` placeholder were removed from `sys_prompt.md`.
- **Generic words are dropped from the topic in code.** `topic_of()` removes the words in `NOT_A_SUBJECT` (`src/services/rules.py`), such as tasks, assignments, deadlines, done and overdue. If nothing is left, there is no search.
- **A warning, not a block.** After the answer is built, `unlisted_tasks()` in `src/server/sever.py` checks whether the answer names a task description that wasn't in the rows. If it does, the server logs a warning. The response doesn't change.
- **Tests.** Offline tests in `tests/test_answer.py` check that a subject pins the SQL and the model isn't called, that no subject goes to the model, that generic words are dropped from the topic, and the unlisted-task check.

**Why a bug showed up along the way.** Our first version pinned the SQL whenever the search returned anything. The topic step often returned generic words ("tasks assignments jobs duties") for questions like "Which tasks are done?", so those questions were pinned to unrelated tasks and lost their status or date filter. The prompt alone couldn't stop that: the model returned generic words about half the time even after we listed them as not a subject. Filtering the topic in code fixed it.

**Trade-off.** When a question has a subject and a date or status filter, such as "demo tasks due this week", the subject wins and the other filter is dropped. The plan is to combine them later, only if needed.

**Results.** Offline: 27 passed, 22 skipped. Full live run: 47 passed, 2 failed.
- "Show tasks assigned to Ali that are overdue" (complex test). The model adds `status = 'open'` on its own, so closed overdue tasks are left out. This is the old intermittent SQL failure and isn't caused by this change.
- "Find tasks related to communicating with customers" (RAG test). The topic wording changes between runs, and "Send invoice" scores close to the 0.33 cutoff, so it's in the candidates on some runs and not on others.

**What the warning means.** The check compares full task descriptions, so it catches an answer that names a task that wasn't retrieved. It can't catch an invented task that isn't in the database. Since code writes the task lines, it mostly guards the opening line the model writes.

### Round 6: the RAG plan, step by step

**What we did.** Finished the six steps in `docs/RAG_PLAN.md`. Steps 4 and 5 were done in round 5, so this round added the rest.
- **Step 1:** `task_text(description, tags)` in `src/database/embeddings.py` builds the text that gets embedded. `save_missing()` uses it.
- **Step 2:** `similar_tasks()` now returns `(id, description, score)`. `text_to_sql()` logs the ids and scores at info level, so retrieval can be checked apart from the answer.
- **Step 3:** The context is the rows, rendered in code by `task_line()`. No model receives it, because code writes the SQL and the task lines. We added a test instead of extra code: the rendered answer has one line per row and nothing else.
- **Step 6:** Ran the five RAG questions, the Demo question and the six chat cases three times.

**Where each step went.**

```mermaid
flowchart TD
    DOC["Step 1: task_text(description, tags)"] --> EMB[("task_embeddings")]
    Q["Question"] --> TOP["Topic call, then code drops generic words"]
    TOP --> RET["Step 2: similar_tasks returns (id, description, score), floor 0.30, margin 0.20"]
    EMB --> RET
    RET --> DEC{"Any tasks found?"}
    DEC -->|yes| PIN["Step 4: code writes WHERE id IN (...)"]
    DEC -->|no| MSQL["Model writes the SQL from rules 1 to 5"]
    PIN --> DB[("SQLite")]
    MSQL --> DB
    DB -->|rows| CTX["Step 3: code renders one line per row (the context)"]
    CTX --> OUT["Answer: opening line from the model, task lines from code"]
    CTX --> CHK["Step 5: unlisted_tasks warns if the answer names a task not in the rows"]
    TESTS["Step 6: five RAG questions + Demo, run three times"] -.-> OUT
```

**Results.**

| Check | Result |
|---|---|
| Offline suite | 30 passed, 22 skipped |
| Live RAG, Demo and chat cases, run 1 | 12 of 12 |
| Run 2 | 11 of 12: "communicating with customers" missed "Send invoice" |
| Run 3 | 12 of 12 |

**What it means.** The one miss is the same borderline case as before. The topic wording changes between runs, and "Send invoice" scores close to the 0.33 cutoff, so it's in the retrieved tasks on some runs and not on others. The fix would be a slightly lower cutoff or a more stable topic. It's not part of these six steps.

### Round 7: cutoff 0.33 → 0.30

**The issue.** "Find tasks related to communicating with customers" failed on some runs, because "Send invoice" fell just under the 0.33 cutoff.

**What we measured.** The topic wording changes between runs. Across six samples, "Send invoice" scored 0.31 to 0.36. The nearest unrelated tasks ("Finish report", "Update website content") scored about 0.27 to 0.28.

**What we did.** Lowered `MIN_SIMILARITY` to 0.30. It sits between the two groups: above the unrelated tasks, and below the lowest "Send invoice" score.

**What it means.** The margin is small on both sides, about 0.01 below the lowest "Send invoice" score and about 0.02 above the highest unrelated score. A different question or a larger task list could need another value, so check the scores before relying on it. A lower cutoff also lets more related extras in, which the "must include" checks allow.

**Results.**

| Check | Result |
|---|---|
| Offline suite | 30 passed, 22 skipped |
| Live RAG, Demo and chat cases, three runs | 12 of 12 each time |
| Full live suite, one run | 51 passed, 1 failed: "Show tasks assigned to Ali that are overdue", where the model adds `status = 'open'` on its own (the old intermittent flaw, unrelated to retrieval) |

### Round 8: an evaluation set, and a margin rule

**The issue.** Two weaknesses from the end of round 7:
1. The tests weren't independent evidence. We had chosen the tags, the data and the cutoff while looking at the same questions.
2. The cutoff margin was thin, and the "must include" tests ignored extra tasks, so we had never measured how many unrelated tasks the search returned.

**What we did.**
- **Labelled question set:** `tests/rag_eval_cases.json`. Each case has a question and the tasks it should find. Some cases have no matching task.
- **Two halves.** "dev" is for choosing settings. "heldout" is for scoring once, and never for choosing. The model wrote the held-out questions and labels from the task descriptions only, so they weren't shaped by our tags or scores. I corrected two labels by reading, before any scoring, and added two no-match questions. The first held-out set was used up when I looked at it, so it became dev, and the model wrote a second, fresh held-out set.
- **`scripts/rag_eval.py`.** It sweeps the floor and the margin through the same `select_related()` function the app uses, picks settings on dev, and reports precision, recall and F1 on held-out. Each question is tried three times, because the topic wording changes between runs.
- **`scored_tasks()` and `select_related()`** in `src/database/embeddings.py`. `scored_tasks` returns every task with its score. `select_related` applies the floor and the margin. `similar_tasks` is the two together.

**What we found.**

| Settings | Dev precision / recall / F1 | Held-out precision / recall / F1 |
|---|---|---|
| Floor 0.30, no margin (before) | 0.33 / 1.00 / 0.50 | 0.38 / 0.82 / 0.52 |
| Floor 0.30, margin 0.20 (now) | 0.59 / 0.99 / 0.74 | 0.63 / 0.74 / 0.68 |
| Floor 0.30, margin 0.15 | 0.64 / 0.96 / 0.77 | 0.70 / 0.61 / 0.66 |
| Floor 0.34, margin 0.06 (best on dev) | 0.82 / 0.79 / 0.81 | 0.94 / 0.54 / 0.68 |

- **The old setting was too loose.** At floor 0.30 with no margin, about six in ten of the returned tasks were unrelated. "Where can I get groceries?" also returned "Pay electricity bill" and "Water the house plants". The earlier "must include" tests could not see this.
- **A margin fixes most of that.** Requiring a task to score within 0.20 of the best match lifts held-out precision from 0.38 to 0.63, and held-out recall changes from 0.82 to 0.74.
- **The dev set can't pin the exact value.** Across the settings that use a margin, dev F1 stays within 0.77 to 0.81 and held-out F1 within 0.66 to 0.71. The choice is a precision-versus-recall preference more than something the data decides.

**What we chose, and why.** Floor 0.30 and margin 0.20. Dev recall is 0.99, which suits a "find my tasks" feature, and it's the smallest change from what we had. The setting was chosen from the dev numbers and the existing tests, not from the held-out score.

**Caveats.**
- The labels were written by a model, and they're loose in places. For "Which tasks are about paying bills or rent?" the model listed "Renew gym membership". Loose labels lower the measured precision and recall.
- The held-out set has 18 questions, and each is run 3 times. It's enough to see the large effect of the margin, not enough to tell close settings apart.
- The held-out set has now been seen. A third, fresh set would be needed for another unbiased check.
- With margin 0.20, "Review project budget" (score about 0.37) sits just under the line (about 0.38) when "Pay electricity bill" scores 0.58 for financial obligations. The live test for that question passed in four runs, but it's close to the edge.

**Results.** Offline: 31 passed, 22 skipped. Live RAG, Demo and chat cases with margin 0.20: 12 of 12 in each of four runs.


## 9. Agents (`POST /agent`)

Branch `feature/agents`, PR #5. The full design, diagrams and guardrail table are in `docs/AGENTS_PLAN.md`.

### What we did
Added a second way to answer a question, beside `/chat`. `/chat` is a **workflow**: code fixes the steps (topic, search, SQL, answer) and the model fills in small pieces. `/agent` is an **agent**: the model runs in a loop, picks a tool each turn, sees the result, and stops when it can answer.

Why: the workflow can't do some things. A subject overrides every other filter ("finance tasks assigned to Ali" returns all finance tasks). It can't change tasks, ask which of two tasks you mean, or remember the last message. An agent can.

### How it works

```mermaid
flowchart TD
    Q["Question (and conversation_id)"] --> M["Model: pick a tool, or answer"]
    M -->|"tool call"| V["Code checks the tool name and arguments, runs it"]
    V --> DB[("SQLite")]
    V -->|"result, or Error: ..."| M
    M -->|"final answer"| A["Answer"]
    V -->|"write tool"| W["Preview, wait for the user's yes"]
```

| Piece | What it is | Where |
|---|---|---|
| Tools | Plain functions: `search_tasks`, `query_tasks`, `run_select`, `complete_task`, `reschedule_task`, `ask_user` | `src/llm/tools.py`, `ask_user` in `agent.py` |
| Loop | Calls the model, runs the tool it asks for, feeds the result back, stops at a final answer or after 6 calls | `run_agent()` in `src/llm/agent.py` |
| Memory | The message list per `conversation_id`, in the server process | `CONVERSATIONS` |
| Confirmation | A write is stored and previewed. Code checks the next message for "yes". The model is not asked | `state["pending"]` |
| Error recovery | A tool error goes back to the model as text, so it can retry | `run_tool()` |
| Check | A warning if the answer names a task no tool returned | `ungrounded()` |

Four ideas to keep:
- **Tools are the safety boundary.** The model only asks; code validates and runs. `query_tasks` takes typed filters and builds fixed SQL, so the model never writes SQL there.
- **The model can't confirm its own change.** Confirmation is a check in code on the user's next message.
- **A step limit is required.** Without it a confused model could loop forever.
- **Rules in the prompt are requests; checks in code are guarantees.** The same lesson as the RAG work, seen again below.

### What it means

Measured on 23 questions, one run each (`scripts/agent_eval.py`):

| | Recall | Precision | Model calls |
|---|---|---|---|
| Workflow (`/chat`) | 0.98 | 0.72 | 2.0 |
| Agent (`/agent`) | 0.85 | 0.88 | 2.6 |

- **The agent wins on a subject plus another filter.** Precision 1.00 on all four mixed questions, against 0.20 to 0.80 for the workflow.
- **The agent loses on vague wording.** Asked "Where can I get groceries?", the first prompt made it answer as a general question without calling a tool. Saying "every question is about the task list, always call a tool first" raised recall from 0.67 to 0.85. The workflow's topic step plus embeddings is still better at turning vague wording into a search.
- **It costs a little more:** about 2.6 model calls against 2.0.
- **The numbers are rough.** One run per question, the prompt was tuned after seeing the dev results, and the workflow's own numbers moved between runs.

**A bug the live check found.** "Which of my tasks are closed?" returned "No tasks found." Two causes. The model passed `assignee='my'`, although the prompt said not to, so code now ignores `my`, `me` and similar words, and an unknown name returns an error listing the real names. Then the model read "my tasks" as "assigned to me" and dropped everyone else's rows, so the prompt now says the whole list belongs to the user. The first two fixes are code and tested offline. The third is a prompt rule and is only checked by live runs.

**When to use which.** Use the workflow for single read-only questions: it is faster, cheaper and predictable. Use the agent for writes, mixed filters, follow-ups and clarifying questions.

**Limits.** Memory is lost on restart and never trimmed. Writes change the real database and there is no login. `add_task` is not built. The agent's answer text is written by the model, not rendered by code as in `/chat`.

**Results.** Offline: 52 passed, 22 skipped. Live writes and memory were checked on a copy of the database: preview, yes, a clarifying question, a second confirmed change.
