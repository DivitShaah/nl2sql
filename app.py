import html
import logging
import os
import re
from pathlib import Path

import pandas as pd
import streamlit as st
from sqlalchemy import text
from dotenv import load_dotenv

from db import create_database_engine

st.set_page_config(page_title="Natural Language to SQL Generator", layout="centered")

# Read GROQ_API_KEY from the .env file in the same folder as app.py
load_dotenv(Path(__file__).parent / ".env")


@st.cache_resource
def get_database_engine():
    return create_database_engine()


# 2. Page styling
CUSTOM_CSS = """<style>
.block-container,
[data-testid="stMainBlockContainer"] {
max-width: 820px !important;
padding-top: 1.75rem;
padding-bottom: 2.5rem;
}
.block-container [data-testid="stVerticalBlock"] {
gap: 0.75rem;
}
body,
.stApp {
color: #1B1B1B;
font-size: 16px;
line-height: 1.6;
}
#MainMenu,
footer,
.stAppDeployButton {
visibility: hidden;
}
[data-testid="stHeader"] {
background: transparent;
}
h1 {
font-size: 1.75rem;
font-weight: 600;
}
.section-heading {
font-size: 0.9375rem;
font-weight: 500;
margin: 0;
}
.muted {
color: #6B6B66;
margin: 0;
}
hr {
border: none !important;
border-top: 1px solid #DAD8D0 !important;
margin: 0.75rem 0 !important;
}
[data-testid="stTextArea"] label {
font-size: 0.9375rem;
font-weight: 500;
}
[data-testid="stTextArea"] textarea,
[data-testid="stTextArea"] [data-baseweb="textarea"],
[data-testid="stTextArea"] [data-baseweb="base-input"] {
background: #FFFFFF;
border-radius: 4px;
}
.st-key-examples button {
background: transparent;
border: none;
box-shadow: none;
padding: 0;
justify-content: flex-start;
height: 100%;
align-items: flex-start;
}
.st-key-examples button p {
color: #1F5C4D;
text-decoration: underline;
text-underline-offset: 3px;
text-align: left;
line-height: 1.35;
margin: 0;
}
.st-key-examples button:hover {
background: transparent;
}
.st-key-examples button:hover p {
text-decoration-thickness: 2px;
}
.st-key-examples button:focus-visible {
outline: 2px solid #1F5C4D;
outline-offset: 2px;
}
.st-key-generate button {
background: #1F5C4D;
border: 1px solid #1F5C4D;
border-radius: 4px;
box-shadow: none;
padding: 0.5rem 1.25rem;
}
.st-key-generate button p {
color: #FFFFFF;
font-weight: 500;
}
.st-key-generate button:hover {
background: #184A3E;
border-color: #184A3E;
}
[data-testid="stSpinner"] svg,
[data-testid="stSpinner"] i {
display: none;
}
[data-testid="stCode"] {
background: #EFEDE6;
border-left: 3px solid #1F5C4D;
border-radius: 0 4px 4px 0;
box-shadow: none;
padding: 0.85rem 1rem;
}
[data-testid="stCode"] pre,
[data-testid="stCode"] code {
background: transparent;
font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
font-size: 0.9rem;
line-height: 1.55;
white-space: pre-wrap !important;
overflow-wrap: anywhere;
word-break: normal;
}
.msg-error {
border-left: 3px solid #A63D2F;
padding-left: 0.9rem;
}
.msg-title {
color: #A63D2F;
font-weight: 500;
}
.msg-hint {
color: #6B6B66;
font-size: 0.9rem;
}
[data-testid="stCaptionContainer"],
small {
color: #6B6B66;
}
[data-testid="stExpander"] details {
background: transparent;
border: 1px solid #DAD8D0;
border-radius: 4px;
}
</style>"""

st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


# 3. Example questions and table descriptions
EXAMPLES = [
    "Show the top 5 employees with the highest salary",
    "Average salary in each department",
    "Which departments have no employees",
    "Employees hired in the last two years",
]

