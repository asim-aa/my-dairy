from database.database import execute_query

# (description, days from today until due; None = no deadline)
tasks = [("Buy milk", 1), ("Finish report", 3), ("Call dentist", -2), ("Write diary entry", None), ("Pay rent", 7)]
for description, days in tasks:
    due = f"{days:+d} days" if days is not None else None
    execute_query("INSERT INTO tasks (description, due_date) VALUES (?, date('now', ?))", (description, due))

#imports database helper and starter data to populate tasks list
#due dates are relative to today so overdue/this-week queries always have something to find
#date('now', NULL) is NULL, so tasks with no deadline get an empty due_date
#created_at fills itself in from the column default in schema.sql
