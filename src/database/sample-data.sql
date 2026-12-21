-- Sample tasks for local testing. Load after schema.sql.
-- Due dates are relative to today, so "due today", "kal" and "this week" queries always have something to find.
-- 'localtime' uses your computer's date, the same date the app gives the model. Without it, SQLite uses UTC.
-- date('now', 'localtime', NULL) is NULL, so a task with no deadline gets an empty due_date.
-- created_at fills itself in from the column default in schema.sql.

INSERT INTO tasks (description, due_date, assignee) VALUES
    ('Buy milk',           date('now', 'localtime', '+1 day'), 'Sara'),
    ('Finish report',      date('now', 'localtime', '+3 day'), 'Ali'),
    ('Call dentist',       date('now', 'localtime', '-2 day'), 'Maya'),
    ('Write diary entry',  NULL,                               NULL),
    ('Pay rent',           date('now', 'localtime', '+7 day'), 'Sara'),
    ('Send invoice',       date('now', 'localtime', '-1 day'), 'Ali'),
    ('Team standup notes', date('now', 'localtime'),           'Maya');
