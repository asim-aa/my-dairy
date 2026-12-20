import os
import sqlite3


def execute_query(query, params=()):
    conn = sqlite3.connect(os.environ.get("MY_DAIRY_DB", "src/database/database.db"))
    try:
        cursor = conn.cursor()
        cursor.execute(query, params)
        conn.commit()
        return cursor.fetchall()
    finally:
        conn.close()
