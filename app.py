import os
import re
import sqlite3
import html
from pathlib import Path
from io import BytesIO
from datetime import datetime
from functools import wraps

from flask import (
    Flask, render_template, request, jsonify,
    send_file, session, redirect, url_for
)

from werkzeug.security import (
    generate_password_hash,
    check_password_hash
)

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.platypus import (
    SimpleDocTemplate, Table, TableStyle,
    Paragraph, Spacer
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm



app = Flask(__name__)

app.secret_key = os.environ.get(
    "FLASK_SECRET_KEY",
    "HRM-Pro-Demo-Secret-Key-Change-Before-Deployment"
)

DB = Path(__file__).with_name("database.db")

app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("HTTPS_ENABLED") == "1",
    PERMANENT_SESSION_LIFETIME=3600
)


@app.after_request
def prevent_cache(response):
    response.headers["Cache-Control"] = (
        "no-store, no-cache, must-revalidate, max-age=0"
    )
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    response.headers["Vary"] = "Cookie"
    return response


def get_db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def employee_id_from_input(value):
    """
    Accept either database ID such as 1
    or display ID such as EMP-1.
    """
    value = str(value or "").strip().upper()

    if value.startswith("EMP-"):
        value = value[4:]

    if not value.isdigit():
        return None

    return int(value)


