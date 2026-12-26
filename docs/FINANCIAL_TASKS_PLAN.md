# "Show financials tasks": how it works, and how to get only Pay rent and Send invoice

**Status: plan only. Nothing here is built yet.** The measurements below were run once, in memory, and changed no files or database rows.

**The goal.** For the question `show financials tasks`, the answer must contain exactly two tasks: id 5 (Pay rent) and id 6 (Send invoice).

## 1. The file your dad sent: `task_embeddings.py`

The file has one function, `generate_task_embeddings()`. It does the "ahead of time" half of the embedding search:

```mermaid
flowchart LR
    A["Open the SQLite database"] --> B["SELECT id, description FROM tasks"]
    B --> C["For each task: embed(description) gives a list of numbers"]
    C --> D["INSERT OR REPLACE into task_embeddings (task_id, json of the numbers)"]
    D --> E["commit, return how many tasks"]
```

In words:
1. It reads every task's id and description.
2. It turns each description into an embedding (a list of numbers that captures meaning) with the shared `embed()` function.
3. It saves the numbers as JSON text in the `task_embeddings` table. `INSERT OR REPLACE` means a task that already has a vector gets a new one.
4. At the bottom, `if __name__ == "__main__"` makes it run when you start the file directly.

It stores vectors only. It does not search. Searching is the other half: embed the question's topic, compare it with every stored vector, and keep the closest tasks (`docs/EMBEDDINGS_EXPLAINED.md`).

**How it differs from our `save_missing()` in `src/database/embeddings.py`**

| | Dad's file | Ours |
|---|---|---|
| Text that is embedded | The description only | The description plus the tags (`task_text`) |
| Which tasks | All, every run | Only tasks with no vector yet |
| Existing vectors | Replaced, so they never go stale | Kept, so they go stale if the text changes |
| Cost of a run | One embedding call per task, each time | One call per new task |
| Database access | Its own `sqlite3.connect` | The shared `execute_query` |

Two things to know:
- **The two `_name_` / `_main_` lines are probably a paste artifact.** Chat apps strip the double underscores. It must be `__name__ == "__main__"`, or the function never runs from the command line.
- **Dad's replace-everything behaviour is useful here.** When we change a task's text, the stored vector must be refreshed. Ours does not do that today.

## 2. What happens to "show financials tasks" today

```mermaid
flowchart TD
    Q["show financials tasks"] --> TOP["Model names the subject: financials finance accounting budgeting bookkeeping"]
    TOP --> EMB["Embed that topic"]
    EMB --> SC["Cosine score against every stored task vector"]
    SC --> SEL["Keep tasks with score at least 0.30 and within 0.20 of the best"]
    SEL --> SQL["Code writes WHERE id IN (...)"]
```

I measured the scores for that topic, once, on your dad's setup (the 15 tasks in your screenshot, short descriptions, no tags):

| Rank | Task | Score |
|---|---|---|
| 1 | **11 Review project budget** | 0.34 |
| 2 | **6 Send invoice** | 0.33 |
| 3 | **5 Pay rent** | 0.31 |
| 4 | 2 Finish report | 0.28 |

All three pass the floor and the margin, so today the answer is ids 11, 6 and 5. With the bare topic "financials" the result is worse: "Finish report" ranks first (0.36) and Pay rent and Send invoice both score 0.26, so only Finish report is kept.

## 3. Why a cutoff can't fix it

The scores are low and bunched together. Review project budget scores **above** Send invoice and Pay rent. Raising the floor or narrowing the margin would drop 5 and 6 before it dropped 11. No threshold keeps 5 and 6 and excludes 11.

The reason is meaning, not a bug. A project budget really is a financial item. The embedding is doing its job. To return only 5 and 6, **the data has to say what we mean by "financials".**

## 4. Options

| Option | What it is | Result | Cost |
|---|---|---|---|
| A. Tune floor and margin | Change `MIN_SIMILARITY` and `MARGIN` | Cannot work (section 3) | None |
| B. Tags on 5 and 6 only | Add `financials, payments, money` to the tags (or description) of Pay rent and Send invoice, then re-embed those two | Measured: ids 5 and 6 only, for all three topics tried | Small: two data edits and a refresh |
| C. A category column | Add `category` to `tasks`. The topic step picks a category from a fixed list, and code filters `WHERE category = 'finance'` | Exact, because it is a plain filter | Larger: schema change, labelling every task, topic prompt change |

**Measured result for option B** (15-task data, tags on ids 5 and 6 only, run once per topic):

| Topic | Scores of 5 / 6 | Next best | Kept |
|---|---|---|---|
| financials finance accounting budgeting bookkeeping | 0.56 / 0.54 | 11 at 0.33 | **5, 6** |
| financials | 0.57 / 0.53 | 2 at 0.36 | **5, 6** |
| financials finance money payments | 0.69 / 0.66 | 2 at 0.30 | **5, 6** |

Tagging 5 and 6 lifts them about 0.25 above everything else, so the margin rule (within 0.20 of the best) drops the rest.

**Fragile spot.** If task 11 is also tagged (for example `budgeting, planning`), it rose to 0.43 for the first topic and was kept again (5, 6, 11). So the rule is: tag 5 and 6 with the word "financials", and do not give 11 a financial-sounding tag.

**Recommendation.** Do B first. It's a data change, it keeps the code as it is, and it matches the earlier lesson that better data fixed more than tuning. Go to C only if B proves too fragile as more tasks are added, because C is the only option that guarantees an exact set.

## 5. Two things to decide before building

**1. Which data set is the test run on?** The screenshot shows 15 tasks with short descriptions and no `tags` column. The repo's `sample-data.sql` has 20 tasks with tags. The extra five include "Pay electricity bill" (16) and "Renew car insurance" (17), which are plainly financial too. On the 20-task data the same question returns 11, 16, 6, 17 and 5 today. So "only 5 and 6" is true for the 15-task data, but on the 20-task data we would have to either label 16 and 17 as not financial, which is wrong, or remove them, or accept that the right answer there is 5, 6, 16 and 17.

**2. It conflicts with an existing test.** Our RAG question "financial obligations" expects Pay rent and **Review project budget**. If 11 must stay out of "financials", that test and its labels need a decision. The two questions can both hold only if "obligations" and "financials" are allowed to mean different things in the data.

## 6. Plan (not started)

| Step | What | Test |
|---|---|---|
| 1 | Decide the data set and the expected set for "financials" (section 5) | None, a decision |
| 2 | Add the financial tags to tasks 5 and 6 only | Offline: the tags appear in `task_text` |
| 3 | Refresh stored vectors when a task's text changes (replace instead of skip, as in dad's file), so an edit is not ignored | Offline: change a tag, run the refresh, the vector changes |
| 4 | Live test: "show financials tasks" must return **exactly** Pay rent and Send invoice, run three times | A strict check: no other task may appear. Our current "must include" check cannot show this, because it allows extras |
| 5 | Run the other RAG questions and `scripts/rag_eval.py` to check nothing else got worse | The 12 live RAG and Demo cases, and precision and recall on the evaluation set |

## 7. What to remember

- Embedding search finds what is **close in meaning**, not what you mean by a word. "Financial" covers budgets, bills and insurance. A smaller answer needs a smaller definition in the data.
- Tags are the cheapest way to state that definition, because they are embedded with the description.
- Changing text means the stored vector is out of date until it is re-embedded.
- An exact expected set needs a strict test. "Must include" passes even when extras appear.