SCHEMA = {
    "employees": {
        "id": "Unique identifier for each employee.",
        "name": "Employee's full name.",
        "department_id": "Identifier of the employee's department.",
        "job_title": "Employee's job title.",
        "salary": "Employee's annual salary.",
        "hire_date": "Date the employee was hired.",
    },
    "departments": {
        "id": "Unique identifier for each department.",
        "name": "Department name.",
        "location": "Department's office location.",
    },
    "projects": {
        "id": "Unique identifier for each project.",
        "name": "Project name.",
        "department_id": "Identifier of the department responsible for the project.",
        "status": "Project status.",
        "budget": "Project budget.",
    },
    "employee_projects": {
        "id": "Unique identifier for each project assignment.",
        "employee_id": "Identifier of the assigned employee.",
        "project_id": "Identifier of the project.",
        "assigned_date": "Date the employee joined the project.",
        "hours_per_week": "Employee's planned weekly hours for the project.",
    },
    "sales": {
        "id": "Unique identifier for each sales record.",
        "employee_id": "Identifier of the employee responsible for the sale.",
        "customer": "Synthetic customer company name.",
        "product": "Product or service sold.",
        "amount": "Sale amount.",
        "sale_date": "Date the sale was recorded.",
    },
    "customers": {
        "id": "Unique identifier for each customer.",
        "name": "Customer company name.",
        "industry": "Customer's industry.",
        "city": "Customer's city.",
        "state": "Customer's state.",
        "created_at": "Date the customer record was created.",
    },
    "products": {
        "id": "Unique identifier for each product.",
        "name": "Product name.",
        "category": "Product category.",
        "list_price": "Standard listed price.",
    },
    "orders": {
        "id": "Unique identifier for each order.",
        "customer_id": "Identifier of the customer who placed the order.",
        "employee_id": "Identifier of the employee who handled the order.",
        "order_date": "Date the order was placed.",
        "status": "Order status: Pending, Completed, or Cancelled.",
    },
    "order_items": {
        "id": "Unique identifier for each order line.",
        "order_id": "Identifier of the order.",
        "product_id": "Identifier of the product.",
        "quantity": "Number of product units in the order line.",
        "unit_price": "Price per unit for this order line.",
    },
    "salary_history": {
        "id": "Unique identifier for each salary record.",
        "employee_id": "Identifier of the employee.",
        "effective_date": "Date this salary took effect.",
        "salary": "Employee's annual salary on that date.",
    },
    "project_milestones": {
        "id": "Unique identifier for each project milestone.",
        "project_id": "Identifier of the project.",
        "name": "Milestone name.",
        "due_date": "Milestone due date.",
        "status": "Milestone status.",
    },
    "office_locations": {
        "id": "Unique identifier for each office.",
        "name": "Office name.",
        "city": "Office city.",
        "state": "Office state.",
        "country": "Office country.",
        "timezone": "Office timezone.",
    },
    "employee_location_history": {
        "id": "Unique identifier for each employee location period.",
        "employee_id": "Identifier of the employee.",
        "location_id": "Identifier of the office.",
        "start_date": "First date at this office.",
        "end_date": "Last date at this office; null means current.",
    },
    "performance_reviews": {
        "id": "Unique identifier for each review.",
        "employee_id": "Identifier of the reviewed employee.",
        "reviewer_id": "Identifier of the reviewing employee.",
        "review_period_start": "First date in the review period.",
        "review_period_end": "Last date in the review period.",
        "review_date": "Date the review was completed.",
        "rating": "Review rating from 1 to 5.",
        "comments": "Written review comments.",
    },
    "leave_requests": {
        "id": "Unique identifier for each leave request.",
        "employee_id": "Identifier of the employee requesting leave.",
        "leave_type": "Annual, Sick, Personal, Parental, or Unpaid leave.",
        "start_date": "First day of the requested leave.",
        "end_date": "Last day of the requested leave.",
        "requested_days": "Number of requested calendar days.",
        "status": "Pending, Approved, Rejected, or Cancelled.",
        "requested_at": "Timestamp when the request was submitted.",
    },
    "training_courses": {
        "id": "Unique identifier for each training course.",
        "name": "Course name.",
        "category": "Course category.",
        "duration_hours": "Course duration in hours.",
        "is_required": "Whether the course is required.",
    },
    "employee_training": {
        "id": "Unique identifier for each employee enrollment.",
        "employee_id": "Identifier of the enrolled employee.",
        "course_id": "Identifier of the training course.",
        "enrolled_on": "Enrollment date.",
        "completed_on": "Completion date, if completed.",
        "status": "Enrolled, In Progress, Completed, or Cancelled.",
        "score": "Course score from 0 to 100, when completed.",
    },
    "vendors": {
        "id": "Unique identifier for each vendor.",
        "name": "Vendor company name.",
        "contact_name": "Vendor contact person.",
        "email": "Vendor contact email.",
        "phone": "Vendor contact phone.",
        "city": "Vendor city.",
        "state": "Vendor state.",
        "country": "Vendor country.",
        "active": "Whether the vendor is active.",
        "created_at": "Date the vendor record was created.",
    },
    "purchase_orders": {
        "id": "Unique identifier for each purchase order.",
        "vendor_id": "Identifier of the vendor.",
        "created_by_employee_id": "Employee who created the order.",
        "order_date": "Purchase order date.",
        "expected_delivery_date": "Expected delivery date.",
        "status": "Draft, Submitted, Approved, Partially Received, Received, or Cancelled.",
    },
    "purchase_order_items": {
        "id": "Unique identifier for each purchase order line.",
        "purchase_order_id": "Identifier of the purchase order.",
        "product_id": "Identifier of the product.",
        "quantity": "Number of units ordered.",
        "unit_cost": "Cost per unit.",
    },
    "vendor_invoices": {
        "id": "Unique identifier for each vendor invoice.",
        "vendor_id": "Identifier of the vendor.",
        "purchase_order_id": "Identifier of the related purchase order.",
        "invoice_number": "Vendor invoice reference.",
        "invoice_date": "Invoice date.",
        "due_date": "Payment due date.",
        "total_amount": "Invoice amount.",
        "status": "Received, Partially Paid, Paid, Overdue, or Cancelled.",
    },
    "vendor_payments": {
        "id": "Unique identifier for each vendor payment.",
        "invoice_id": "Identifier of the invoice being paid.",
        "payment_date": "Payment date.",
        "amount": "Payment amount.",
        "payment_method": "Bank Transfer, Credit Card, Cheque, or Cash.",
        "status": "Pending, Completed, Failed, or Refunded.",
        "reference": "Payment reference.",
    },
    "support_tickets": {
        "id": "Unique identifier for each support ticket.",
        "customer_id": "Identifier of the customer who opened the ticket.",
        "assigned_employee_id": "Assigned employee, if any.",
        "subject": "Ticket subject.",
        "description": "Ticket description.",
        "priority": "Low, Medium, High, or Urgent.",
        "status": "Open, In Progress, Waiting on Customer, Resolved, or Closed.",
        "channel": "Email, Phone, Web, or In Person.",
        "opened_at": "Timestamp when the ticket was opened.",
        "closed_at": "Closing timestamp, if resolved or closed.",
    },
}