def init_db():
    conn = get_db()

    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS employees (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT,
                phone TEXT,
                department TEXT,
                designation TEXT,
                basic_salary REAL NOT NULL,
                joining_date TEXT
            )
        """)

        # Add employee active status if it does not exist
        employee_columns = [
            column["name"]
            for column in conn.execute(
                "PRAGMA table_info(employees)"
            ).fetchall()
        ]

        if "is_active" not in employee_columns:
            conn.execute("""
                ALTER TABLE employees
                ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1
            """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS attendance (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                employee_id INTEGER NOT NULL,
                attendance_date TEXT NOT NULL,
                status TEXT NOT NULL,
                UNIQUE(employee_id, attendance_date),
                FOREIGN KEY(employee_id) REFERENCES employees(id)
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS leaves (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                employee_id INTEGER NOT NULL,
                leave_type TEXT,
                from_date TEXT,
                to_date TEXT,
                reason TEXT,
                status TEXT DEFAULT 'Pending',
                FOREIGN KEY(employee_id) REFERENCES employees(id)
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS payroll (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                employee_id INTEGER NOT NULL,
                pay_month TEXT NOT NULL,
                basic_salary REAL,
                allowance REAL,
                deduction REAL,
                net_salary REAL,
                generated_date TEXT,
                UNIQUE(employee_id, pay_month),
                FOREIGN KEY(employee_id) REFERENCES employees(id)
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS admins (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS employee_accounts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                employee_id INTEGER NOT NULL UNIQUE,
                email TEXT NOT NULL UNIQUE,
                password TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(employee_id)
                    REFERENCES employees(id)
                    ON DELETE CASCADE
            )
        """)

        
        conn.execute("""
            CREATE TABLE IF NOT EXISTS manager_accounts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                role TEXT NOT NULL CHECK (
                    role IN ('hr_manager', 'payroll_manager')
                ),
                password TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        
        conn.execute("""
            CREATE TABLE IF NOT EXISTS audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                employee_id INTEGER NOT NULL,
                employee_name TEXT NOT NULL,
                changed_by TEXT NOT NULL,
                changed_by_role TEXT NOT NULL,
                old_salary REAL NOT NULL,
                new_salary REAL NOT NULL,
                changed_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(employee_id) REFERENCES employees(id)
            )
        """)

        
        conn.commit()

    finally:
        conn.close()


def admin_required(view_function):

    @wraps(view_function)
    def wrapper(*args, **kwargs):

        if (
            session.get("role") != "admin"
            or not session.get("admin_id")
        ):
            session.clear()

            if request.path.startswith("/api/"):
                return jsonify({
                    "error": "Admin login required."
                }), 401

            return redirect(url_for("login"))

        return view_function(*args, **kwargs)

    return wrapper


def employee_required(view_function):

    @wraps(view_function)
    def wrapper(*args, **kwargs):

        if (
            session.get("role") != "employee"
            or not session.get("employee_id")
        ):
            session.clear()

            if request.path.startswith("/api/"):
                return jsonify({
                    "error": "Employee login required."
                }), 401

            return redirect(url_for("employee_login"))

        return view_function(*args, **kwargs)

    return wrapper



def any_login_required(view_function):

    @wraps(view_function)
    def wrapper(*args, **kwargs):

        if session.get("role") not in [
            "admin", "employee", "hr_manager", "payroll_manager"
        ]:
            session.clear()

            if request.path.startswith("/api/"):
                return jsonify({"error": "Please login."}), 401

            return redirect(url_for("portal"))

        return view_function(*args, **kwargs)

    return wrapper


def manager_required(view_function):

    @wraps(view_function)
    def wrapper(*args, **kwargs):

        if (
            session.get("role") not in ["hr_manager", "payroll_manager"]
            or not session.get("manager_id")
        ):
            if request.path.startswith("/api/"):
                return jsonify({"error": "Manager login required."}), 401

            return redirect(url_for("manager_login"))

        return view_function(*args, **kwargs)

    return wrapper


def hr_access_required(view_function):

    @wraps(view_function)
    def wrapper(*args, **kwargs):

        if session.get("role") not in ["admin", "hr_manager"]:
            if request.path.startswith("/api/"):
                return jsonify({"error": "HR Manager access required."}), 403

            return redirect(url_for("portal"))

        return view_function(*args, **kwargs)

    return wrapper


def payroll_access_required(view_function):

    @wraps(view_function)
    def wrapper(*args, **kwargs):

        if session.get("role") not in ["admin", "payroll_manager"]:
            if request.path.startswith("/api/"):
                return jsonify({"error": "Payroll Manager access required."}), 403

            return redirect(url_for("portal"))

        return view_function(*args, **kwargs)

    return wrapper


@app.route("/")
def portal():

    if session.get("role") == "admin":
        return redirect(url_for("admin_dashboard"))

    if session.get("role") == "employee":
        return redirect(url_for("employee_dashboard"))

    if session.get("role") in [
        "hr_manager", "payroll_manager"
    ]:
        return redirect(url_for("manager_dashboard"))

    return render_template("portal.html")


@app.route("/register", methods=["GET", "POST"])
def register():

    if session.get("role") == "admin":
        return redirect(url_for("admin_dashboard"))

    error = None

    if request.method == "POST":

        username = request.form.get(
            "username", ""
        ).strip()

        password = request.form.get(
            "password", ""
        )

        confirm_password = request.form.get(
            "confirm_password", ""
        )

        if not username or not password or not confirm_password:
            error = "Please fill in all required fields."

        elif len(password) < 8:
            error = "Password must contain at least 8 characters."

        elif password != confirm_password:
            error = "Passwords do not match."

        else:
            conn = get_db()

            try:
                conn.execute("""
                    INSERT INTO admins (username, password)
                    VALUES (?, ?)
                """, (
                    username,
                    generate_password_hash(password)
                ))

                conn.commit()

                return render_template(
                    "login.html",
                    success="Admin account created successfully. Please login."
                )

            except sqlite3.IntegrityError:
                error = "This username already exists."

            finally:
                conn.close()

    return render_template("register.html", error=error)


@app.route("/login", methods=["GET", "POST"])
def login():

    if session.get("role") == "admin":
        return redirect(url_for("admin_dashboard"))

    error = None

    if request.method == "POST":

        username = request.form.get(
            "username", ""
        ).strip()

        password = request.form.get("password", "")

        conn = get_db()

        try:
            admin = conn.execute("""
                SELECT * FROM admins
                WHERE username = ?
            """, (username,)).fetchone()

        finally:
            conn.close()

        if admin and check_password_hash(
            admin["password"], password
        ):

            session.clear()

            session["role"] = "admin"
            session["admin_id"] = admin["id"]
            session["admin_username"] = admin["username"]
            session.permanent = True

            return redirect(url_for("admin_dashboard"))

        error = "Invalid username or password."

    return render_template("login.html", error=error)


@app.route("/employee/register", methods=["GET", "POST"])
def employee_register():

    if session.get("role") == "employee":
        return redirect(url_for("employee_dashboard"))

    error = None

    if request.method == "POST":

        employee_input = request.form.get(
            "employee_id", ""
        ).strip()

        email = request.form.get(
            "email", ""
        ).strip().lower()

        password = request.form.get("password", "")

        confirm_password = request.form.get(
            "confirm_password", ""
        )

        employee_id = employee_id_from_input(employee_input)

        if not employee_id or not email or not password:
            error = "Please enter valid employee details."

        elif len(password) < 8:
            error = "Password must contain at least 8 characters."

        elif password != confirm_password:
            error = "Passwords do not match."

        else:
            conn = get_db()

            try:
                employee = conn.execute("""
                    SELECT id, name, email
                    FROM employees
                    WHERE id = ?
                """, (employee_id,)).fetchone()

                if employee is None:
                    error = "Employee ID not found."

                elif not employee["email"]:
                    error = (
                        "Your employee email is not registered. "
                        "Please contact the administrator."
                    )

                elif employee["email"].strip().lower() != email:
                    error = (
                        "Email does not match the employee record."
                    )

                else:
                    conn.execute("""
                        INSERT INTO employee_accounts
                        (employee_id, email, password)
                        VALUES (?, ?, ?)
                    """, (
                        employee_id,
                        email,
                        generate_password_hash(password)
                    ))

                    conn.commit()

                    return render_template(
                        "employee_login.html",
                        success="Registration successful. Please login."
                    )

            except sqlite3.IntegrityError:
                error = (
                    "An account already exists for this employee "
                    "or email address."
                )

            finally:
                conn.close()

    return render_template(
        "employee_register.html",
        error=error
    )


@app.route("/employee/login", methods=["GET", "POST"])
def employee_login():

    if session.get("role") == "employee":
        return redirect(url_for("employee_dashboard"))

    error = None

    if request.method == "POST":

        email = request.form.get(
            "email", ""
        ).strip().lower()

        password = request.form.get("password", "")

        conn = get_db()

        try:
            account = conn.execute("""
                SELECT
                    employee_accounts.*,
                    employees.name
                FROM employee_accounts
                JOIN employees
                ON employee_accounts.employee_id = employees.id
                WHERE employee_accounts.email = ?
            """, (email,)).fetchone()

        finally:
            conn.close()

        if account and check_password_hash(
            account["password"], password
        ):

            session.clear()

            session["role"] = "employee"
            session["employee_id"] = account["employee_id"]
            session["employee_account_id"] = account["id"]
            session["employee_name"] = account["name"]
            session.permanent = True

            return redirect(url_for("employee_dashboard"))

        error = "Invalid email or password."

    return render_template(
        "employee_login.html",
        error=error
    )



@app.route("/manager/login", methods=["GET", "POST"])
def manager_login():

    if session.get("role") == "hr_manager":
        return redirect(url_for("manager_dashboard"))

    if session.get("role") == "payroll_manager":
        return redirect(url_for("manager_dashboard"))

    error = None

    if request.method == "POST":

        email = request.form.get(
            "email", ""
        ).strip().lower()

        password = request.form.get("password", "")

        conn = get_db()

        try:
            account = conn.execute("""
                SELECT *
                FROM manager_accounts
                WHERE email = ?
            """, (email,)).fetchone()

        finally:
            conn.close()

        if account and check_password_hash(
            account["password"], password
        ):

            session.clear()

            session["role"] = account["role"]
            session["manager_id"] = account["id"]
            session["manager_name"] = account["name"]
            session["manager_email"] = account["email"]

            session.permanent = True

            return redirect(url_for("manager_dashboard"))

        error = "Invalid email or password."

    return render_template(
        "manager_login.html",
        error=error
    )



# -----------------------------------------------------
# HR MANAGER LOGIN
# -----------------------------------------------------

@app.route("/hr/login", methods=["GET", "POST"])
def hr_login():

    if session.get("role") in ["hr_manager", "payroll_manager"]:
        return redirect(url_for("manager_dashboard"))

    error = None

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        conn = get_db()

        try:
            account = conn.execute("""
                SELECT *
                FROM manager_accounts
                WHERE email = ?
            """, (email,)).fetchone()

        finally:
            conn.close()

        if (
            account
            and account["role"] == "hr_manager"
            and check_password_hash(account["password"], password)
        ):

            session.clear()

            session["role"] = "hr_manager"
            session["manager_id"] = account["id"]
            session["manager_name"] = account["name"]
            session["manager_email"] = account["email"]

            session.permanent = True

            return redirect(url_for("manager_dashboard"))

        error = "Invalid HR Manager email or password."

    return render_template("hr_login.html", error=error)


# -----------------------------------------------------
# PAYROLL MANAGER LOGIN
# -----------------------------------------------------

@app.route("/payroll/login", methods=["GET", "POST"])
def payroll_login():

    if session.get("role") in ["hr_manager", "payroll_manager"]:
        return redirect(url_for("manager_dashboard"))

    error = None

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        conn = get_db()

        try:
            account = conn.execute("""
                SELECT *
                FROM manager_accounts
                WHERE email = ?
            """, (email,)).fetchone()

        finally:
            conn.close()

        if (
            account
            and account["role"] == "payroll_manager"
            and check_password_hash(account["password"], password)
        ):

            session.clear()

            session["role"] = "payroll_manager"
            session["manager_id"] = account["id"]
            session["manager_name"] = account["name"]
            session["manager_email"] = account["email"]

            session.permanent = True

            return redirect(url_for("manager_dashboard"))

        error = "Invalid Payroll Manager email or password."

    return render_template("payroll_login.html", error=error)



# -----------------------------------------------------
# HR MANAGER REGISTRATION
# -----------------------------------------------------

@app.route("/hr/register", methods=["GET", "POST"])
def hr_register():

    error = None

    if request.method == "POST":

        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not name or not email or not password or not confirm_password:
            error = "All fields are required."

        elif len(password) < 8:
            error = "Password must contain at least 8 characters."

        elif password != confirm_password:
            error = "Passwords do not match."

        else:
            conn = get_db()

            try:
                existing = conn.execute("""
                    SELECT id FROM manager_accounts
                    WHERE email = ?
                """, (email,)).fetchone()

                if existing:
                    error = "This email is already registered."

                else:
                    hashed_password = generate_password_hash(password)

                    conn.execute("""
                        INSERT INTO manager_accounts
                        (name, email, role, password)
                        VALUES (?, ?, ?, ?)
                    """, (
                        name,
                        email,
                        "hr_manager",
                        hashed_password
                    ))

                    conn.commit()

                    return redirect(url_for("hr_login"))

            finally:
                conn.close()

    return render_template("hr_register.html", error=error)



# -----------------------------------------------------
# PAYROLL MANAGER REGISTRATION
# -----------------------------------------------------

@app.route("/payroll/register", methods=["GET", "POST"])
def payroll_register():

    error = None

    if request.method == "POST":

        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not name or not email or not password or not confirm_password:
            error = "All fields are required."

        elif len(password) < 8:
            error = "Password must contain at least 8 characters."

        elif password != confirm_password:
            error = "Passwords do not match."

        else:
            conn = get_db()

            try:
                existing = conn.execute("""
                    SELECT id FROM manager_accounts
                    WHERE email = ?
                """, (email,)).fetchone()

                if existing:
                    error = "This email is already registered."

                else:
                    hashed_password = generate_password_hash(password)

                    conn.execute("""
                        INSERT INTO manager_accounts
                        (name, email, role, password)
                        VALUES (?, ?, ?, ?)
                    """, (
                        name,
                        email,
                        "payroll_manager",
                        hashed_password
                    ))

                    conn.commit()

                    return redirect(url_for("payroll_login"))

            finally:
                conn.close()

    return render_template("payroll_register.html", error=error)


@app.route("/manager/register")
@admin_required
def manager_register():

    return render_template("manager_register.html")

@app.route("/manager")
@manager_required
def manager_dashboard():

    return render_template(
        "manager_dashboard.html",
        role=session.get("role"),
        manager_name=session.get("manager_name")
    )


@app.route("/api/managers", methods=["GET", "POST"])
@admin_required
def manage_managers():

    conn = get_db()

    try:
        # Display all manager accounts
        if request.method == "GET":

            managers = conn.execute("""
                SELECT id, name, email, role, created_at
                FROM manager_accounts
                ORDER BY id DESC
            """).fetchall()

            return jsonify([
                dict(manager) for manager in managers
            ])

        # Create a new manager account
        data = request.get_json(silent=True) or {}

        name = data.get("name", "").strip()
        email = data.get("email", "").strip().lower()
        role = data.get("role", "").strip()
        password = data.get("password", "")

        if not name or not email or not password or not role:
            return jsonify({
                "error": "All fields are required."
            }), 400

        if role not in ["hr_manager", "payroll_manager"]:
            return jsonify({
                "error": "Invalid manager role."
            }), 400

        if len(password) < 8:
            return jsonify({
                "error": "Password must contain at least 8 characters."
            }), 400

        existing = conn.execute("""
            SELECT id FROM manager_accounts
            WHERE email = ?
        """, (email,)).fetchone()

        if existing:
            return jsonify({
                "error": "This email is already registered."
            }), 409

        hashed_password = generate_password_hash(password)

        conn.execute("""
            INSERT INTO manager_accounts
            (name, email, role, password)
            VALUES (?, ?, ?, ?)
        """, (name, email, role, hashed_password))

        conn.commit()

        return jsonify({
            "message": "Manager account created successfully."
        }), 201

    finally:
        conn.close()


@app.route("/api/managers/<int:manager_id>", methods=["DELETE"])
@admin_required
def delete_manager(manager_id):

    conn = get_db()

    try:
        manager = conn.execute("""
            SELECT id FROM manager_accounts
            WHERE id = ?
        """, (manager_id,)).fetchone()

        if not manager:
            return jsonify({
                "error": "Manager account not found."
            }), 404

        conn.execute("""
            DELETE FROM manager_accounts
            WHERE id = ?
        """, (manager_id,))

        conn.commit()

        return jsonify({
            "message": "Manager account deleted successfully."
        })

    finally:
        conn.close()


@app.route("/logout", methods=["POST"])
@any_login_required
def logout():

    session.clear()

    return redirect(url_for("portal"))


@app.route("/admin")
@admin_required
def admin_dashboard():

    return render_template("index.html")


@app.route("/employee")
@employee_required
def employee_dashboard():

    return render_template("employee_dashboard.html")



@app.route("/api/employees", methods=["GET", "POST"])
@any_login_required
def employees():

    role = session.get("role")
    conn = get_db()

    try:
        if request.method == "POST":

            if role not in ["admin", "hr_manager"]:
                return jsonify({
                    "error": "You do not have permission to add employees."
                }), 403

            data = request.get_json(silent=True) or {}

            try:
                name = data.get("name", "").strip()

                if not name:
                    return jsonify({
                        "error": "Employee name is required."
                    }), 400

                salary = float(data["basic_salary"])

                if salary < 0:
                    return jsonify({
                        "error": "Salary cannot be negative."
                    }), 400

                conn.execute("""
                    INSERT INTO employees (
                        name, email, phone, department,
                        designation, basic_salary, joining_date
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (
                    name,
                    data.get("email"),
                    data.get("phone"),
                    data.get("department"),
                    data.get("designation"),
                    salary,
                    data.get("joining_date")
                ))

                conn.commit()

                return jsonify({
                    "message": "Employee added successfully."
                }), 201

            except (KeyError, ValueError, TypeError):
                return jsonify({"error": "Invalid employee input. Please check the submitted details."}), 400

        if role == "employee":

            record = conn.execute("""
                SELECT *
                FROM employees
                WHERE id = ?
            """, (session["employee_id"],)).fetchone()

            if record is None:
                return jsonify({
                    "error": "Employee record not found."
                }), 404

            return jsonify([dict(record)])

        if role == "payroll_manager":

            records = conn.execute("""
                SELECT id, name, department, designation
                FROM employees
                ORDER BY id DESC
            """).fetchall()

            return jsonify([dict(row) for row in records])

        records = conn.execute("""
            SELECT *
            FROM employees
            WHERE is_active = 1
            ORDER BY id DESC
        """).fetchall()

        return jsonify([dict(row) for row in records])

    finally:
        conn.close()



