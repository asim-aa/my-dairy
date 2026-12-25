# AI agents in my-dairy: concept, then implementation plan

Design note for the agent layer, built on branch `feature/agents`. Sections 1 to 8 are the concept and the plan. **Section 9 shows what was built and where each part runs**, section 10 has the measured results, and section 11 is the status table. The RAG work this builds on is in `docs/RAG_PLAN.md` and `docs/CONCEPTS.md` section 8.

## 1. What an agent is

An **agent** is a model running in a loop. On each turn it chooses what to do next from a list of **tools**, sees the tool's result, and chooses again, until it decides it is done.

1. **Think:** the model reads the question and everything that has happened so far.
2. **Act:** it asks for one tool call, such as `search_tasks("demo")`.
3. **Observe:** code runs the tool and gives the result back to the model.
4. **Repeat or stop:** the model either calls another tool or writes the final answer.

```mermaid
flowchart TD
    Q["User question"] --> M["Model: decide the next step"]
    M -->|"calls a tool"| T["Code runs the tool"]
    T -->|"result goes back"| M
    M -->|"has enough information"| A["Final answer"]
```

The key difference is **who decides the path**. In a fixed pipeline, the programmer decides the steps and the model fills in one piece. In an agent, the model decides the steps at run time.

| | Workflow (our app today) | Agent |
|---|---|---|
| Who picks the next step | Code, written in advance | The model, each turn |
| Number of model calls | Fixed (topic, optionally SQL, intro) | Varies with the question |
| Predictable | Yes, same path every time | Less so, the path can differ between runs |
| Good for | Questions with one known shape | Questions that need several steps, or a step that depends on the last result |

## 2. Where my-dairy is today

Our chat is a **workflow**, not an agent. Every question takes the same path. The model is only asked for one small thing at each stage.

```mermaid
flowchart TD
    Q["Question"] --> TOP["Model: name the subject"]
    TOP --> RET["Code: similar_tasks, floor 0.30, margin 0.20"]
    RET --> DEC{"Tasks found?"}
    DEC -->|yes| PIN["Code writes WHERE id IN (...)"]
    DEC -->|no| MSQL["Model writes the SQL from rules 1 to 5"]
    PIN --> DB[("SQLite")]
    MSQL --> DB
    DB --> OUT["Code renders the task lines, model writes one opening line"]
    OUT --> CHK["Code: unlisted_tasks warns"]
```

What the model decides today: the subject word, the SQL when there is no subject, and the opening line. Everything else is code. That is deliberate: the RAG work moved decisions out of the model because the model kept making them badly (dropping rows, picking subsets).

## 3. Why we would need agents

Our known limits are all things a fixed path cannot do. Each one maps to an agent ability.

| Limit today | Example question | Why a fixed path fails | What an agent does |
|---|---|---|---|
| A subject overrides other filters | "demo tasks due this week" | One path: either the subject or the SQL filters, not both | Calls `search_tasks("demo")`, then `query_tasks(ids=[...], due="this week")` |
| Read-only | "Mark the invoice task done" | No step exists that changes data | Searches, confirms the right task, calls `complete_task(id)` |
| One query per question | "Move all of Ali's overdue tasks to Friday" | Needs a read, then several writes that depend on the read | Reads the list, then calls `reschedule_task` for each |
| A SQL error is a dead end | Model writes a bad column name, HTTP 400 | Nothing reads the error and retries | Sees the error text and fixes the query |
| No clarifying questions | "Finish the report" when two tasks match | The pipeline must answer or return nothing | Asks "Which one: Finish report or Finish quarterly report?" |
| No memory between messages | "And the ones due tomorrow?" | Each `/chat` call starts blank | Keeps the conversation and resolves "the ones" |

**What an agent costs.** Each loop turn is another model call, so questions get slower and more expensive. The path can vary between runs, which makes tests harder. A model with write tools can do the wrong thing, so it needs guardrails.

**Our honest position.** For single read-only questions such as "Which tasks are done?", the workflow is better: faster, cheaper, and the tests already prove it works. An agent earns its place only when we add **writes**, **multi-step requests**, **follow-ups** or **clarification**. If none of those are wanted yet, the right choice is to keep the workflow.

## 4. The pieces of an agent

| Piece | Meaning | In this app |
|---|---|---|
| Model | Decides the next step | The same `ChatOpenAI` in `src/llm/text2sql.py`, with tools bound to it |
| Tools | Functions the model may request, each with a name, description and typed arguments | Wrappers around code we already have (see section 5) |
| Loop | Runs tool, feeds the result back, asks the model again | New, about 25 lines |
| State | The message history of this run | A list of messages, passed on every turn |
| Stop rule | When the loop ends | The model answers without a tool call, or a step limit is hit |
| Guardrails | What the model is not allowed to do | Read-only tools first, confirmation before writes, step limit, validated arguments |

