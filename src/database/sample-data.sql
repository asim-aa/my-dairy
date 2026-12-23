-- Sample tasks for local testing. Load after schema.sql.
-- Due dates are relative to today, so "due today", "kal" and "this week" queries always have something to find.
-- 'localtime' uses your computer's date, the same date the app gives the model. Without it, SQLite uses UTC.
-- date('now', 'localtime', NULL) is NULL, so a task with no deadline gets an empty due_date.
-- created_at fills itself in from the column default in schema.sql.
-- Each description starts with the task name, then adds detail. tags are comma-separated words people use to ask about the task.

INSERT INTO tasks (description, due_date, assignee, tags) VALUES
    ('Buy milk from the supermarket for the week', date('now', 'localtime', '+1 day'), 'Sara', 'groceries, shopping, food, dairy'),
    ('Finish report for the quarterly review meeting', date('now', 'localtime', '+3 day'), 'Ali', 'writing, document, work'),
    ('Call dentist to book a dental checkup', date('now', 'localtime', '-2 day'), 'Maya', 'health, appointment, clinic'),
    ('Write diary entry about today''s events', NULL, NULL, 'journal, personal, writing'),
    ('Pay rent for the flat to the landlord', date('now', 'localtime', '+7 day'), 'Sara', 'finance, bills, payment, money, housing'),
    ('Send invoice to the client for payment', date('now', 'localtime', '-1 day'), 'Ali', 'finance, billing, customers, payment'),
    ('Team standup notes', date('now', 'localtime'), 'Maya', 'meeting, team, notes, work'),
    ('Prepare presentation slides and demo deck for the meeting', date('now', 'localtime', '+5 day'), 'Sara', 'presentation, demo, slides, work'),
    ('Organize team building event and outing', NULL, 'Ali', 'team, event, party, social'),
    ('Update website content and webpage text', date('now', 'localtime', '+12 day'), 'Maya', 'website, web, IT, online, content'),
    ('Review project budget and expense costs', date('now', 'localtime', '-15 day'), NULL, 'finance, money, budget, costs'),
    ('Schedule client meeting with customers', date('now', 'localtime', '+9 day'), 'Sara', 'customers, clients, meeting, appointment'),
    ('Clean office kitchen and tidy the sink', NULL, NULL, 'cleaning, chores, office'),
    ('Backup database to protect the data', date('now', 'localtime', '-8 day'), 'Ali', 'IT, server, data, maintenance, infrastructure'),
    ('Draft newsletter content for customers', date('now', 'localtime', '+27 day'), 'Maya', 'writing, marketing, customers, content'),
    ('Pay electricity bill', date('now', 'localtime', '+4 day'), 'Ali', 'finance, bills, utilities, payment, money'),
    ('Renew car insurance', date('now', 'localtime', '+20 day'), NULL, 'finance, insurance, bills, money'),
    ('Water the house plants', NULL, NULL, 'home, chores, garden'),
    ('Renew gym membership', date('now', 'localtime', '+6 day'), NULL, 'health, fitness, membership, subscription'),
    ('Book flight for the conference trip', date('now', 'localtime', '+10 day'), 'Maya', 'travel, booking, trip, work');

-- New tasks start as 'open' (the column default). These three are marked done, so "done" queries have rows.
UPDATE tasks SET status = 'closed' WHERE description LIKE 'Call dentist%' OR description LIKE 'Send invoice%' OR description LIKE 'Backup database%';