@app.route(
    "/api/employees/<int:employee_id>",
    methods=["PUT", "DELETE"]
)
@any_login_required
def employee_detail(employee_id):

    role = session.get("role")
    conn = get_db()

    try:
        if request.method == "PUT":

            if role not in ["admin", "hr_manager"]:
                return jsonify({
                    "error": "You do not have permission to update employees."
                }), 403

            data = request.get_json(silent=True) or {}

            try:
                name = data.get("name", "").strip()
                salary = float(data["basic_salary"])

                if not name or salary < 0:
                    return jsonify({
                        "error": "Enter a valid name and salary."
                    }), 400

                existing_employee = conn.execute("""
                    SELECT id, name, basic_salary
                    FROM employees
                    WHERE id = ?
                """, (employee_id,)).fetchone()

                if existing_employee is None:
                    return jsonify({
                        "error": "Employee not found."
                    }), 404

                old_salary = float(existing_employee["basic_salary"])

                conn.execute("""
                    UPDATE employees
                    SET
                        name = ?,
                        email = ?,
                        phone = ?,
                        department = ?,
                        designation = ?,
                        basic_salary = ?,
                        joining_date = ?
                    WHERE id = ?
                """, (
                    name,
                    data.get("email"),
                    data.get("phone"),
                    data.get("department"),
                    data.get("designation"),
                    salary,
                    data.get("joining_date"),
                    employee_id
                ))

                # Save salary changes in the audit log
                if old_salary != salary:

                    if role == "admin":
                        changed_by = session.get("admin_username", "Admin")
                    else:
                        changed_by = session.get("manager_name", "HR Manager")

                    conn.execute("""
                        INSERT INTO audit_logs (
                            employee_id,
                            employee_name,
                            changed_by,
                            changed_by_role,
                            old_salary,
                            new_salary
                        )
                        VALUES (?, ?, ?, ?, ?, ?)
                    """, (
                        employee_id,
                        name,
                        changed_by,
                        role,
                        old_salary,
                        salary
                    ))

                conn.commit()

                return jsonify({
                    "message": "Employee updated successfully."
                })

            except (KeyError, ValueError, TypeError):
                return jsonify({
                    "error": "Invalid employee details. Please check the submitted information."
                }), 400

        # DEACTIVATE employee section
        if role != "admin":
            return jsonify({
                "error": "Only Admin can deactivate employees."
            }), 403

        cursor = conn.execute("""
            UPDATE employees
            SET is_active = 0
            WHERE id = ? AND is_active = 1
        """, (employee_id,))

        if cursor.rowcount == 0:
            return jsonify({
                "error": "Employee not found or already deactivated."
            }), 404

        conn.commit()

        return jsonify({
            "message": "Employee deactivated successfully."
        })

    except sqlite3.IntegrityError:
        return jsonify({
            "error": (
                "Employee has related attendance, leave or payroll "
                "records and cannot be deleted."
            )
        }), 400

    finally:
        conn.close()


