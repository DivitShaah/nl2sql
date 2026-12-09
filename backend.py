"""
backend.py: turns a plain-English question into SQL using the Groq API.

app.py calls generate_sql(question) and expects a dictionary:
    {"sql": "...", "explanation": "..."}
Any exception raised here is caught by app.py and shown as
"The query could not be generated." The details go to the terminal.

Setup:
    pip install groq
    set the GROQ_API_KEY environment variable (never write the key in code)
"""
import json
import re

# If you get a "model not found" error, pick a current model ID from
# https://console.groq.com/docs/models and change this line.
MODEL = "openai/gpt-oss-120b"

# What the model is told about the database. If you add a table or column,
# add it here as well, or the model will not know it exists.
SCHEMA_TEXT = """
Database: SQLite. Two tables.

departments(id INTEGER, name TEXT, location TEXT)
  name is one of: Engineering, Sales, HR, Finance, Legal, Operations.

employees(id INTEGER, name TEXT, department_id INTEGER, job_title TEXT,
          salary INTEGER, hire_date TEXT)
  department_id matches departments.id.
  salary is annual pay.
  hire_date is text in YYYY-MM-DD format.
"""

SYSTEM_PROMPT = f"""You turn questions about a company database into one SQLite query.

{SCHEMA_TEXT}

Rules:
- Write exactly one read-only SELECT statement. No other statement type.
  Use no semicolon except one at the very end.
- Use only the tables and columns listed above. Never invent a column.
- For dates, use SQLite functions, for example date('now', '-5 years').
- Give result columns readable aliases.
- If the question cannot be answered from these tables, set "answerable" to false.
- Write the explanation for a non-technical manager: 2 to 4 short plain sentences,
  with no SQL jargon.

Reply with a single JSON object and nothing else, in this form:
{{"answerable": true, "sql": "...", "explanation": "..."}}
"""


def parse_reply(text):
    """Turns the model's reply text into {"sql": ..., "explanation": ...}.

    Raises an exception if the reply is not usable.
    """
    # Take everything from the first { to the last }, in case the model
    # added markdown fences or a sentence around the JSON.
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match is None:
        raise ValueError("The model reply did not contain JSON.")
    data = json.loads(match.group(0))

    if data.get("answerable") is False:
        raise ValueError("The question cannot be answered from the available tables.")

    sql = data["sql"]
    explanation = data["explanation"]
    if not isinstance(sql, str) or not sql.strip():
        raise ValueError("The model returned no SQL.")
    return {"sql": sql.strip(), "explanation": str(explanation).strip()}


def generate_sql(question):
    """Takes the question text. Returns a dict with "sql" and "explanation"."""
    # Imported here so the app still starts if the package is not installed
    from groq import Groq

    client = Groq()  # reads GROQ_API_KEY from the environment
    completion = client.chat.completions.create(
        model=MODEL,
        temperature=0,  # reduces sampling variability; it does not guarantee correctness
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": question},
        ],
    )
    return parse_reply(completion.choices[0].message.content or "")