# Technical documentation

This document describes the implementation as it is built today. Supabase PostgreSQL stores the sample data. Groq provides LLM-based SQL generation when `GROQ_API_KEY` is configured; a local rule-based demo is used otherwise.

## 1. Overview

The tool turns a plain-English question into a SQL query, checks the query, runs it on Supabase PostgreSQL and shows the result. It is a single Streamlit page, `app.py`, plus `backend.py` for Groq requests and `db.py` for database connections.

### Request flow

1. The user types a question, or clicks an example, which fills the text box.
2. The user clicks Generate SQL. Streamlit reruns `app.py` from top to bottom, and the button reports `True` for that one run.
3. `process_question` calls `generate_sql`. It uses `backend.generate_sql` when `GROQ_API_KEY` is set and otherwise uses `generate_sql_demo`.
4. In the Groq path, the backend sends a system message and the user's question as a user message, extracts the completion text and parses its JSON into SQL and an explanation.
5. `is_single_select` checks that the SQL is one read-only SELECT statement.
6. `run_query` runs the SQL on Supabase PostgreSQL in a read-only transaction and returns a pandas DataFrame.
7. `process_question` returns a result dictionary, which is stored in `st.session_state["outcome"]`.
8. The page draws the SQL, the explanation and the results table, or an inline message if a step failed.

```
question
   |
   v
generate_sql
   |-- GROQ_API_KEY set --> backend.generate_sql --> Groq completion --> JSON parsing
   |-- key not set ------> generate_sql_demo
   |
   v
is_single_select -- rejected --> inline blocked message
   |
   v
run_query -------- fails -----> inline database error
   |
   v
SQL + explanation + results table
```

Generation exceptions (including invalid or unparseable model responses) are logged and shown as an inline generation error. The SQL safety check runs before database execution.

## 2. Files

| File | Purpose |
|---|---|
| `app.py` | Interface, styling, SQL-generation routing, safety check, database access |
| `create_db.py` | Creates the Supabase tables and seeds synthetic sample rows |
| `db.py` | Loads connection settings and creates the SQLAlchemy engine |
| `main.py` | Tests the Supabase database connection |
| `company.db` | Local SQLite snapshot of sample data; not used by the app |
| `.streamlit/config.toml` | Theme |
| `requirements.txt` | Streamlit, pandas, Groq SDK, python-dotenv, Faker, SQLAlchemy and psycopg2 |
| `backend.py` | Groq chat-completion request, system prompt and response parser |

## 3. Structure of app.py

The file is divided into numbered sections, each marked with a comment.

| Section | Contents |
|---|---|
| 1. Imports and page setup | Imports, `st.set_page_config`, environment setup |
| 2. Page styling | `CUSTOM_CSS`, injected once with `st.markdown(..., unsafe_allow_html=True)` |
| 3. Example questions and table descriptions | `EXAMPLES` list and `SCHEMA` dictionary |
| 4. SQL generation and database access | `generate_sql_demo`, `generate_sql` routing and `run_query` |
| 5. Query safety checks and result handling | `is_single_select` and `process_question` |
| 6. Session state and example selection | Session state defaults and the `use_example` callback |
| 7. Reusable display helpers | `section_heading`, `show_error`, `format_sql`, `show_table` |
| 8. Question input and generation controls | Title, text area, example buttons, Generate SQL button |
| 9. Query results and inline error states | Results sections or the matching inline message |
| 10. Database table reference | The collapsed "Database tables" expander |

## 4. Function reference

### generate_sql_demo(question)

| | |
|---|---|
| Input | The question text (string) |
| Returns | A dictionary with `"sql"` and `"explanation"` (both strings) |
| Raises | `ConnectionError` when the question contains "offline" (demo trigger) |
| Status | Local fallback used when `GROQ_API_KEY` is not set |

It lowercases the question and checks rules from top to bottom. The first match wins.