# 4. SQL generation and database access
# generate_sql is a rule-based stand-in for a language model: it looks for
# keywords in the question. Rules are checked top to bottom; the first match wins.
def generate_sql_demo(question):
    """Takes the question text. Returns a dict with "sql" and "explanation"."""
    q = question.strip().lower()

    # Demo triggers for the error states (kept first on purpose)
    if "offline" in q:
        raise ConnectionError("The SQL generation service is unavailable.")
    if "delete" in q:
        return {
            "sql": "DELETE FROM employees WHERE salary < 70000;",
            "explanation": "This query would delete employees below the salary threshold.",
        }
    if "bonus" in q:
        return {
            "sql": "SELECT name, bonus FROM employees ORDER BY bonus DESC;",
            "explanation": "The query sorts employees by bonus, highest first.",
        }

    # "top 5 employees", "top 3 highest paid"
    match = re.search(r"top (\d+)", q)
    if match:
        n = int(match.group(1))
        return {
            "sql": (
                "SELECT name, job_title, salary FROM employees "
                f"ORDER BY salary DESC LIMIT {n};"
            ),
            "explanation": (
                "The query sorts employees by salary, highest first. "
                f"It returns the {n} highest-paid employees."
            ),
        }

    # "who works in sales", "employees in engineering"
    for dept in ["engineering", "sales", "hr", "finance"]:
        if re.search(rf"\b{dept}\b", q) and not re.search(r"average|avg|how many|count", q):
            name = "HR" if dept == "hr" else dept.title()
            return {
                "sql": (
                    "SELECT e.name, e.job_title, e.salary FROM employees e "
                    "JOIN departments d ON d.id = e.department_id "
                    f"WHERE d.name = '{name}';"
                ),
                "explanation": (
                    f"The query finds the {name} department. "
                    "It lists the employees who belong to it."
                ),
            }

    # "which departments have no employees"
    if re.search(r"no employees|without employees|empty department", q):
        return {
            "sql": (
                "SELECT d.name AS department, d.location FROM departments d "
                "LEFT JOIN employees e ON e.department_id = d.id "
                "WHERE e.id IS NULL;"
            ),
            "explanation": (
                "The query keeps departments without a matching employee. "
                "It shows each department's name and location."
            ),
        }

    # "how many employees in each department"
    if re.search(r"how many|count|number of", q) and "department" in q:
        return {
            "sql": (
                "SELECT d.name AS department, COUNT(e.id) AS employees "
                "FROM departments d LEFT JOIN employees e ON e.department_id = d.id "
                "GROUP BY d.name ORDER BY employees DESC;"
            ),
            "explanation": (
                "The query counts the employees in each department. "
                "Departments with none show 0."
            ),
        }

    # "average salary in each department"
    if re.search(r"average|avg", q) and "salary" in q:
        return {
            "sql": (
                "SELECT d.name AS department, ROUND(AVG(e.salary), 0) AS average_salary "
                "FROM departments d JOIN employees e ON e.department_id = d.id "
                "GROUP BY d.name ORDER BY average_salary DESC;"
            ),
            "explanation": (
                "The query groups employees by department and calculates each average salary. "
                "It lists departments from the highest average to the lowest."
            ),
        }

    # "employees hired in the last two years"
    if re.search(r"hired|joined|recent|new hire", q):
        return {
            "sql": (
                "SELECT name, job_title, hire_date FROM employees "
                "WHERE hire_date >= CURRENT_DATE - INTERVAL '2 years' "
                "ORDER BY hire_date DESC;"
            ),
            "explanation": (
                "The query filters employees hired within the last two years. "
                "It sorts those employees by hire date, newest first."
            ),
        }

    # Fallback for any other question
    return {
        "sql": "SELECT name, job_title, salary, hire_date FROM employees LIMIT 10;",
        "explanation": (
            "This question is not one the tool recognises. "
            "It returns up to ten employees with their salary and hire date."
        ),
    }

