-- Sample tasks for local testing. Load after schema.sql.
-- Due dates are relative to today, so "due today", "kal" and "this week" queries always have something to find.
-- date('now', NULL) is NULL, so a task with no deadline gets an empty due_date.
-- created_at fills itself in from the column default in schema.sql.

INSERT INTO tasks (description, due_date) VALUES
    ('Buy milk',           date('now', '+1 day')),
    ('Finish report',      date('now', '+3 day')),
    ('Call dentist',       date('now', '-2 day')),
    ('Write diary entry',  NULL),
    ('Pay rent',           date('now', '+7 day')),
    ('Send invoice',       date('now', '-1 day')),
    ('Team standup notes', date('now'));