| Order | Rule | Result |
|---|---|---|
| 1 | Contains "offline" | Raises an error (demonstrates the API-failure message) |
| 2 | Contains "delete" | Returns a DELETE statement (demonstrates the blocked message) |
| 3 | Contains "bonus" | Returns SQL using a column that does not exist (demonstrates the SQL-failure message) |
| 4 | "top" followed by a number | Highest salaries, limited to that number |
| 5 | Mentions engineering, sales, hr or finance | Employees in that department, unless the question also says average, avg, how many or count |
| 6 | "no employees", "without employees" or "empty department" | Departments with no employees |
| 7 | "how many", "count" or "number of", with "department" | Employee count per department |
| 8 | "average" or "avg", with "salary" | Average salary per department |
| 9 | "hired", "joined", "recent" or "new hire" | Employees hired in the last two years |
| 10 | Anything else | First ten employees |

The order matters. A new rule placed too high can take over questions meant for a later rule.

### generate_sql(question)

This dispatcher checks `os.environ["GROQ_API_KEY"]`. If present, it calls `backend.generate_sql`; otherwise it calls `generate_sql_demo`. Both return `"sql"` and `"explanation"` fields. The app also calls `load_dotenv` at startup so values in the root `.env` file are available in the environment.

### run_query(sql)

| | |
|---|---|
| Input | SQL text (string) |
| Returns | A pandas DataFrame |
| Raises | Any database error, for example an unknown column. The caller handles it. |
| Status | Real |

It gets the cached SQLAlchemy engine, starts a transaction in read-only mode, runs the query with `pd.read_sql_query` and closes the connection when the context exits. The read-only transaction is an additional write-protection layer if a query gets past the text-based safety check.

### Groq prompt and API flow

`backend.py` defines `MODEL` as `openai/gpt-oss-120b` and builds `SYSTEM_PROMPT` with the PostgreSQL schema, allowed query constraints, date guidance, readable column aliases, explanation style and requested JSON object. This is system prompting and schema-aware prompting: the schema gives the model the table and column context it needs, while the rules constrain the requested response.

The user's question is sent separately as a `{"role": "user", "content": question}` message. The backend imports `Groq`, initializes `Groq()` (which reads `GROQ_API_KEY` from the process environment), then makes an OpenAI-style chat-completions request through the Groq SDK with the model, `temperature=0` and the system/user messages. `temperature=0` reduces sampling variability; it does not guarantee correctness or eliminate hallucinations.

The backend reads `completion.choices[0].message.content`, then `parse_reply` extracts JSON text, parses it with `json.loads`, rejects an explicit `"answerable": false`, and returns the `"sql"` and `"explanation"` fields. The prompt requests JSON, but the code does not use a provider-enforced JSON schema; malformed or unusable output raises an exception. `process_question` logs generation exceptions and shows the existing inline generation error.

Authentication is supplied through `GROQ_API_KEY`. `app.py` calls `load_dotenv` on the root `.env` file, and `.gitignore` excludes `.env`. Never commit the key. When the Groq path is active, the user's question is sent to Groq; do not include sensitive data.

### is_single_select(sql)

| | |
|---|---|
| Input | SQL text (string) |
| Returns | `True` or `False` |

It returns `False` if any of these hold:
- A semicolon remains after removing one trailing semicolon (more than one statement).
- The text does not start with SELECT (case-insensitive).
- It contains any of these as a whole word: insert, update, delete, drop, alter, create, attach, detach, pragma, truncate.

### process_question(question)

Runs the whole flow and returns a dictionary with a `"status"`. The page reads only this dictionary.

| Status | When | Extra keys |
|---|---|---|
| `empty` | The question is blank or only spaces | none |
| `api_error` | `generate_sql` raised any exception | none |
| `blocked` | `is_single_select` returned `False` | none |
| `sql_error` | `run_query` raised any exception | none |
| `ok` | Everything worked | `sql`, `explanation`, `df` |

Failures are logged to the terminal with `logging.exception`. The page shows only the short message.

### use_example(text)

A button callback. It sets `st.session_state["question"]` to the example text. It is a callback because Streamlit does not allow changing a widget's value after the widget has been drawn in the same run. Callbacks run before the page is redrawn.

### section_heading(text), show_error(title, hint), show_table(df)