**Tools are the safety boundary.** The model never touches the database. It can only ask for a tool, and code validates the arguments and runs it. That matches the rule we already follow: the model proposes, code decides.

## 5. How it would fit here

The existing functions become tools. Most of the work is wrapping what exists.

| Tool | Does | Built from |
|---|---|---|
| `search_tasks(topic)` | Finds tasks about a subject; returns `(id, description, score)` | `similar_tasks()` in `src/database/embeddings.py` |
| `query_tasks(ids, status, assignee, due_from, due_to)` | Returns task rows using typed filters | New, code writes the SQL from the arguments, so no model-written SQL |
| `run_select(sql)` | Optional fallback for questions the typed filters do not cover | `execute_query()`, restricted to `SELECT` |
| `complete_task(id)` | Sets status to closed | New, a parameterized `UPDATE` |
| `reschedule_task(id, due_date)` | Changes the deadline | New |
| `add_task(description, due_date, assignee, tags)` | Creates a task and its embedding | **Not built.** Left out to keep the first version small. |
| `ask_user(question)` | Stops the loop and returns a question to the user | New |

```mermaid
flowchart TD
    Q["POST /chat"] --> LOOP["Agent loop, step limit 6"]
    LOOP --> M["Model with tools bound"]
    M -->|"tool call"| V["Code validates the arguments"]
    V --> TOOLS["search_tasks, query_tasks, complete_task, ..."]
    TOOLS --> DB[("SQLite")]
    TOOLS --> EMB[("task_embeddings")]
    TOOLS -->|"result"| M
    M -->|"no tool call"| ANS["Answer text"]
    M -->|"ask_user"| CLAR["Question back to the user"]
    ANS --> CHK["unlisted_tasks check, as today"]
    V -.->|"write tool"| CONF["Needs confirmation first"]
```

**Two ways to build the loop.**

| Option | Dependency | Notes |
|---|---|---|
| A. Hand-written loop with `llm.bind_tools([...])` | None new. `langchain-core` and `langchain-openai` are installed | About 25 lines. You can see every step, which suits learning. Recommended first. |
| B. LangChain's agent helper (`langchain.agents.create_agent`, built on LangGraph) | `langchain` and `langgraph` are **not installed**; needs approval | Less code, adds state, checkpoints and tracing. Check the current docs before using, since this API changes between releases. |

The hand-written loop, in outline:

```python
tools = {"search_tasks": search_tasks, "query_tasks": query_tasks}   # name -> function
model = llm.bind_tools(list(tools.values()))
messages = [SystemMessage(AGENT_PROMPT), HumanMessage(question)]
for _ in range(MAX_STEPS):                       # step limit: the loop can never run forever
    reply = model.invoke(messages)
    messages.append(reply)
    if not reply.tool_calls:                     # no tool requested: this is the final answer
        return reply.content
    for call in reply.tool_calls:                # run each requested tool, give the result back
        result = tools[call["name"]](**call["args"])
        messages.append(ToolMessage(content=str(result), tool_call_id=call["id"]))
return "I could not finish this request."
```

## 6. Implementation plan (step by step)

Each step is small and testable, and each stops at a point where the app still works. Steps 1 to 3 are read-only and low risk. Writes start at step 4.

### Step 1: Read-only tools
- **What:** write `search_tasks` and `query_tasks` as plain functions with typed arguments. `query_tasks` builds its SQL in code from the arguments.
- **Why:** tools are the base of everything else, and they are testable without any model.
- **Test:** offline unit tests with the temp database: each filter alone and combined, empty results, invalid status rejected.

### Step 2: The loop, behind its own endpoint
- **What:** the loop from section 5 with a step limit, exposed as a new endpoint (for example `POST /agent`). `/chat` stays as it is.
- **Why:** it lets us compare the two paths on the same questions, and a failure cannot break the working one.
- **Test:** offline test with a fake model that returns a scripted tool call, then an answer. Checks the loop runs the tool, feeds the result back and stops. Another test checks the step limit ends a model that never stops.

### Step 3: Evaluate against the workflow
- **What:** run `tests/rag_eval_cases.json` and the 10 complex questions through both endpoints. Add the questions the workflow cannot answer, such as "demo tasks due this week".
- **Why:** an agent is only worth keeping if it fixes something. Record the results, the number of model calls and the time per question.
- **Test:** same live "must include" checks, run three times each because the path varies.