def generate_sql(question):
    """Uses the language model when an API key is set, otherwise the demo rules."""
    if os.environ.get("GROQ_API_KEY"):
        from backend import generate_sql as ask_model
        return ask_model(question)
    return generate_sql_demo(question)

def run_query(sql):
    """Runs a read-only query on Supabase PostgreSQL and returns a DataFrame."""
    with get_database_engine().connect() as connection:
        with connection.begin():
            connection.exec_driver_sql("SET TRANSACTION READ ONLY")
            return pd.read_sql_query(text(sql), connection)


# 5. Query safety checks and result handling
def is_single_select(sql):
    """Return whether SQL is a single, read-only SELECT statement."""
    statement = sql.strip()
    if statement.endswith(";"):
        statement = statement[:-1].rstrip()
    if ";" in statement or re.match(r"^SELECT\b", statement, re.IGNORECASE) is None:
        return False
    forbidden_words = (
        r"\b(insert|update|delete|drop|alter|create|attach|detach|pragma|truncate)\b"
    )
    return re.search(forbidden_words, statement, re.IGNORECASE) is None


def process_question(question):
    """Generate, validate, and run a question, returning a status for the page."""
    if not question.strip():
        return {"status": "empty"}

    try:
        response = generate_sql(question)
    except Exception:
        logging.exception("Could not generate SQL for the question.")
        return {"status": "api_error"}

    sql = response["sql"]
    if not is_single_select(sql):
        return {"status": "blocked"}

    try:
        df = run_query(sql)
    except Exception:
        logging.exception("Could not run the generated SQL.")
        return {"status": "sql_error"}

    return {
        "status": "ok",
        "sql": sql,
        "explanation": response["explanation"],
        "df": df,
    }


# 6. Session state and example selection
st.session_state.setdefault("question", "")
st.session_state.setdefault("outcome", None)


def use_example(text):
    st.session_state["question"] = text


# 7. Reusable display helpers
def section_heading(text):
    """Display a small heading with the app's shared heading style."""
    st.markdown(
        f'<p class="section-heading">{html.escape(text)}</p>',
        unsafe_allow_html=True,
    )


def show_error(title, hint):
    """Display an escaped inline error and a smaller hint."""
    st.markdown(
        '<div class="msg-error">'
        f'<div class="msg-title">{html.escape(title)}</div>'
        f'<div class="msg-hint">{html.escape(hint)}</div>'
        "</div>",
        unsafe_allow_html=True,
    )