| Function | Purpose |
|---|---|
| `section_heading` | Draws a small heading with the `section-heading` style. Text is escaped with `html.escape`. |
| `show_error` | Draws an inline message: a title line and a hint line, with a red left rule. Text is escaped. |
| `format_sql` | Formats SQL clauses and top-level select expressions for display; it does not change the SQL passed to validation or execution. |
| `show_table` | Draws the DataFrame at full width. It tries `width="stretch"` first and falls back to `use_container_width=True`, because older Streamlit versions reject the first form. |

## 5. Session state

Streamlit reruns the whole script on every interaction. Values that must survive a rerun are kept in `st.session_state`.

| Key | Holds | Why it is needed |
|---|---|---|
| `question` | The text in the question box | The text area is linked to it with `key="question"`. The example buttons change it through the callback. |
| `outcome` | The last result dictionary from `process_question`, or `None` | The Generate SQL button is `True` for one run only. Without saving the result, it would disappear on the next click. |

## 6. Interface states

| State | Trigger | What the page shows |
|---|---|---|
| Empty | First load | Title, text box, four example links, Generate SQL button |
| Loading | While `process_question` runs | The text "Generating query" |
| Success | `status` is `ok` | SQL, How it works, Results with a row count |
| Blank question | `status` is `empty` | "Enter a question first." |
| Blocked | `status` is `blocked` | "Only read-only SELECT queries are allowed." |
| SQL failure | `status` is `sql_error` | "The query could not be run on the database." |
| Generation failure | `status` is `api_error` | "The query could not be generated." |

Each message has a one-line hint under it.

## 7. Security

There are two layers.

1. **Text check (`is_single_select`).** Allows one SELECT statement and rejects write keywords.
2. **Read-only PostgreSQL transaction.** Even if a write statement passed the check, the query transaction is marked read-only.

Limits of the text check:
- It reads text. It is not a SQL parser.
- It can block safe queries. For example, a query using WITH is rejected because it does not start with SELECT. A text value containing a semicolon or a word such as "update" is also rejected.
- It does not determine whether an allowed SELECT answers the question correctly, is efficient, or avoids misleading results. A model-generated query may be syntactically valid but semantically wrong.
- Query results are shown to anyone who can open the page. The tool has no login and no per-user permissions.

Keep the read-only transaction and use a database account that has read access only. The current Supabase connection settings use the project database user, so a dedicated restricted application role is recommended before exposing the app publicly.

## 8. Theme and styling

| Setting | Where | Value or purpose |
|---|---|---|
| Light theme | `config.toml` | `base = "light"` |
| Accent colour | `config.toml` | `primaryColor = "#1F5C4D"` |
| Page background | `config.toml` | `backgroundColor = "#F7F6F2"` |
| Light grey | `config.toml` | `secondaryBackgroundColor = "#EFEDE6"` |
| Text colour | `config.toml` | `textColor = "#1B1B1B"` |
| Font | `config.toml` | `font = "sans serif"` |
| Page width (820px), padding | `CUSTOM_CSS` | The theme has no setting for it |
| Hiding Streamlit menu, footer, deploy button | `CUSTOM_CSS` | Not available in the theme |
| Thin rules between sections | `CUSTOM_CSS` | Restyles the default divider |
| SQL block (grey, 3px green left border) | `CUSTOM_CSS` | Targets `[data-testid="stCode"]` |
| Example links, primary button | `CUSTOM_CSS` | Targets the containers named `examples` and `generate` |
| Error messages (red left rule) | `CUSTOM_CSS` | Custom classes `msg-error`, `msg-title`, `msg-hint` |

Why containers have keys: `st.container(key="examples")` gives the container the CSS class `st-key-examples`. This is how CSS reaches one group of buttons without affecting all buttons.

Colours used: background `#F7F6F2`, text `#1B1B1B`, secondary text `#6B6B66`, hairline `#DAD8D0`, light grey `#EFEDE6`, accent `#1F5C4D`, error `#A63D2F`.

## 9. Database

`create_db.py` creates the tables in Supabase and inserts synthetic sample rows. It uses `CREATE TABLE IF NOT EXISTS` and conflict-safe inserts; rerunning it does not delete existing records. It requires the Supabase connection settings in the root `.env` file.

**departments**

