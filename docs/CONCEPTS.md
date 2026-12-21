# Project concepts

Plain-language notes on the pieces of my-dairy and how they fit together.

## 1. The big picture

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
    S -->|JSON answer, sql, rows| C
    S -.->|traces| LS[LangSmith]
```

Each arrow is a step you can check on its own. The schema and sample data tell you what the database should hold, the console shows what it actually holds, and LangSmith shows what the model did.

## 2. Client

The client is whatever sends the question. Here that's Postman (or curl), which sends a request to the server and shows the response.

**Postman.** A tool for sending HTTP requests by hand. You set the method (`POST`), the URL (`http://localhost:8000/chat`) and a JSON body. The collection in `postman/` has the four prompts ready to send.

**The question.** The prompt is plain text in the request body, for example:

```json
{"prompt": "mere kaam dikhao"}
```

"mere kaam dikhao" is Hinglish for "show my tasks". The app takes any wording, as long as the model can turn it into SQL.

**One request, end to end:**

```mermaid
sequenceDiagram
    participant P as Postman
    participant S as Server /chat
    P->>S: POST /chat {"prompt": "mere kaam dikhao"}
    S-->>P: 200 {"answer", "sql", "rows"}
    Note over P,S: If the SQL is invalid, the server replies 400 with the error.
```

## 3. Server

**Endpoint (`/chat`).** An API is a doorway other programs use to talk to your code over the network. An endpoint is one specific door. `POST /chat` takes a JSON body with a `prompt` and returns the answer. The server doesn't care who sends the request, so Postman, curl and the tests all look the same to it.

**Business logic.** The rules that decide what the app does, kept apart from how it's connected to the outside world. Here the rules are "kaam means all tasks" and "kal means yesterday". They live in `src/services/rules.py`, which computes today's date and the "kal" date in Python. The model gets those dates as literal values, so it doesn't have to work them out. Keeping these in one place means a rule change touches one spot.

**Writing the SQL prompt.** The prompt is the instruction the model reads before it sees your question. The text lives in `src/llm/sys_prompt.md`. `sql_instructions()` in `src/llm/text2sql.py` fills its three placeholders:
1. Numbered rules: every row is a task, whole-table words mean no filter, filter by date only when a day is named, and use `due_date` (not `created_at`) for deadlines.
2. Date facts computed in Python, such as "Today is 2026-12-20" and "kal means 2026-12-19".
3. The schema from `schema.sql`.

The model writes SQL only. It doesn't work out the dates, and it never sees the Python code.

```mermaid
flowchart LR
    RULES["services/rules.py: ALL_TASK_WORDS, day_facts()"] --> INS["sql_instructions()"]
    SCH["schema.sql"] --> INS
    INS --> SYS["System prompt"]
    Q["Your question"] --> LLM["Model: gpt-4.1-mini"]
    SYS --> LLM
    LLM --> SQL["One SELECT statement"]
```

**LangChain.** A Python toolkit for working with language models. It gives every model the same interface, so swapping providers is a one-line change. The model here is `gpt-4.1-mini`, called through `ChatOpenAI` in `src/llm/text2sql.py`.

**Model.** A language model reads text and writes text. In this app it's used twice per request:
- turn the question into SQL,
- turn database rows into a plain-English answer.

**LangSmith traces.** A trace is a record of one request: each step, its inputs and outputs, how long it took and how many tokens it used. It's a call log for the model, and it's how you find out whether a wrong answer came from bad SQL, bad data or a bad final sentence.

```mermaid
flowchart TD
    R["my-dairy-request (one POST /chat)"] --> T1["text_to_sql"]
    T1 --> M1["ChatOpenAI: write SQL"]
    R --> Q["SQLite runs the SQL"]
    R --> T2["rows_to_text"]
    T2 --> M2["ChatOpenAI: write answer"]
```

## 4. Database

**Relational database (SQLite).** Data lives in tables made of rows and columns. Tables can be linked by keys. SQLite stores the whole database in one file, `src/database/database.db`, and needs no separate server.

**Schema (data model).** The blueprint: which tables exist, which columns they have and what type each column holds. The model must follow the schema, because a query can only use columns that exist. It lives in `src/database/schema.sql`.

```mermaid
erDiagram
    TASKS {
        INTEGER id PK
        TEXT description "required"
        TEXT due_date "YYYY-MM-DD, may be empty"
        TEXT created_at "defaults to today (local date)"
    }
```

**Dates and time zones.** SQLite's `date('now')` returns the UTC date, while Python's `date.today()` returns your local date. Near midnight they can differ. That's what caused the earlier failures: the sample data used the UTC date, but the model was told the local date. The fix is `date('now', 'localtime')` in `schema.sql` and `sample-data.sql`, so both sides use your computer's date.

```mermaid
flowchart TD
    CLK["Clock: 17:11 PST on Dec 20 (UTC is already Dec 21)"] --> LT["Local date: 2026-12-20"]
    CLK --> UTC["SQLite date('now'): 2026-12-21"]
    LT --> PY["Python date.today() and date('now', 'localtime') agree"]
    UTC --> BAD["Sample data one day off from the model's today"]
```

**Sample test data.** Fake rows you load for testing, so you never use real data. They live in `src/database/sample-data.sql`. Good sample data includes edge cases, such as a task with no due date.

**SQL.** The language for talking to a relational database. The four everyday operations:

| Command | Does | Example |
|---|---|---|
| `SELECT` | reads rows | `SELECT * FROM tasks;` |
| `INSERT` | adds rows | `INSERT INTO tasks (description) VALUES ('Buy milk');` |
| `UPDATE` | changes rows | `UPDATE tasks SET due_date = '2026-12-25' WHERE id = 1;` |
| `DELETE` | removes rows | `DELETE FROM tasks WHERE id = 1;` |

**SQL console.** A place where you type SQL straight into the database to see what it really holds. In this project, `scripts/db.sh console` opens it, and `scripts/db.sh reset` rebuilds the database from `schema.sql` and `sample-data.sql`.

**Build flow:**

```mermaid
flowchart LR
    SC[schema.sql] --> DB[(database.db)]
    SD[sample-data.sql] --> DB
    DB --> CON[SQL console]
    DB --> APP[Server reads rows]
```

## 5. Tests

- **Offline tests** replace the model with fixed SQL. They check the endpoint and the database, and they send nothing to OpenAI or LangSmith. They also check the rules in `tests/test_rules.py`: "kal" resolves to yesterday's date, and the prompt includes the rules. The offline SQL uses literal dates from Python, the same form the model is asked to write.
- **Live tests** call the real model with the three test cases (`RUN_LIVE=1`). They check that the model's SQL returns the right rows. They cost money and are non-deterministic.

## 6. Test cases

| Prompt | Meaning | Expected tasks |
|---|---|---|
| `List my kaams` | all tasks ("kaam" = task) | all seven |
| `List my tasks due today` | `due_date = today` | Team standup notes |
| `kal ka kaam` | `due_date = yesterday` | Send invoice |
| `mere kaam dikhao` | "show my tasks" | all seven |