### Step 4: Write tools with confirmation
- **What:** add `complete_task` and `reschedule_task`. A write tool does not run on its first request. It returns a preview ("Mark 'Send invoice' as done?") and runs only after the user confirms in the next message.
- **Why:** the model can pick the wrong task. A confirmation step is the guardrail, and the global rule is that destructive actions must be confirmed.
- **Test:** offline: the first call changes nothing, the confirmed call changes exactly one row, an unknown id is rejected.

### Step 5: Clarification and conversation memory
- **What:** add `ask_user`, and keep the message history per conversation (a conversation id in the request).
- **Why:** this handles "which one?" and "and the ones due tomorrow?".
- **Test:** offline with a fake model: an ambiguous request returns a question, and the next message resolves it.

### Step 6: Error recovery
- **What:** return tool errors to the model as text instead of raising, so it can correct itself. Keep the step limit.
- **Why:** this replaces the HTTP 400 dead end.
- **Test:** a tool that fails once, then succeeds, ends in a correct answer.

### Step 7: Guardrails and logging
- **What:** log every tool call and its arguments at info level (the same way retrieval scores are logged). Keep the `unlisted_tasks` check on the final answer. Never let a tool run anything but `SELECT`, or a parameterized write.
- **Why:** with a model choosing steps, the log is how we find out what it did.
- **Test:** offline: the log lists each call. A write inside `run_select` is rejected.

## 7. Decisions to make before building

1. **Do we want an agent at all?** Decided: yes, for learning. The workflow is the better tool for today's read-only questions, but we build the agent to learn how it works, and compare the two in step 3.
2. **Replace `/chat` or run beside it?** Recommended: beside it (step 2), and replace only if step 3 shows the agent is at least as accurate.
3. **Raw SQL or typed filters?** Recommended: typed filters (`query_tasks`). The model then cannot write a bad query, and the existing "SQL runs as-is" risk in the README shrinks.
4. **Hand-written loop or LangGraph?** Recommended: hand-written first (option A). It adds no dependency.
5. **Confirmation style.** Recommended: two-turn, where the tool returns a preview and the user replies yes. It needs the conversation memory from step 5, so writes and memory may need to be built together.

## 8. Glossary

- **Agent:** a model in a loop that chooses tools and sees their results.
- **Tool:** a function the model may request, with a name, a description and typed arguments.
- **Tool call:** the model's request to run a tool. Code, not the model, runs it.
- **Workflow:** a fixed path written by the programmer, with model calls at set points.
- **Step limit:** the maximum number of loop turns, so a confused model cannot run forever.
- **Human in the loop:** a person approves an action before it runs. Our write confirmation is this.
- **Trace:** the record of every model call and tool call in a run. LangSmith already shows this for `/chat`.

## 9. What was built, and where each part runs

### 9.1 Files

| File | Job |
|---|---|
| `src/llm/tools.py` | The tools: `search_tasks`, `query_tasks`, `run_select`, `get_task`, `complete_task`, `reschedule_task`. Plain functions, testable with no model. |
| `src/llm/agent.py` | The loop (`run_agent`), the prompt, the tool dispatcher (`run_tool`), confirmation, memory, and the groundedness check. |
| `src/server/sever.py` | `POST /agent`. `POST /chat` is unchanged. |
| `tests/test_tools.py`, `tests/test_agent.py` | Offline tests. The agent tests use a scripted fake model, so they cost nothing. |
| `scripts/agent_eval.py` | Live comparison of the workflow and the agent. |

### 9.2 One question, start to finish (steps 2 and 6)

```mermaid
sequenceDiagram
    participant U as User
    participant E as POST /agent (sever.py)
    participant L as run_agent loop (agent.py)
    participant M as Model with tools bound
    participant T as Tools (tools.py)
    participant D as SQLite
    U->>E: prompt, optional conversation_id
    E->>L: run_agent(prompt, conversation_id)
    loop at most MAX_STEPS = 6
        L->>M: all messages so far
        M-->>L: a tool call, or a final answer
        alt tool call
            L->>T: run_tool checks the name and arguments
            T->>D: parameterized SELECT
            D-->>T: rows
            T-->>L: result as text (or "Error: ...")
            Note over L: result is added to the messages and logged
        else final answer
            L-->>E: answer, tools used, model_calls
        end
    end
    E-->>U: answer, tools, model_calls, conversation_id
```

What the model decides: which tool, and with which arguments, each turn. What code decides: whether the tool exists, whether the arguments are valid, when the loop stops, and everything that touches the database.