| Column | Description |
|---|---|
| id | Unique number |
| name | Department name |
| location | Office city |

**employees**

| Column | Description |
|---|---|
| id | Unique number |
| name | Full name |
| department_id | Matches `departments.id` |
| job_title | Job title |
| salary | Annual salary |
| hire_date | Date as YYYY-MM-DD |

**projects**

| Column | Description |
|---|---|
| id | Unique number |
| name | Synthetic project name |
| department_id | Matches `departments.id` |
| status | Planning, In Progress, Completed, or On Hold |
| budget | Project budget |

**employee_projects**

| Column | Description |
|---|---|
| id | Unique number |
| employee_id | Matches `employees.id` |
| project_id | Matches `projects.id` |
| assigned_date | Date as YYYY-MM-DD |
| hours_per_week | Planned weekly hours |

**sales**

| Column | Description |
|---|---|
| id | Unique number |
| employee_id | Matches `employees.id` |
| customer | Synthetic customer company |
| product | Product or service |
| amount | Sale amount |
| sale_date | Date as YYYY-MM-DD |

**customers**

| Column | Description |
|---|---|
| id | Unique number |
| name | Synthetic customer company; matches `sales.customer` |
| industry | Customer industry |
| city | Customer city |
| state | Customer state |
| created_at | Date the customer record was created |

**products**

| Column | Description |
|---|---|
| id | Unique number |
| name | Product name; matches `sales.product` |
| category | Product category |
| list_price | Standard listed price |

**orders**

| Column | Description |
|---|---|
| id | Unique number; maps to the corresponding `sales.id` |
| customer_id | Matches `customers.id` |
| employee_id | Matches `employees.id` |
| order_date | Matches the corresponding sale date |
| status | Pending, Completed, or Cancelled |

**order_items**

| Column | Description |
|---|---|
| id | Unique number |
| order_id | Matches `orders.id` |
| product_id | Matches `products.id` |
| quantity | Number of units |
| unit_price | Price per unit; order total is `SUM(quantity * unit_price)` |

Each seeded order has one item and mirrors one row in `sales`. Use either `sales.amount` or `order_items` to calculate revenue, not both in the same aggregation.

**salary_history**

| Column | Description |
|---|---|
| id | Unique number |
| employee_id | Matches `employees.id` |
| effective_date | Date this salary took effect |
| salary | Annual salary from that date |

**project_milestones**

| Column | Description |
|---|---|
| id | Unique number |
| project_id | Matches `projects.id` |
| name | Requirements, Design, Implementation, or Launch |
| due_date | Milestone due date |
| status | Not Started, In Progress, or Completed |

The additional employee, purchasing, and support tables are:

| Table | Relationships and purpose | Sample rows |
|---|---|---:|
| `office_locations` | Office directory used by employee location history | 8 |
| `employee_location_history` | Employee-to-office assignments; `end_date IS NULL` means current | 1,237 |
| `performance_reviews` | Employee reviews, with a different employee as reviewer | 2,000 |
| `leave_requests` | Employee leave type, dates, requested days, and approval status | 1,200 |
| `training_courses` | Course catalog | 12 |
| `employee_training` | Employee enrollment, completion status, and score | 2,500 |
| `vendors` | Vendor directory | 40 |
| `purchase_orders` | Vendor orders created by employees | 500 |
| `purchase_order_items` | Product lines for purchase orders | 1,125 |
| `vendor_invoices` | Vendor invoices linked to purchase orders | 500 |
| `vendor_payments` | Payments linked to invoices; some invoices are partially paid | 304 |
| `support_tickets` | Customer issues with optional employee assignment | 600 |

The current Supabase sample contains 8 departments, 1,000 employees, 30 projects, 2,000 employee-project assignments, 1,000 sales, 980 customers, 10 products, 1,000 orders, 1,000 order items, 1,991 salary-history records, 120 project milestones, and the 12 additional tables above (19,165 rows total). Faker generates synthetic names and business data; fixed random seeds make non-date values repeatable. Legal and Operations intentionally have no employees, preserving the "no employees" example. Dates are stored as PostgreSQL `DATE` values and generated relative to the day the script runs.

