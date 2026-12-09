# Natural Language to SQL Generator

A small internal tool. A user types a question in plain English, such as "Show the top 5 employees with the highest salary". When `GROQ_API_KEY` is configured, Groq generates a SQL query and explanation; without the key, a local rule-based demo is used. The app checks the SQL, runs it on a sample database and shows the rows it finds.

Screenshot of the tool:
![Natural Language to SQL Generator](docs/screenshot.png)

## Who it is for

Non-technical managers, HR and sales staff, who need answers from employee data without writing SQL.

## What it does

1. The user types a question or clicks one of four example questions.
2. `generate_sql` uses Groq when `GROQ_API_KEY` is set, or the local demo rules otherwise, to return SQL and a short explanation.
3. `is_single_select` checks that the query is one read-only SELECT statement. Anything else is blocked.
4. `run_query` runs the query on `company.db`, opened read-only.
5. The page shows the SQL, an explanation ("How it works") and the results table.

If a step fails, the page shows a short message in plain language. It never shows a stack trace. Details go to the terminal.

## Current status

This is a working sample for demonstration.

| Part | Status |
|---|---|
| Interface, theme, error states | Complete |
| Safety check (`is_single_select`) | Complete |
| Database (`company.db`, read-only) | Complete, sample data |
| Groq SQL generation (`backend.py`) | Implemented; selected when `GROQ_API_KEY` is available |
| Local SQL-generation demo (`generate_sql_demo`) | Implemented fallback; uses keyword rules when no API key is configured |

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

The app opens at http://localhost:8501. Press Ctrl+C in the terminal to stop it.

On Mac or Linux, replace the activate line with `source .venv/bin/activate` and skip the `Set-ExecutionPolicy` line.

`create_db.py` needs to run only once. Run it again to rebuild the sample data. Hire dates are set relative to the day it runs.

For LLM-based SQL generation, put your Groq key in the root `.env` file as `GROQ_API_KEY=your_groq_api_key`. `.env` is excluded by `.gitignore`; do not commit or share the key. If the key is not available, the app uses its local demo rules instead.

## Project files

| File | Purpose |
|---|---|
| `app.py` | Interface, styling, SQL-generation routing, safety check and database access |
| `create_db.py` | Builds the sample database `company.db` |
| `company.db` | Sample SQLite database with `employees` and `departments` tables (created by `create_db.py`) |
| `.streamlit/config.toml` | Theme: colours and font |
| `requirements.txt` | Python packages: Streamlit, pandas, Groq SDK and python-dotenv |
| `backend.py` | Groq chat-completion request, prompt, and response parsing |
| `docs/TECHNICAL.md` | Technical documentation |
| `docs/USER_GUIDE.md` | Empty placeholder; the technical usage and learning notes are in this README and `docs/TECHNICAL.md` |

## Technology and why

| Technology | Used for | Why |
|---|---|---|
| Python | Everything | One language for interface and logic |
| Streamlit | Interface | Builds a web page from Python, with no frontend code |
| pandas | Query results | Streamlit displays a pandas DataFrame directly as a table |
| SQLite | Database | A file-based database that is part of Python. No server to set up. |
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
4. **Simple AI applications:** Streamlit collects a question; Python calls Groq (or the demo fallback), parses the result, validates the SQL, runs it against read-only SQLite, and displays the explanation and rows.

## Limitations

- LLM output can be plausible but wrong (a hallucination), including using a valid-looking but incorrect table, column, filter, or interpretation. The prompt and schema do not prove that the generated query answers the question.
- `is_single_select` is a text check, not a SQL parser. It may reject safe queries and cannot establish that an allowed SELECT is correct or inexpensive. SQLite's read-only connection is an additional write-protection layer, not a correctness check.
- When Groq is not configured, `generate_sql_demo` recognises only fixed keyword patterns; other questions use its fallback query.
- The Groq path sends the user's question to Groq. Do not include sensitive information in questions.
- The data is sample data. It is not connected to any real employee records.