def format_sql(sql):
    """Put SQL clauses and top-level select expressions on separate lines."""
    tokens = re.compile(
        r"'(?:''|[^'])*'|\"(?:\"\"|[^\"])*\"|`(?:``|[^`])*`|\[(?:[^\]])*\]"
        r"|--[^\r\n]*|/\*[\s\S]*?\*/"
        r"|\b(?:LEFT\s+OUTER\s+JOIN|RIGHT\s+OUTER\s+JOIN|FULL\s+OUTER\s+JOIN|"
        r"LEFT\s+JOIN|RIGHT\s+JOIN|FULL\s+JOIN|INNER\s+JOIN|CROSS\s+JOIN|"
        r"GROUP\s+BY|ORDER\s+BY|UNION\s+ALL|SELECT|FROM|JOIN|ON|WHERE|"
        r"HAVING|LIMIT|OFFSET|UNION|AND|OR)\b|[(),;]",
        re.IGNORECASE,
    )
    clauses = {
        "FROM",
        "LEFT JOIN",
        "RIGHT JOIN",
        "FULL JOIN",
        "LEFT OUTER JOIN",
        "RIGHT OUTER JOIN",
        "FULL OUTER JOIN",
        "INNER JOIN",
        "CROSS JOIN",
        "JOIN",
        "ON",
        "WHERE",
        "GROUP BY",
        "HAVING",
        "ORDER BY",
        "LIMIT",
        "OFFSET",
        "UNION",
        "UNION ALL",
        "AND",
        "OR",
        "SELECT",
    }

    parts = []
    depth = 0
    position = 0

    def append_gap(gap):
        normalized_gap = re.sub(r"\s+", " ", gap)
        if not normalized_gap:
            return
        if not parts:
            parts.append(normalized_gap.lstrip())
        elif parts[-1].endswith((" ", "\n")):
            parts.append(normalized_gap.lstrip())
        elif parts[-1] == "(":
            parts.append(normalized_gap.strip())
        elif normalized_gap.strip():
            parts.append(" " + normalized_gap.strip())
        else:
            parts.append(" ")

    for match in tokens.finditer(sql):
        token = match.group()
        keyword = token.upper()
        gap = sql[position:match.start()]
        if depth == 0 and keyword in clauses:
            append_gap(gap)
            if keyword == "SELECT" and not "".join(parts).strip():
                parts.append("SELECT ")
            else:
                current = "".join(parts).rstrip()
                parts = [current] if current else []
                if parts:
                    parts.append("\n")
                if keyword in {"ON", "AND", "OR"}:
                    parts.append("    ")
                parts.append(keyword + " ")
        elif token == "," and depth == 0:
            append_gap(gap.rstrip())
            parts.extend([",\n    "])
        elif token == ")":
            append_gap(gap.rstrip())
            parts.append(token)
            depth = max(0, depth - 1)
        else:
            append_gap(gap)
            parts.append(token)
            if token == "(":
                depth += 1
        position = match.end()

    append_gap(sql[position:])
    return "".join(parts).strip()


def show_table(df):
    """Show a table across Streamlit versions with either dataframe width API."""
    try:
        st.dataframe(df, width="stretch", hide_index=True)
    except Exception:
        st.dataframe(df, use_container_width=True, hide_index=True)


# 8. Question input and generation controls
st.title("Natural Language to SQL Generator")
st.write("Ask a question about employees and departments in plain English.")
st.divider()
st.text_area("Your question", key="question")
st.markdown('<p class="muted">Or start from an example:</p>', unsafe_allow_html=True)

with st.container(key="examples"):
    example_columns = st.columns(len(EXAMPLES), gap="small")
    for i, example in enumerate(EXAMPLES):
        with example_columns[i]:
            st.button(
                example,
                key=f"example_{i}",
                on_click=use_example,
                args=(example,),
                use_container_width=True,
            )

with st.container(key="generate"):
    if st.button("Generate SQL", type="primary"):
        with st.spinner("Generating query"):
            st.session_state["outcome"] = process_question(
                st.session_state["question"]
            )


# 9. Query results and inline error states
outcome = st.session_state["outcome"]

if outcome:
    if outcome["status"] == "ok":
        st.divider()
        section_heading("SQL")
        st.code(format_sql(outcome["sql"]), language="sql")

        st.divider()
        section_heading("How it works")
        st.write(outcome["explanation"])

        st.divider()
        section_heading("Results")
        rows = len(outcome["df"])
        st.caption(f"{rows} row{'' if rows == 1 else 's'} returned")
        show_table(outcome["df"])
    else:
        error_messages = {
            "empty": (
                "Enter a question first.",
                "Type one above, or pick an example.",
            ),
            "blocked": (
                "Only read-only SELECT queries are allowed.",
                "Rephrase the question so it asks to view data, not change it.",
            ),
            "sql_error": (
                "The query could not be run on the database.",
                "Try rewording the question, and refer to the tables listed under Database tables.",
            ),
            "api_error": (
                "The query could not be generated.",
                "Check your connection and try again. If it keeps happening, tell the tool owner.",
            ),
        }
        title, hint = error_messages[outcome["status"]]
        show_error(title, hint)


# 10. Database table reference
st.divider()
with st.expander("Database tables", expanded=False):
    for table_name, columns in SCHEMA.items():
        section_heading(table_name)
        for column_name, description in columns.items():
            st.markdown(f"- **{column_name}**: {description}")