@app.route("/api/attendance", methods=["GET", "POST"])
@any_login_required
def attendance():

    role = session.get("role")
    conn = get_db()

    try:
        if request.method == "POST":

            if role not in ["admin", "hr_manager"]:
                return jsonify({
                    "error": "You do not have permission to manage attendance."
                }), 403

            data = request.get_json(silent=True) or {}

            try:
                employee_id = int(data["employee_id"])
                attendance_date = data["attendance_date"]
                status = data["status"]

                datetime.strptime(attendance_date, "%Y-%m-%d")

                if status not in ["Present", "Absent", "Late"]:
                    return jsonify({
                        "error": "Invalid attendance status."
                    }), 400

                conn.execute("""
                    INSERT INTO attendance
                    (employee_id, attendance_date, status)
                    VALUES (?, ?, ?)
                """, (employee_id, attendance_date, status))

                conn.commit()

                return jsonify({
                    "message": "Attendance recorded successfully."
                }), 201

            except sqlite3.IntegrityError:
                return jsonify({
                    "error": "Attendance already exists for this employee and date, or employee does not exist."
                }), 400

            except (KeyError, ValueError, TypeError):
                return jsonify({"error": "Invalid attendance details. Please check the submitted information."}), 400
        if role == "employee":

            records = conn.execute("""
                SELECT attendance.*, employees.name
                FROM attendance
                JOIN employees
                ON attendance.employee_id = employees.id
                WHERE attendance.employee_id = ?
                ORDER BY attendance.attendance_date DESC
            """, (session["employee_id"],)).fetchall()

        else:

            records = conn.execute("""
                SELECT attendance.*, employees.name
                FROM attendance
                JOIN employees
                ON attendance.employee_id = employees.id
                ORDER BY attendance.attendance_date DESC,
                         attendance.id DESC
            """).fetchall()

        return jsonify([dict(row) for row in records])

    finally:
        conn.close()



