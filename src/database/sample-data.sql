-- Sample tasks for local testing. Load after schema.sql.
-- Due dates are relative to today, so "due today", "kal" and "this week" queries always have something to find.
-- 'localtime' uses your computer's date, the same date the app gives the model. Without it, SQLite uses UTC.
-- date('now', 'localtime', NULL) is NULL, so a task with no deadline gets an empty due_date.
-- created_at fills itself in from the column default in schema.sql.

INSERT INTO tasks (description, due_date) VALUES
    ('Buy milk',           date('now', 'localtime', '+1 day')),
    ('Finish report',      date('now', 'localtime', '+3 day')),
    ('Call dentist',       date('now', 'localtime', '-2 day')),
    ('Write diary entry',  NULL),
    ('Pay rent',           date('now', 'localtime', '+7 day')),
    ('Send invoice',       date('now', 'localtime', '-1 day')),
    ('Team standup notes', date('now', 'localtime'));
