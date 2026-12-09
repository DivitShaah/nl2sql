"""Builds company.db, a small sample SQLite database. Run: python create_db.py"""
import sqlite3
from datetime import date, timedelta
from pathlib import Path

DB_PATH = Path(__file__).parent / "company.db"

# Start fresh each time the script runs
if DB_PATH.exists():
    DB_PATH.unlink()

conn = sqlite3.connect(DB_PATH)  # creates the file if it does not exist

# Create the two tables
conn.executescript(
    """
    CREATE TABLE departments (
        id       INTEGER PRIMARY KEY,
        name     TEXT NOT NULL,
        location TEXT
    );
    CREATE TABLE employees (
        id            INTEGER PRIMARY KEY,
        name          TEXT NOT NULL,
        department_id INTEGER REFERENCES departments(id),
        job_title     TEXT,
        salary        INTEGER,
        hire_date     TEXT
    );
    """
)

# Fill the tables (Legal and Operations have no employees on purpose)
conn.executemany(
    "INSERT INTO departments VALUES (?, ?, ?)",
    [(1, "Engineering", "Bengaluru"), (2, "Sales", "Mumbai"), (3, "HR", "Mumbai"),
     (4, "Finance", "Delhi"), (5, "Legal", "Delhi"), (6, "Operations", "Pune")],
)

# (name, department_id, job_title, salary, days since hire)
people = [
    ("Aarav Mehta", 1, "Senior Engineer", 142000, 2190),
    ("Priya Nair", 1, "Engineering Manager", 168000, 3100),
    ("Rohan Iyer", 1, "Software Engineer", 96000, 410),
    ("Sneha Kulkarni", 1, "Software Engineer", 91000, 200),
    ("Vikram Singh", 2, "Sales Director", 155000, 2800),
    ("Ananya Rao", 2, "Account Executive", 82000, 950),
    ("Karan Shah", 2, "Account Executive", 79000, 300),
    ("Neha Gupta", 3, "HR Manager", 104000, 1900),
    ("Arjun Desai", 3, "Recruiter", 68000, 600),
    ("Isha Kapoor", 4, "Finance Controller", 132000, 2500),
    ("Dev Malhotra", 4, "Analyst", 87000, 150),
]
conn.executemany(
    "INSERT INTO employees VALUES (?, ?, ?, ?, ?, ?)",
    [(i + 1, n, d, t, s, (date.today() - timedelta(days=ago)).isoformat())
     for i, (n, d, t, s, ago) in enumerate(people)],
)

conn.commit()
conn.close()
print("Created", DB_PATH)