@app.route("/api/leaves", methods=["GET", "POST"])
@any_login_required
def leaves():

    role = session.get("role")
    conn = get_db()

    try:
        if role == "payroll_manager":
            return jsonify({
                "error": "Payroll Manager does not have leave access."
            }), 403

        if request.method == "POST":

            if role not in ["admin", "hr_manager", "employee"]:
                return jsonify({
                    "error": "You do not have permission to apply for leave."
                }), 403

            data = request.get_json(silent=True) or {}

            try:
                leave_type = data.get("leave_type", "").strip()
                from_date = data.get("from_date", "")
                to_date = data.get("to_date", "")
                reason = data.get("reason", "")

                if not leave_type or not from_date or not to_date:
                    return jsonify({
                        "error": "Please provide leave type and dates."
                    }), 400

                datetime.strptime(from_date, "%Y-%m-%d")
                datetime.strptime(to_date, "%Y-%m-%d")

                if to_date < from_date:
                    return jsonify({
                        "error": "To date cannot be earlier than from date."
                    }), 400

                if role == "employee":
                    employee_id = session["employee_id"]
                else:
                    employee_id = int(data["employee_id"])

                conn.execute("""
                    INSERT INTO leaves (
                        employee_id, leave_type,
                        from_date, to_date, reason, status
                    )
                    VALUES (?, ?, ?, ?, ?, 'Pending')
                """, (
                    employee_id,
                    leave_type,
                    from_date,
                    to_date,
                    reason
                ))

                conn.commit()

                return jsonify({
                    "message": "Leave request submitted successfully."
                }), 201

            except sqlite3.IntegrityError:
                return jsonify({
                    "error": "Invalid employee ID."
                }), 400

            except (KeyError, ValueError, TypeError):
                return jsonify({"error": "Invalid leave details. Please check the submitted information."}), 400
            
        if role == "employee":

            records = conn.execute("""
                SELECT *
                FROM leaves
                WHERE employee_id = ?
                ORDER BY id DESC
            """, (session["employee_id"],)).fetchall()

        else:

            records = conn.execute("""
                SELECT leaves.*, employees.name
                FROM leaves
                JOIN employees
                ON leaves.employee_id = employees.id
                ORDER BY leaves.id DESC
            """).fetchall()

        return jsonify([dict(row) for row in records])

    finally:
        conn.close()


@app.route("/api/leaves/<int:leave_id>", methods=["PUT"])
@any_login_required
def update_leave(leave_id):

    if session.get("role") not in ["admin", "hr_manager"]:
        return jsonify({
            "error": "Only Admin and HR Manager can approve or reject leave."
        }), 403

    data = request.get_json(silent=True) or {}
    status = data.get("status")

    if status not in ["Approved", "Rejected"]:
        return jsonify({
            "error": "Status must be Approved or Rejected."
        }), 400

    conn = get_db()

    try:
        cursor = conn.execute("""
            UPDATE leaves
            SET status = ?
            WHERE id = ?
        """, (status, leave_id))

        if cursor.rowcount == 0:
            return jsonify({
                "error": "Leave request not found."
            }), 404

        conn.commit()

        return jsonify({
            "message": "Leave status updated successfully."
        })

    finally:
        conn.close()