### 9.3 Writes need a yes, and the model cannot give it (step 4)

```mermaid
stateDiagram-v2
    [*] --> Idle
    Idle --> Waiting: model asks for complete_task or reschedule_task. preview() checks the id and date, nothing is changed
    Waiting --> Idle: next message is yes. Code runs the write, the model is not called
    Waiting --> Idle: any other message. The change is dropped, then the message is handled as a new question
    Idle --> Idle: read tools and ask_user
```

The model-facing functions `complete_task` and `reschedule_task` are real, but `run_tool` never calls them when the model asks. It only stores `(name, arguments)` in `state["pending"]` and shows a preview. The next message is checked **in code** against a list of yes words (`YES` in `agent.py`). This is why the model cannot confirm its own change.

### 9.4 Memory and clarifying questions (step 5)

```mermaid
flowchart LR
    R1["Message 1: pay the bill"] --> S[("CONVERSATIONS[id]: messages + pending")]
    S --> A1["ask_user: Which one: rent, electricity or invoice?"]
    R2["Message 2: the electricity one"] --> S
    S --> A2["Model sees both messages, asks for complete_task"]
    A2 --> P["Preview, waits for yes"]
```

`CONVERSATIONS` is a dict in the server process: one entry per `conversation_id`, holding the message list and any pending change. It is **lost on restart** and never trimmed, so a long conversation gets slower and more expensive. A request with no `conversation_id` starts a new one and the answer returns its id.

### 9.5 Errors go back to the model (step 6)

```mermaid
flowchart LR
    C["Model: query_tasks(status='done')"] --> R["run_tool"]
    R -->|"ValueError: status must be open or closed"| X["Tool message: Error: status must be..."]
    X --> M["Model reads the error"]
    M --> C2["Model: query_tasks(status='closed')"]
    C2 --> OK["rows"]
```

`run_tool` catches every exception from a tool and returns it as text. The step limit still applies, so a model that keeps failing ends with "I could not finish this request." and not a loop.

### 9.6 Guardrails and logging (step 7)

| Guardrail | Where | Checked by |
|---|---|---|
| The model can only ask for six named tools | `MODEL = llm.bind_tools([...])` | `test_the_model_can_ask_for_exactly_these_tools` |
| Tool SQL is fixed, values are parameters | `query_tasks`, the write tools | `test_query_tasks_treats_values_as_data_not_sql` |
| `run_select` runs only a statement starting with `SELECT` (SQLite also refuses two statements at once) | `tools.run_select` | `test_run_select_refuses_anything_but_select` |
| Writes need a yes typed by the user | `state["pending"]` in `run_agent` | `test_anything_but_yes_cancels_the_change` and the write tests |
| At most 6 model calls per message | `MAX_STEPS` | `test_step_limit_stops_a_model_that_never_stops` |
| Every tool call and confirmation is logged at info level (`tool call: query_tasks {...}`); tool errors at warning level | `run_agent`, `run_tool` | `test_every_tool_call_is_logged` |
| A warning if the answer names a task no tool returned | `ungrounded()` | `test_ungrounded_finds_a_task_no_tool_returned` |

### 9.7 How to run

```bash
PYTHONPATH=src .venv/bin/uvicorn server.sever:app
curl -X POST localhost:8000/agent -H 'content-type: application/json' -d '{"prompt":"Show finance tasks assigned to Ali"}'
# continue the same conversation with the conversation_id from the answer; "yes" confirms a pending change
curl -X POST localhost:8000/agent -H 'content-type: application/json' -d '{"prompt":"mark Pay rent done"}'
PYTHONPATH=src .venv/bin/python scripts/agent_eval.py    # live comparison, calls OpenAI
```

**Writes change the real database.** Reset it with `scripts/db.sh` if you test them.

## 10. Results: workflow against agent (step 3)

`scripts/agent_eval.py`: 19 dev questions from `tests/rag_eval_cases.json` plus 4 mixed questions (a subject plus another filter), one run per question. Recall is the share of expected tasks named in the answer. Precision is the share of named tasks that were expected.

| Run | Path | Mean recall | Mean precision | Mean model calls | Mean seconds |
|---|---|---|---|---|---|
| 1, first prompt | Workflow | 1.00 | 0.65 | 2.0 | 2.2 |
| 1, first prompt | Agent | 0.67 | 0.87 | 2.3 | 2.8 |
| 2, after the prompt fix | Workflow | 0.98 | 0.72 | 2.0 | 22.0 (one slow call) |
| 2, after the prompt fix | Agent | 0.85 | 0.88 | 2.6 | 2.9 |