The table and column descriptions appear in the `SCHEMA` dictionary in `app.py` and `SCHEMA_TEXT` in `backend.py`; both should stay aligned with the database.

## 10. Prompt design

The prompt demonstrates these techniques:

- **System prompt:** `SYSTEM_PROMPT` sets the model's role and supplies the schema, dialect, restrictions and explanation requirements.
- **User prompt:** the submitted natural-language question is sent in a separate user message.
- **Schema-aware context:** `SCHEMA_TEXT` lists the actual tables, columns, relationship and useful value/date information. Keep it synchronized with `create_db.py`.
- **Instructions and constraints:** the system prompt asks for one read-only PostgreSQL SELECT, forbids invented schema names, requests readable aliases and limits the explanation to plain language.
- **Structured response:** the system prompt requests one JSON object with `answerable`, `sql` and `explanation`. `parse_reply` parses and validates required content, but this is prompt-requested JSON rather than provider-enforced schema output.
- **Temperature:** the request sets `temperature=0` to reduce variation. It is not a factuality or safety guarantee.

The schema and constraints help the model but cannot prevent hallucinations. The model may invent a column, misunderstand the user's intent, or return a plausible query with incorrect logic. JSON parsing only checks response shape; `is_single_select` checks a narrow SQL safety policy; neither proves that the result is correct. The result should be verified before being used for consequential decisions.

## 11. Known limitations

- The Groq response is not guaranteed to be correct, even when it parses and passes `is_single_select`.
- The safety check is a text check, not a SQL parser; the read-only PostgreSQL transaction prevents database writes but does not check query meaning or resource usage.
- Without `GROQ_API_KEY`, `generate_sql_demo` uses fixed keyword rules and falls back to a general first-ten-rows query.
- There is no login, no per-user permission system and no limit on how often queries run.
- The sample data is not real employee data.

## 12. Troubleshooting