@app.route("/api/leaves/<int:leave_id>", methods=["DELETE"])
@any_login_required
def cancel_employee_leave(leave_id):

    if session.get("role") != "employee":
        return jsonify({
            "error": "Only employees can cancel their own leave requests."
        }), 403

    conn = get_db()

    try:
        cursor = conn.execute("""
            UPDATE leaves
            SET status = 'Cancelled'
            WHERE id = ?
            AND employee_id = ?
            AND status = 'Pending'
        """, (leave_id, session["employee_id"]))

        if cursor.rowcount == 0:
            return jsonify({
                "error": "Leave request cannot be cancelled. It may already be approved, rejected, cancelled, or not belong to you."
            }), 400

        conn.commit()

        return jsonify({
            "message": "Leave request cancelled successfully."
        })

    finally:
        conn.close()


@app.route("/api/payroll", methods=["GET", "POST"])
@any_login_required
def payroll():

    role = session.get("role")

    if role not in ["admin", "payroll_manager"]:
        return jsonify({
            "error": "You do not have permission to access payroll."
        }), 403

    conn = get_db()

    try:
        if request.method == "POST":

            data = request.get_json(silent=True) or {}

            try:
                employee_id = int(data["employee_id"])
                pay_month = data["pay_month"]

                datetime.strptime(pay_month, "%Y-%m")

                employee = conn.execute("""
                    SELECT basic_salary
                    FROM employees
                    WHERE id = ?
                """, (employee_id,)).fetchone()

                if employee is None:
                    return jsonify({
                        "error": "Employee not found."
                    }), 404

                basic = float(employee["basic_salary"])
                allowance = float(data.get("allowance", 0))
                deduction = float(data.get("deduction", 0))

                if allowance < 0 or deduction < 0:
                    return jsonify({
                        "error": "Allowance and deduction cannot be negative."
                    }), 400

                if deduction > basic + allowance:
                    return jsonify({
                        "error": "Deduction cannot exceed total salary."
                    }), 400

                net = basic + allowance - deduction

                conn.execute("""
                    INSERT INTO payroll (
                        employee_id, pay_month, basic_salary,
                        allowance, deduction, net_salary,
                        generated_date
                    )
                    VALUES (?, ?, ?, ?, ?, ?, DATE('now'))
                """, (
                    employee_id,
                    pay_month,
                    basic,
                    allowance,
                    deduction,
                    net
                ))

                conn.commit()

                return jsonify({
                    "message": "Payroll generated successfully."
                }), 201

            except sqlite3.IntegrityError:
                return jsonify({
                    "error": "Payroll already generated for this employee and month."
                }), 400

            except (KeyError, ValueError, TypeError):
                return jsonify({"error": "Invalid payroll details. Please check the submitted information."}), 400

        records = conn.execute("""
            SELECT payroll.*, employees.name
            FROM payroll
            JOIN employees
            ON payroll.employee_id = employees.id
            ORDER BY payroll.id DESC
        """).fetchall()

        return jsonify([dict(row) for row in records])

    finally:
        conn.close()


@app.route("/api/payroll/<int:payroll_id>", methods=["PUT"])
@any_login_required
def update_payroll(payroll_id):

    if session.get("role") not in ["admin", "payroll_manager"]:
        return jsonify({
            "error": "Only Admin and Payroll Manager can update payroll."
        }), 403

    data = request.get_json(silent=True) or {}

    try:
        allowance = float(data["allowance"])
        deduction = float(data["deduction"])

        if allowance < 0 or deduction < 0:
            return jsonify({
                "error": "Allowance and deduction cannot be negative."
            }), 400

    except (KeyError, ValueError, TypeError):
        return jsonify({
            "error": "Please provide valid allowance and deduction values."
        }), 400

    conn = get_db()

    try:
        record = conn.execute("""
            SELECT basic_salary
            FROM payroll
            WHERE id = ?
        """, (payroll_id,)).fetchone()

        if record is None:
            return jsonify({
                "error": "Payroll record not found."
            }), 404

        basic = float(record["basic_salary"] or 0)

        if deduction > basic + allowance:
            return jsonify({
                "error": "Deduction cannot exceed total salary."
            }), 400

        net = basic + allowance - deduction

        conn.execute("""
            UPDATE payroll
            SET allowance = ?,
                deduction = ?,
                net_salary = ?
            WHERE id = ?
        """, (allowance, deduction, net, payroll_id))

        conn.commit()

        return jsonify({
            "message": "Payroll updated successfully."
        })

    finally:
        conn.close()


@app.route("/api/dashboard")
@admin_required
def dashboard():

    conn = get_db()

    try:
        employee_count = conn.execute("""
            SELECT COUNT(*) FROM employees
        """).fetchone()[0]

        present_count = conn.execute("""
            SELECT COUNT(*) FROM attendance
            WHERE attendance_date = DATE('now')
            AND status = 'Present'
        """).fetchone()[0]

        pending_count = conn.execute("""
            SELECT COUNT(*) FROM leaves
            WHERE status = 'Pending'
        """).fetchone()[0]

        payroll_total = conn.execute("""
            SELECT COALESCE(SUM(net_salary), 0)
            FROM payroll
            WHERE pay_month = strftime('%Y-%m', 'now')
        """).fetchone()[0]

        return jsonify({
            "employees": employee_count,
            "present": present_count,
            "pending_leaves": pending_count,
            "payroll_total": payroll_total
        })

    finally:
        conn.close()


@app.route("/api/employee/me")
@employee_required
def employee_me():

    conn = get_db()

    try:
        employee = conn.execute("""
            SELECT
                id,
                name,
                email,
                phone,
                department,
                designation,
                basic_salary,
                joining_date
            FROM employees
            WHERE id = ?
        """, (session["employee_id"],)).fetchone()

        if employee is None:
            session.clear()
            return jsonify({"error": "Employee record not found."}), 404

        record = dict(employee)
        record["employee_code"] = f"EMP-{record['id']}"

        return jsonify({"employee": record})

    finally:
        conn.close()


@app.route("/api/employee/attendance")
@employee_required
def employee_attendance():

    conn = get_db()

    try:
        records = conn.execute("""
            SELECT attendance_date, status
            FROM attendance
            WHERE employee_id = ?
            ORDER BY attendance_date DESC
        """, (session["employee_id"],)).fetchall()

        return jsonify({
            "attendance": [dict(row) for row in records]
        })

    finally:
        conn.close()


