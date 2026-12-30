# How the embedding search works

The short version: turn the question's subject into numbers, turn every task into numbers once, compare the two with cosine, and keep the tasks that score high enough. The code is `src/database/embeddings.py`. The history of how we tuned it is in `docs/CONCEPTS.md` section 8.

## 1. The idea

An **embedding** is a list of numbers that captures what a text means. Texts with similar meaning get lists that point in a similar direction, even when they share no words. "demo" and "Prepare presentation slides" have no word in common, but their lists point the same way.

**Cosine similarity** measures how much two lists point the same way: 1 means the same direction, 0 means unrelated.

## 2. Two phases

```mermaid
flowchart TD
    subgraph before["Ahead of time (once per task)"]
        T["Task: description + tags"] --> TT["task_text()"]
        TT --> E1["Embedding model"]
        E1 --> DB[("task_embeddings table: one vector per task")]
    end
    subgraph now["At question time (once per question)"]
        Q["Question"] --> TOP["Model names the subject, code drops filler words"]
        TOP --> E2["Same embedding model"]
        E2 --> QV["Topic vector"]
        QV --> COS["scored_tasks(): cosine against every stored vector"]
        DB --> COS
        COS --> SEL["select_related(): floor and margin"]
        SEL --> OUT["Related tasks (id, description, score)"]
    end
```

| Phase | What happens | Cost |
|---|---|---|
| Ahead of time | `save_missing()` embeds every task that has no vector yet and stores it as JSON text | One embedding call per new task |
| At question time | The topic is embedded, then compared with the stored vectors in Python | One embedding call per question |

Tasks are **not** re-embedded on each question. Only the topic is.

## 3. Step by step

1. **Build the task text.** `task_text(description, tags)` gives `"Buy milk...: groceries, shopping, food"`. The tags add the words people use when they ask for a task.
2. **Store the vectors.** `save_missing()` embeds that text and saves the list of numbers in `task_embeddings`. Run it again after adding tasks: `PYTHONPATH=src .venv/bin/python -m database.embeddings`.
3. **Find the topic.** The model names the question's subject, such as "demo presentation". Code removes list and filter words (tasks, done, overdue, a person's name). If nothing is left, there is no search.
4. **Embed the topic** with the same model that embedded the tasks.
5. **Score every task.** `scored_tasks(topic)` applies cosine between the topic vector and each stored vector, and returns `(id, description, score)`, best first.
6. **Keep the related ones.** `select_related()` applies two tests, below.

## 4. Floor and margin

A task is kept only if it passes both:

| Test | Setting | Meaning |
|---|---|---|
| Floor | `MIN_SIMILARITY = 0.30` | Its score is at least 0.30, so unrelated tasks are dropped |
| Margin | `MARGIN = 0.20` | Its score is within 0.20 of the best score, so weak matches don't ride along when something matches far better |

Example with scores 0.9, 0.8, 0.5 and 0.2 (the numbers in the offline test):
- 0.2 fails the floor.
- 0.5 passes the floor but is 0.4 below the best (0.9), so it fails the margin.
- 0.9 and 0.8 are kept.

Without the margin, about six in ten returned tasks were unrelated. With it, held-out precision went from 0.38 to 0.63, and recall went from 0.82 to 0.74. The values were chosen by measuring with `scripts/rag_eval.py`. They are a trade-off, not an exact answer.

## 5. What happens next

If any tasks are kept, code writes `SELECT * FROM tasks WHERE id IN (...)` with no model call, and code writes the task lines of the answer. If none are kept, the model writes the SQL from the prompt rules instead.

## 6. Things to remember

- **Use the same embedding model for tasks and topics.** Vectors from different models can't be compared. Both use `text-embedding-3-small`.
- **Embed the topic, not the whole question.** Filler words like "are there any" pull scores toward unrelated tasks.
- **Change a task's description or tags, and its stored vector goes stale.** `save_missing()` only fills in tasks that have no vector. It does not refresh existing ones.
- **Scores are relative to this model and this data.** A new model or a much larger task list may need different floor and margin values.
- **Cosine runs in Python over every task.** That is fine for dozens or hundreds of tasks. A large list would need a vector index.

## 7. Where each piece lives

| Piece | Where |
|---|---|
| `task_text`, `save_missing`, `cosine`, `scored_tasks`, `select_related`, `similar_tasks` | `src/database/embeddings.py` |
| The embedding call | `src/llm/embeddings.py` |
| The topic step and the code-written SQL | `text_to_sql()` in `src/llm/text2sql.py` |
| Stored vectors | `task_embeddings` table in `src/database/schema.sql` |
| Offline tests | `tests/test_embeddings.py` |
| Measuring quality | `scripts/rag_eval.py`, `tests/rag_eval_cases.json` |
