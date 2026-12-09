# Natural Language to SQL Generator

A small internal tool. A user types a question in plain English, such as "Show the top 5 employees with the highest salary". When `GROQ_API_KEY` is configured, Groq generates a SQL query and explanation; without the key, a local rule-based demo is used. The app checks the SQL, runs it against a Supabase PostgreSQL database and shows the rows it finds.

Screenshot of the tool:
![Natural Language to SQL Generator](docs/screenshot.png)

## Who it is for

Non-technical managers, HR and sales staff, who need answers from employee data without writing SQL.

## What it does

1. The user types a question or clicks one of four example questions.
2. `generate_sql` uses Groq when `GROQ_API_KEY` is set, or the local demo rules otherwise, to return SQL and a short explanation.
3. `is_single_select` checks that the query is one read-only SELECT statement. Anything else is blocked.
4. `run_query` runs the query on Supabase PostgreSQL in a read-only transaction.
5. The page shows the SQL, an explanation ("How it works") and the results table.

If a step fails, the page shows a short message in plain language. It never shows a stack trace. Details go to the terminal.

## Current status

This is a working sample for demonstration.

| Part | Status |
|---|---|
| Interface, theme, error states | Complete |
| Safety check (`is_single_select`) | Complete |
| Supabase PostgreSQL database | Connected; sample data seeded by `create_db.py` |
| Groq SQL generation (`backend.py`) | Implemented; selected when `GROQ_API_KEY` is available |
| Local SQL-generation demo (`generate_sql_demo`) | Implemented fallback; uses keyword rules when no API key is configured |

The database has 23 related tables and 19,165 synthetic rows in the current sample dataset. The data covers employee history and training, purchasing and vendor payments, and customer support, in addition to sales and project data. `orders` and `order_items` normalize the existing sales data; use one representation at a time when calculating revenue to avoid double-counting.

## Quick start (Windows, PowerShell)

Run these in the project folder:

```
python -m venv .venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
.venv\Scripts\activate
pip install -r requirements.txt
python create_db.py
streamlit run app.py
```

Before running `create_db.py`, configure the Supabase connection settings in the root `.env` file. The seed script creates the tables and inserts synthetic sample rows without deleting existing data.

The app opens at http://localhost:8501. Press Ctrl+C in the terminal to stop it.

On Mac or Linux, replace the activate line with `source .venv/bin/activate` and skip the `Set-ExecutionPolicy` line.

Run `create_db.py` once to create and seed the Supabase tables. It is safe to rerun: existing rows are not deleted. Generated dates are relative to the day the script runs.

Keep the Supabase connection settings (`user`, `password`, `host`, `port`, and `dbname`) and your Groq key (`GROQ_API_KEY`) in the root `.env` file. `.env` is excluded by `.gitignore`; never commit or share these credentials. If the Groq key is not available, the app uses its local demo rules instead.

## Project files

| File | Purpose |
|---|---|
| `app.py` | Interface, styling, SQL-generation routing, safety check and database access |
| `create_db.py` | Creates the Supabase tables and seeds synthetic sample rows |
| `db.py` | Loads Supabase connection settings and creates the SQLAlchemy engine |
| `main.py` | Tests the Supabase database connection |
| `company.db` | Local SQLite snapshot of the synthetic data; the app uses Supabase at runtime |
| `.streamlit/config.toml` | Theme: colours and font |
| `requirements.txt` | Python packages: Streamlit, pandas, Groq SDK, python-dotenv, Faker, SQLAlchemy and psycopg2 |
| `backend.py` | Groq chat-completion request, prompt, and response parsing |
| `docs/TECHNICAL.md` | Technical documentation |
| `docs/USER_GUIDE.md` | Empty placeholder; the technical usage and learning notes are in this README and `docs/TECHNICAL.md` |

## Technology and why

| Technology | Used for | Why |
|---|---|---|
| Python | Everything | One language for interface and logic |
| Streamlit | Interface | Builds a web page from Python, with no frontend code |
| pandas | Query results | Streamlit displays a pandas DataFrame directly as a table |
| Supabase PostgreSQL | Database | Hosted relational database connected to the Python app through SQLAlchemy. |
| Groq SDK | LLM-based SQL generation | Sends system and user messages to a Groq chat-completion model |
| Custom CSS | Page details | Handles what the Streamlit theme cannot: page width, section rules, SQL block border, button styles |

## Example questions

- Show the top 5 employees with the highest salary
- Average salary in each department
- Which departments have no employees
- Employees hired in the last two years

Similar questions also work, for example "top 3 employees by salary", "who works in sales" and "how many employees in each department".

## Messages the page can show

| Message | Meaning |
|---|---|
| Enter a question first. | The question box was empty. |
| Only read-only SELECT queries are allowed. | The generated query tried to change data, so it was blocked. |
| The query could not be run on the database. | The SQL was valid to the checker but failed on the database, for example an unknown column. |
| The query could not be generated. | The SQL-generation step failed. |

To see the demo error states, run without `GROQ_API_KEY`, then type a question containing "delete", "bonus" or "offline", or submit an empty box. With the key configured, questions are sent to Groq instead.

## Groq integration and demo fallback

`app.py` calls Groq through `backend.py` when `GROQ_API_KEY` is set. `python-dotenv` loads the root `.env` file, and the Groq client reads the key from the environment. Without a key, `generate_sql_demo` keeps the app usable with local keyword rules. Both paths return a dictionary containing `"sql"` and `"explanation"`; `run_query` returns a pandas DataFrame.

The system message provides the database schema and rules, including a one-SELECT constraint and a JSON response shape. The user message contains the natural-language question. The model's text response is parsed as JSON before its SQL and explanation are used. See `docs/TECHNICAL.md` for the request details and limitations.

## Week 1 learning outcomes

1. **Understand LLMs:** The system message and schema give the model context for the user question. The model can still hallucinate columns or produce incorrect SQL; context reduces this risk but does not guarantee correctness.
2. **Prompting techniques:** The prompt demonstrates system and user roles, schema-aware context, explicit constraints, a requested JSON shape, and `temperature=0`. Temperature controls response variability, not factual accuracy.
3. **OpenAI-style APIs:** `backend.py` authenticates through `GROQ_API_KEY`, initializes the Groq client, sends chat-completion messages, selects a model, extracts the response text, parses JSON, and raises errors for unusable responses.
4. **Simple AI applications:** Streamlit collects a question; Python calls Groq (or the demo fallback), parses the result, validates the SQL, runs it against Supabase PostgreSQL in a read-only transaction, and displays the explanation and rows.

## Limitations

- LLM output can be plausible but wrong (a hallucination), including using a valid-looking but incorrect table, column, filter, or interpretation. The prompt and schema do not prove that the generated query answers the question.
- `is_single_select` is a text check, not a SQL parser. It may reject safe queries and cannot establish that an allowed SELECT is correct or inexpensive. PostgreSQL read-only transactions are an additional write-protection layer, not a correctness check.
- When Groq is not configured, `generate_sql_demo` recognises only fixed keyword patterns; other questions use its fallback query.
- The Groq path sends the user's question to Groq. Do not include sensitive information in questions.
- The data is sample data. It is not connected to any real employee records.