| Problem | Cause | Fix |
|---|---|---|
| `.venv\Scripts\activate` is blocked by PowerShell | Script execution is disabled | Run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned` in that terminal, then activate again. The setting lasts for that terminal only. |
| `streamlit` is not recognised | The venv is not active, so the package went to the user install | Activate the venv and run `pip install -r requirements.txt`. Or use `python -m streamlit run app.py`. |
| Welcome prompt asks for an email on first run | Streamlit's one-time prompt | Press Enter to leave it blank. |
| Browser page is blank | Server not running, or an old tab | Check the terminal for a Local URL. Open a fresh tab and press Ctrl+Shift+R. Check whether the port is 8502 or higher. |
| Theme not applied (background is white) | `.streamlit` is a file, not a folder, or is in the wrong place | It must be a folder named `.streamlit`, next to `app.py`, containing `config.toml`. |
| Ctrl+C shows `ConnectionResetError` | Windows closes the browser connection during shutdown | Harmless. Close the browser tab, or kill the terminal. |
| Every question shows "could not be run on the database" | Supabase settings are wrong, connection unavailable, or tables are missing | Run `python main.py` to test connectivity; verify the `.env` settings, then run `python create_db.py` to create and seed tables. |
| Groq generation fails | `GROQ_API_KEY` is missing/invalid, the model is unavailable, or the API response is unusable | Check the key in `.env`, the terminal log and the current Groq model list. Without a key, the app uses the local demo rules. |
| Table does not appear | Older Streamlit version | `show_table` already falls back. Upgrade with `pip install --upgrade streamlit` if it persists. |
| Nothing happens after clicking Generate SQL | The question box is empty, or the file was not saved | Enter a question, save the file, and click Rerun. |

## 13. Week 1 learning outcomes

1. **Understand how LLMs work:** The backend sends a system prompt plus a user question to a chat-completion model. The schema provides context; the model generates SQL and an explanation. Hallucinations remain possible, so generated SQL and results need review.
2. **Learn prompting techniques:** The implementation demonstrates system prompting, user prompting, schema-aware prompting, explicit instructions and constraints, a requested structured JSON response, and the effect/limitation of `temperature=0`.
3. **Get familiar with OpenAI-style APIs:** The Groq SDK uses chat-completion message roles and a completion response. The code shows environment-based authentication, client initialization, model selection, request creation, content extraction, JSON parsing and exception handling.
4. **Build a simple AI application:** The Streamlit question flows through Python to Groq (or the local fallback), JSON parsing, the SQL safety check, a read-only PostgreSQL transaction, DataFrame creation and display of the SQL, explanation and results.

## 14. What happens during an LLM request

The Groq model has already been trained before this app calls it. A request is inference, not additional training: the system instructions and user question form the context, and the model generates a response conditioned on that context by predicting likely next tokens in sequence. `SCHEMA_TEXT` helps by providing the database names and relationships for this request; it does not change the model or the database.

The model can still produce a confident-looking answer that is wrong. It may misunderstand the question, use a real column incorrectly, or invent something that sounds plausible. The SQL checker only applies its text rules, so it does not confirm that the result answers the user's question. Check generated queries and results before relying on them.

## 15. Maintenance map

| If a change is needed in... | Update... | Reason |
|---|---|---|
| Database tables, columns or sample rows | `create_db.py`, `backend.py` (`SCHEMA_TEXT`) and `app.py` (`SCHEMA`) | The database, model context and page's schema reference need to agree. |
| Model instructions or response format | `backend.py` (`SYSTEM_PROMPT` and `parse_reply`) | The prompt describes what the model should return; the parser determines what the app can accept. |
| Groq model or request settings | `backend.py` (`MODEL` and `generate_sql`) | The model ID, temperature and messages are set at the API boundary. Check the current Groq model list before changing the ID. |
| No-key demo responses | `app.py` (`generate_sql_demo`) | These keyword rules are only the local fallback, not the Groq prompt. |
| SQL safety or execution | `app.py` (`is_single_select`, `process_question`, `run_query`) | Validation happens before execution; PostgreSQL read-only transactions provide an additional write-protection layer. |
| Page wording or display | `app.py` sections 2 and 7–10 | CSS, shared display helpers and page sections live in the same file. `format_sql` changes display formatting only. |
| Python packages | `requirements.txt` | Keep installed dependencies documented with the project. |
| API/database credentials | Root `.env` and `.gitignore` | Keep `GROQ_API_KEY` and Supabase database credentials out of source code and version control. Never paste values into documentation or screenshots. |

Run `python create_db.py` after configuring `.env` to create and seed Supabase. It is safe to rerun and is not needed for each app launch.

## 16. Run and check changes

The setup commands are in `README.md`. The usual app command is:

```
python -m streamlit run app.py
```

For a quick syntax check after Python edits:

```
python -m py_compile app.py backend.py create_db.py db.py main.py
```

Then check the normal question flow, one blocked/non-SELECT query, a database error, and the no-key demo if the change affects those paths. To check the Groq path, use a valid key and a non-sensitive test question; that sends the question to Groq. There is no automated test suite in the project yet, so record which manual checks were run when making a functional change.

## 17. Suggested project walkthrough

1. Start with the problem: users need answers from employee data without writing SQL.
2. Show the Streamlit page and enter one of the example questions.
3. Trace the request: `app.py` selects the Groq path when the key is configured; `backend.py` sends the system prompt and question, then parses the completion as JSON. Without a key, the local demo rules are used.
4. Explain the two checks after generation: `is_single_select` applies the app's read-only SELECT policy, then `run_query` executes inside a PostgreSQL read-only transaction.
5. Show the displayed SQL, explanation and result rows. Explain that generated SQL is not guaranteed correct and should be checked before being used for decisions.

The main learning point is the complete path from a natural-language request to a result table, not just the model call. The schema and prompt guide generation, while Python handles parsing, safety checks, database access and display.

## 18. Change record

| Date | Change | Reason / impact |
|---|---|---|
| 2026-12-09 | Tightened the example and page spacing, added structured SQL display, and aligned the README and technical guide with the current Groq flow and Week 1 outcomes. Clarified that temperature zero reduces variability but does not ensure correctness. | Makes the page easier to scan and keeps the project notes aligned with the implementation. No query-generation or database behavior was changed in this documentation update. |

Add a dated row here when making a project change. Note the files affected, why the change was needed and which checks were run.