@app.route("/api/employee/payroll")
@employee_required
def employee_payroll():

    conn = get_db()

    try:
        records = conn.execute("""
            SELECT
                id,
                pay_month,
                basic_salary,
                allowance,
                deduction,
                net_salary,
                generated_date
            FROM payroll
            WHERE employee_id = ?
            ORDER BY pay_month DESC
        """, (session["employee_id"],)).fetchall()

        return jsonify({
            "payroll": [dict(row) for row in records]
        })

    finally:
        conn.close()


def generate_payslip_pdf(payroll_id, employee_id=None):

    conn = get_db()

    try:
        query = """
            SELECT
                payroll.*,
                employees.name,
                employees.email,
                employees.phone,
                employees.department,
                employees.designation,
                employees.joining_date
            FROM payroll
            JOIN employees
            ON payroll.employee_id = employees.id
            WHERE payroll.id = ?
        """

        params = [payroll_id]

        if employee_id is not None:
            query += " AND payroll.employee_id = ?"
            params.append(employee_id)

        record = conn.execute(query, params).fetchone()

        if record is None:
            return None

        record = dict(record)

    finally:
        conn.close()

    buffer = BytesIO()

    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=20 * mm,
        leftMargin=20 * mm,
        topMargin=20 * mm,
        bottomMargin=20 * mm
    )

    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        "PayslipTitle",
        parent=styles["Title"],
        textColor=colors.HexColor("#0F766E"),
        fontSize=22,
        spaceAfter=8
    )

    elements = []

    elements.append(Paragraph("HRM Pro", title_style))
    elements.append(Paragraph(
        "<b>Employee Salary Payslip</b>",
        styles["Heading2"]
    ))

    elements.append(Spacer(1, 12))

    elements.append(Paragraph(
        "Pay Period: " + html.escape(str(record["pay_month"] or "-")),
        styles["Normal"]
    ))

    elements.append(Paragraph(
        "Generated Date: " + html.escape(str(record["generated_date"] or "-")),
        styles["Normal"]
    ))

    elements.append(Spacer(1, 18))

    employee_data = [
        ["Employee Information", "Details"],
        ["Employee ID", f"EMP-{record['employee_id']}"],
        ["Employee Name", record["name"] or "-"],
        ["Email", record["email"] or "-"],
        ["Phone", record["phone"] or "-"],
        ["Department", record["department"] or "-"],
        ["Designation", record["designation"] or "-"]
    ]

    salary_data = [
        ["Salary Description", "Amount (INR)"],
        ["Basic Salary", f"{float(record['basic_salary'] or 0):,.2f}"],
        ["Allowance", f"{float(record['allowance'] or 0):,.2f}"],
        ["Deduction", f"{float(record['deduction'] or 0):,.2f}"],
        ["Net Salary", f"{float(record['net_salary'] or 0):,.2f}"]
    ]

    employee_table = Table(
        employee_data,
        colWidths=[65 * mm, 95 * mm]
    )

    salary_table = Table(
        salary_data,
        colWidths=[95 * mm, 65 * mm]
    )

    table_style = TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F766E")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [colors.white, colors.HexColor("#F1F5F9")]),
        ("PADDING", (0, 0), (-1, -1), 9),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE")
    ])

    employee_table.setStyle(table_style)
    salary_table.setStyle(table_style)

    elements.append(employee_table)
    elements.append(Spacer(1, 20))
    elements.append(Paragraph("Salary Breakdown", styles["Heading2"]))
    elements.append(Spacer(1, 8))
    elements.append(salary_table)
    elements.append(Spacer(1, 30))

    elements.append(Paragraph(
        "This is a computer-generated payslip.",
        styles["Italic"]
    ))

    document.build(elements)

    buffer.seek(0)

    filename = (
        f"Payslip_EMP-{record['employee_id']}_"
        f"{record['pay_month']}.pdf"
    )

    return send_file(
        buffer,
        as_attachment=True,
        download_name=filename,
        mimetype="application/pdf"
    )


@app.route("/employee/payslip/<int:payroll_id>")
@employee_required
def employee_payslip(payroll_id):

    result = generate_payslip_pdf(
        payroll_id,
        employee_id=session["employee_id"]
    )

    if result is None:
        return jsonify({
            "error": "Payslip not found or access denied."
        }), 404

    return result


@app.route("/admin/payslip/<int:payroll_id>")
@admin_required
def admin_payslip(payroll_id):

    result = generate_payslip_pdf(payroll_id)

    if result is None:
        return jsonify({
            "error": "Payslip not found."
        }), 404

    return result


@app.route("/manager/payslip/<int:payroll_id>")
@payroll_access_required
def manager_payslip(payroll_id):

    result = generate_payslip_pdf(payroll_id)

    if result is None:
        return jsonify({
            "error": "Payslip not found."
        }), 404

    return result



