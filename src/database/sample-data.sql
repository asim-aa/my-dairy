-- Sample tasks for local testing. Load after schema.sql.
-- Due dates are relative to today, so "due today", "kal" and "this week" queries always have something to find.
-- 'localtime' uses your computer's date, the same date the app gives the model. Without it, SQLite uses UTC.
-- date('now', 'localtime', NULL) is NULL, so a task with no deadline gets an empty due_date.
-- created_at fills itself in from the column default in schema.sql.
-- Each description starts with the task name, then adds detail, so the description alone carries the meaning the search needs.

INSERT INTO tasks (description, due_date, assignee) VALUES
    ('Buy milk from the supermarket for the week', date('now', 'localtime', '+1 day'), 'Sara'),
    ('Finish report for the quarterly review meeting', date('now', 'localtime', '+3 day'), 'Ali'),
    ('Call dentist to book a dental checkup', date('now', 'localtime', '-2 day'), 'Maya'),
    ('Write diary entry about today''s events', NULL, NULL),
    ('Pay rent for the flat to the landlord', date('now', 'localtime', '+7 day'), 'Sara'),
    ('Send invoice to the client for payment', date('now', 'localtime', '-1 day'), 'Ali'),
    ('Team standup notes', date('now', 'localtime'), 'Maya'),
    ('Prepare presentation slides and demo deck for the meeting', date('now', 'localtime', '+5 day'), 'Sara'),
    ('Organize team building event and outing', NULL, 'Ali'),
    ('Update website content and webpage text', date('now', 'localtime', '+12 day'), 'Maya'),
    ('Review project budget and expense costs', date('now', 'localtime', '-15 day'), NULL),
    ('Schedule client meeting with customers', date('now', 'localtime', '+9 day'), 'Sara'),
    ('Clean office kitchen and tidy the sink', NULL, NULL),
    ('Backup database to protect the data', date('now', 'localtime', '-8 day'), 'Ali'),
    ('Draft newsletter content for customers', date('now', 'localtime', '+27 day'), 'Maya'),
    ('Pay electricity bill', date('now', 'localtime', '+4 day'), 'Ali'),
    ('Renew car insurance', date('now', 'localtime', '+20 day'), NULL),
    ('Water the house plants', NULL, NULL),
    ('Renew gym membership', date('now', 'localtime', '+6 day'), NULL),
    ('Book flight for the conference trip', date('now', 'localtime', '+10 day'), 'Maya');

-- New tasks start as 'open' (the column default). These three are marked done, so "done" queries have rows.
UPDATE tasks SET status = 'closed' WHERE description LIKE 'Call dentist%' OR description LIKE 'Send invoice%' OR description LIKE 'Backup database%';
