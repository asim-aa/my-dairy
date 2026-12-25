CREATE TABLE tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    description TEXT NOT NULL,
    due_date TEXT,
    created_at TEXT NOT NULL DEFAULT (date('now', 'localtime')),
    assignee TEXT,
    tags TEXT,
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'closed'))
);

CREATE TABLE task_embeddings (
    task_id INTEGER PRIMARY KEY REFERENCES tasks(id),
    vector TEXT NOT NULL
);