def generate_pdf_report(report_type):

    reports = {
        "employees": {
            "title": "Employee Information Report",
            "query": """
                SELECT id, name, email, phone, department,
                       designation, basic_salary, joining_date
                FROM employees
                ORDER BY id
            """,
            "headers": [
                "ID", "Name", "Email", "Phone",
                "Department", "Designation", "Salary", "Joining Date"
            ]
        },

        "attendance": {
            "title": "Attendance Records Report",
            "query": """
                SELECT employees.name,
                       attendance.attendance_date,
                       attendance.status
                FROM attendance
                JOIN employees
                ON attendance.employee_id = employees.id
                ORDER BY attendance.attendance_date DESC
            """,
            "headers": ["Employee", "Attendance Date", "Status"]
        },

        "leaves": {
            "title": "Leave Management Report",
            "query": """
                SELECT employees.name, leaves.leave_type,
                       leaves.from_date, leaves.to_date,
                       leaves.reason, leaves.status
                FROM leaves
                JOIN employees
                ON leaves.employee_id = employees.id
                ORDER BY leaves.id DESC
            """,
            "headers": [
                "Employee", "Leave Type", "From Date",
                "To Date", "Reason", "Status"
            ]
        },

        "payroll": {
            "title": "Payroll Records Report",
            "query": """
                SELECT employees.name, payroll.pay_month,
                       payroll.basic_salary, payroll.allowance,
                       payroll.deduction, payroll.net_salary,
                       payroll.generated_date
                FROM payroll
                JOIN employees
                ON payroll.employee_id = employees.id
                ORDER BY payroll.id DESC
            """,
            "headers": [
                "Employee", "Pay Month", "Basic Salary",
                "Allowance", "Deduction", "Net Salary",
                "Generated Date"
            ]
        }
    }

    if report_type not in reports:
        return None

    conn = get_db()

    try:
        report = reports[report_type]
        records = conn.execute(report["query"]).fetchall()

    finally:
        conn.close()

    buffer = BytesIO()

    page_size = (
        landscape(A4)
        if report_type in ["employees", "leaves", "payroll"]
        else A4
    )

    document = SimpleDocTemplate(
        buffer,
        pagesize=page_size,
        rightMargin=12 * mm,
        leftMargin=12 * mm,
        topMargin=15 * mm,
        bottomMargin=15 * mm
    )

    styles = getSampleStyleSheet()
    elements = []

    elements.append(Paragraph("<b>HRM Pro</b>", styles["Title"]))
    elements.append(Paragraph(report["title"], styles["Heading2"]))

    elements.append(Paragraph(
        "Generated on: " + datetime.now().strftime("%d-%m-%Y %H:%M"),
        styles["Normal"]
    ))

    elements.append(Spacer(1, 15))

    data = [report["headers"]]

    for record in records:
        data.append([
            str(value) if value is not None else "-"
            for value in record
        ])

    if not records:
        data.append(
            ["No records available"] +
            [""] * (len(report["headers"]) - 1)
        )

    table = Table(data, repeatRows=1, hAlign="LEFT")

    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F4E78")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [colors.white, colors.HexColor("#EAF0F7")]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7)
    ]))

    elements.append(table)

    document.build(elements)

    buffer.seek(0)

    filename = report_type.capitalize() + "_Report.pdf"

    return send_file(
        buffer,
        as_attachment=True,
        download_name=filename,
        mimetype="application/pdf"
    )



@app.route("/reports/<report_type>")
@any_login_required
def download_report(report_type):

    role = session.get("role")

    allowed_reports = {
        "admin": ["employees", "attendance", "leaves", "payroll"],
        "hr_manager": ["employees", "attendance", "leaves"],
        "payroll_manager": ["payroll"]
    }

    if report_type not in allowed_reports.get(role, []):
        return jsonify({
            "error": "You do not have permission to access this report."
        }), 403

    result = generate_pdf_report(report_type)

    if result is None:
        return jsonify({"error": "Report not found."}), 404

    return result


@app.route("/api/change-password", methods=["POST"])
@any_login_required
def change_password():

    data = request.get_json(silent=True) or {}

    current_password = data.get("current_password", "")
    new_password = data.get("new_password", "")
    confirm_password = data.get("confirm_password", "")

    if not current_password or not new_password or not confirm_password:
        return jsonify({
            "error": "Please fill in all password fields."
        }), 400

    if len(new_password) < 8:
        return jsonify({
            "error": "New password must contain at least 8 characters."
        }), 400

    if new_password != confirm_password:
        return jsonify({
            "error": "New passwords do not match."
        }), 400

    if current_password == new_password:
        return jsonify({
            "error": "New password must be different from current password."
        }), 400

    role = session.get("role")
    conn = get_db()

    try:
        if role == "admin":
            account = conn.execute("""
                SELECT id, password
                FROM admins
                WHERE id = ?
            """, (session["admin_id"],)).fetchone()

            table = "admins"
            account_id = session["admin_id"]

        elif role == "employee":
            account = conn.execute("""
                SELECT id, password
                FROM employee_accounts
                WHERE id = ?
            """, (session["employee_account_id"],)).fetchone()

            table = "employee_accounts"
            account_id = session["employee_account_id"]

        else:
            account = conn.execute("""
                SELECT id, password
                FROM manager_accounts
                WHERE id = ?
            """, (session["manager_id"],)).fetchone()

            table = "manager_accounts"
            account_id = session["manager_id"]

        if account is None or not check_password_hash(
            account["password"], current_password
        ):
            return jsonify({
                "error": "Current password is incorrect."
            }), 400

        hashed_password = generate_password_hash(new_password)

        if table == "admins":
            conn.execute("""
                UPDATE admins
                SET password = ?
                WHERE id = ?
            """, (hashed_password, account_id))

        elif table == "employee_accounts":
            conn.execute("""
                UPDATE employee_accounts
                SET password = ?
                WHERE id = ?
            """, (hashed_password, account_id))

        else:
            conn.execute("""
                UPDATE manager_accounts
                SET password = ?
                WHERE id = ?
            """, (hashed_password, account_id))

        conn.commit()

        return jsonify({
            "message": "Password changed successfully."
        })

    finally:
        conn.close()


@app.route("/health")
def health():
    return jsonify({
        "application": "HRM Pro",
        "version": "2026.12.16",
        "status": "running"
    })


if __name__ == "__main__":

    init_db()

    print("\nHRM Pro Updated Build 16-12-2026")
    print(f"Database in use: {DB.resolve()}")
    print("Open in Chrome: http://127.0.0.1:5001/")
    app.run(
        host="127.0.0.1",
        port=5001,
        debug=False,
        use_reloader=False
    )