The workflow numbers differ between runs even though nothing in it changed (the topic wording varies), so one run per question is a rough guide only.

**What we learned**

- **The agent wins on mixed filters.** On the four questions that combine a subject with another filter, the agent got precision 1.00 on all four (in run 2) and the workflow 0.20 to 0.80, because the workflow's subject overrides the filter. This is the limit from section 3 that the agent fixes.
- **The agent loses on paraphrased questions.** In run 1 it treated "Where can I get groceries?" as a general question and answered without calling any tool (1 model call, recall 0). Telling it in the prompt that every question is about the task list, and to always call a tool first, raised recall from 0.67 to 0.85. It still misses some, such as "preparing business materials" and "vacation to a tropical island". The workflow's topic step plus embeddings is more reliable at turning vague wording into a search.
- **The agent costs a little more.** About 2.6 model calls against 2.0, and about 3 seconds against 2.
- **The prompt was changed after seeing the dev results**, so run 2 is not an independent test. The 4 mixed questions were written before run 1 and were not tuned.
- **Not done:** the plan said three runs per question. This was one run, to keep the cost low. The 10 complex questions were not run through the agent.

**Live check of writes and memory** (one conversation, on a copy of the database, not the real one):

| Message | Tools called | Result |
|---|---|---|
| Mark the Buy milk task as done | `search_tasks`, `complete_task` | Preview: "Mark 'Buy milk...' as done? Reply yes to confirm." |
| yes | none (code ran it) | "Marked 'Buy milk...' as done" |
| pay the bill | `search_tasks`, `ask_user` | Asked which of three tasks |
| the electricity one | `complete_task` | Preview for "Pay electricity bill" |
| yes | none | "Marked 'Pay electricity bill' as done" |
| And which of my tasks are closed? | `query_tasks` | **"No tasks found."** Wrong: closed tasks exist. Fixed afterwards, see 10.1. |

### 10.1 Bug found in the live check: "my tasks" returned nothing

**Cause (two parts).** The model called `query_tasks(assignee='my')` or `'me'`, although rule 4 said those words are not names. No assignee is called "my", so the filter matched no rows. Even after code ignored that value, the model read "my tasks" as "assigned to me", saw other people's names in the result, and answered "No tasks found."

**Fix.**

| Part | Fix | Where |
|---|---|---|
| A pronoun passed as a name | Code drops `my`, `me`, `mine` and similar (`PRONOUNS`), so it is no filter | `query_tasks` in `tools.py` |
| A name that matches nobody (a typo, "someone") | The tool raises an error that lists the real assignees. The error goes back to the model (9.5), which tries again | `query_tasks` |
| The model dropping rows because of their assignee | Rule 4 now says the whole list belongs to the user, so "my tasks" means all tasks | `AGENT_PROMPT` in `agent.py` |

Parts 1 and 2 are enforced in code and tested offline. Part 3 is a prompt rule, so it is only checked by live runs. After the fix the four test questions ("my tasks closed", "my open tasks" and two others) answered correctly. The full comparison in section 10 was **not rerun** after this prompt change.

This repeats the lesson from the RAG work: a rule in the prompt is a request, a check in code is a guarantee.

## 11. Status

| Step | Where it lives | Status |
|---|---|---|
| 1. Read-only tools | `search_tasks()`, `query_tasks()` in `src/llm/tools.py` | Done |
| 2. The loop, behind its own endpoint | `run_agent()` in `src/llm/agent.py`, `POST /agent` | Done. Offline tests with a scripted model. |
| 3. Evaluate against the workflow | `scripts/agent_eval.py`, section 10 | Done, with limits: one run per question, prompt tuned on the dev questions |
| 4. Write tools with confirmation | `complete_task`, `reschedule_task`, `state["pending"]` | Done. Live check passed on a database copy. |
| 5. Clarification and memory | `ask_user`, `CONVERSATIONS` | Done. In memory only. |
| 6. Error recovery | `run_tool` | Done |
| 7. Guardrails and logging | `run_select`, `MAX_STEPS`, `ungrounded()`, info logs | Done. `ungrounded` only warns. |

## 12. Open issues and limits

- Recall on paraphrased questions is lower than the workflow's (0.85 against 0.98).
- Memory is in the server process only, grows without a limit, and `YES` is a short fixed list of words.
- `add_task` and deleting tasks are not built.
- The agent's answers are written by the model, not rendered by code as `/chat` does, so the format can vary. The rules ask for exact descriptions, and `ungrounded()` only logs when it is wrong.
- Both endpoints run the same real database. Nothing stops `/agent` writes in a shared setting: there is no login.
