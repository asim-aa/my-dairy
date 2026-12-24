# RAG in my-dairy: concept, then implementation plan

Permanent design note for the RAG work. Status of each step is in the table below; the full history is in `docs/CONCEPTS.md` section 8.

## 1. What RAG is

RAG stands for **Retrieval-Augmented Generation**. It has three steps:

1. **Retrieve:** find the pieces of your data that are relevant to the question.
2. **Augment:** put only those pieces into the model's prompt.
3. **Generate:** the model writes the answer using those pieces.

```mermaid
flowchart LR
    Q["Question"] --> R["1. Retrieve: find relevant records"]
    DATA[("Your data")] --> R
    R --> A["2. Augment: put the records in the prompt"]
    Q --> A
    A --> G["3. Generate: model writes the answer"]
    G --> ANS["Answer grounded in the records"]
```

**Why it exists.** A model only knows what was in its training data, not your tasks. You could paste every task into the prompt, but that gets expensive and slow as the data grows, and the model gets distracted by irrelevant rows. RAG sends only the relevant rows.

## 2. The pieces

| Piece | Meaning | In this app |
|---|---|---|
| Document | One unit of your data that can be retrieved | One task |
| Embedding | A list of numbers that captures meaning | Stored per task in `task_embeddings` |
| Retriever | Finds the best documents for a question | `similar_tasks()` with the 0.33 cutoff |
| Augmented prompt | The question plus the retrieved documents | Today: the candidate ids in rule 6 of `sys_prompt.md` |
| Generator | The model that writes the answer | The answer step in `rows_to_text()` |

## 3. Where my-dairy already is

Our pipeline already has a retriever. It's just not called RAG in the code yet.

```mermaid
flowchart TD
    Q["Question"] --> TOP["Topic call: 'demo presentation'"]
    TOP --> RET["Retriever: cosine search over task_embeddings, cutoff 0.33"]
    RET -->|"candidate ids"| SQL["SQL call: WHERE id IN (...)"]
    SQL --> DB[("SQLite")]
    DB -->|"rows"| ANS["Answer step: model writes the opening line, code writes one line per row"]
    ANS --> OUT["Response"]
```

**Mapping to RAG:**
- Retrieve = the embedding search (`similar_tasks`).
- Augment = the candidate ids go into the SQL prompt.
- Generate = the SQL step and the answer step.

**What is not RAG yet.** The SQL step decides *which rows to read* from the candidates, and the model only sees the ids and descriptions. It never sees the full task details (tags, due dates) when it decides. The answer step only sees the rows that SQL returned. So if retrieval or SQL misses a task, nothing downstream can recover it.

## 4. What is missing, and why it matters

Our open failures are retrieval-quality problems:

- **The SQL step sometimes writes `WHERE id IN (8)`** when the candidates were 8, 15 and 2. The model chose a subset. This is a grounding problem: the model isn't required to use all of the retrieved context.
- **Cutoff is a fixed number.** It was tuned on one case and works on these questions only by measurement.
- **No check that the answer is grounded.** Nothing confirms every answer task came from retrieval.

A stronger RAG design makes the retrieved context the only input to generation, and checks the result.

## 5. Implementation plan (step by step)

Each step is small, testable, and matches the concepts already in `docs/CONCEPTS.md`.

### Step 1: Document text per task
- **What:** one function that builds the text stored for each task: description plus tags.
- **Why:** the document is what gets embedded and retrieved. Right now `save_missing()` builds it inline.
- **Test:** an offline unit test checks the text for a task with and without tags.

### Step 2: Retriever returns scored documents
- **What:** `similar_tasks()` returns `(id, description, score)` instead of two fields.
- **Why:** scores let us log, test, and tune retrieval separately from generation.
- **Test:** offline test with the fake 2-number embedding checks the score order and the cutoff.

### Step 3: Build the context in code, not in the prompt
- **What:** code builds the context block (the retrieved tasks with full details) and passes it to the model.
- **Why:** the context is the same every time for the same question, and code can check it.
- **Test:** offline test checks the context contains every candidate and nothing else.

### Step 4: Pin the SQL to the retrieved ids
- **What:** code writes `WHERE id IN (...)` from the retrieved ids when any exist. The model only writes the other filters (dates, status, assignee), if any.
- **Why:** this removes the subset problem. The model no longer chooses which retrieved documents to use.
- **Test:** offline test with a fixed candidate list checks the SQL text. Live test: the RAG and Demo questions pass across repeated runs.
- **Trade-off:** a question with a subject and another filter, such as "done" or a date, needs the filter combined in code. We would start with the subject-only case and add combined filters in a later step.

### Step 5: Groundedness check
- **What:** after the answer is built, code checks that every task line came from the rows, and that no task name appears that wasn't retrieved.
- **Why:** this catches an answer that invents or mixes up tasks.
- **Test:** offline test with a fake answer that names an unretrieved task must fail the check.

### Step 6: Evaluate with the RAG test set
- **What:** run the five RAG questions and the Demo question three times, and record the results in `docs/CONCEPTS.md`.
- **Why:** RAG quality is measured by repeated runs, not one pass.

## 6. Glossary

- **Chunk:** a piece of a document. Our documents are whole tasks, so a chunk is one task.
- **Recall:** the share of the expected documents that the retriever returned. The "must include" check in our tests measures this.
- **Precision:** the share of returned documents that were relevant.
- **Grounding:** the answer uses only retrieved context.
- **Hallucination:** the answer states something that isn't in the context.

## 7. Decisions made

1. **Code writes the whole SQL when there is a subject** (option B). Questions with no subject still go to the model. Combining a subject with a date or status filter is left for later.
2. **The groundedness check only logs a warning.** It can be made to block once the tests show it is reliable.

## 8. Status

| Step | Status |
|---|---|
| 1. Document text per task | Done in part: description plus tags is built in `save_missing()` |
| 2. Retriever returns scores | Not done |
| 3. Build the context in code | Done for the SQL filter: code writes the ids |
| 4. Pin the SQL to the retrieved ids | Done (`text_to_sql()`) |
| 5. Groundedness check | Done as a warning (`unlisted_tasks()` in `sever.py`) |
| 6. Evaluate with the RAG test set | Done once: see `docs/CONCEPTS.md` section 8, round 5 |
