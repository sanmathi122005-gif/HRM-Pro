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


# ==================================================
# APPLICATION CONFIGURATION
# ==================================================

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


# ==================================================
# PREVENT BROWSER CACHING
# ==================================================

@app.after_request
def prevent_cache(response):
    response.headers["Cache-Control"] = (
        "no-store, no-cache, must-revalidate, max-age=0"
    )
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    response.headers["Vary"] = "Cookie"
    return response


# ==================================================
# DATABASE CONNECTION
# ==================================================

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


# ==================================================
# DATABASE INITIALIZATION
# ==================================================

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

        conn.commit()

    finally:
        conn.close()


# ==================================================
# AUTHENTICATION DECORATORS
# ==================================================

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

        if session.get("role") not in ["admin", "employee"]:
            session.clear()

            if request.path.startswith("/api/"):
                return jsonify({
                    "error": "Please login."
                }), 401

            return redirect(url_for("portal"))

        return view_function(*args, **kwargs)

    return wrapper


# ==================================================
# PORTAL
# ==================================================

@app.route("/")
def portal():

    if session.get("role") == "admin":
        return redirect(url_for("admin_dashboard"))

    if session.get("role") == "employee":
        return redirect(url_for("employee_dashboard"))

    return render_template("portal.html")


# ==================================================
# ADMIN REGISTRATION
# ==================================================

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


# ==================================================
# ADMIN LOGIN
# ==================================================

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


# ==================================================
# EMPLOYEE REGISTRATION
# ==================================================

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


# ==================================================
# EMPLOYEE LOGIN
# ==================================================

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


# ==================================================
# LOGOUT
# ==================================================

@app.route("/logout", methods=["POST"])
@any_login_required
def logout():

    session.clear()

    return redirect(url_for("portal"))


# ==================================================
# ADMIN DASHBOARD
# ==================================================

@app.route("/admin")
@admin_required
def admin_dashboard():

    return render_template("index.html")


# ==================================================
# EMPLOYEE DASHBOARD
# ==================================================

@app.route("/employee")
@employee_required
def employee_dashboard():

    return render_template("employee_dashboard.html")


# ==================================================
# EMPLOYEE MANAGEMENT - ADMIN ONLY
# ==================================================

@app.route("/api/employees", methods=["GET", "POST"])
@admin_required
def employees():

    conn = get_db()

    if request.method == "POST":

        data = request.get_json() or {}

        try:
            name = data.get("name", "").strip()

            if not name:
                return jsonify({"error": "Employee name is required."}), 400

            salary = float(data["basic_salary"])

            if salary < 0:
                return jsonify({"error": "Salary cannot be negative."}), 400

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

        except (KeyError, ValueError, TypeError) as error:
            return jsonify({"error": str(error)}), 400

        finally:
            conn.close()

    try:
        records = conn.execute("""
            SELECT * FROM employees
            ORDER BY id DESC
        """).fetchall()

        return jsonify([dict(row) for row in records])

    finally:
        conn.close()


@app.route(
    "/api/employees/<int:employee_id>",
    methods=["PUT", "DELETE"]
)
@admin_required
def employee_detail(employee_id):

    conn = get_db()

    if request.method == "PUT":

        data = request.get_json() or {}

        try:
            name = data.get("name", "").strip()
            salary = float(data["basic_salary"])

            if not name or salary < 0:
                return jsonify({
                    "error": "Enter a valid name and salary."
                }), 400

            cursor = conn.execute("""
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

            if cursor.rowcount == 0:
                return jsonify({"error": "Employee not found."}), 404

            conn.commit()

            return jsonify({
                "message": "Employee updated successfully."
            })

        except (KeyError, ValueError, TypeError) as error:
            return jsonify({"error": str(error)}), 400

        finally:
            conn.close()

    try:
        cursor = conn.execute(
            "DELETE FROM employees WHERE id = ?",
            (employee_id,)
        )

        if cursor.rowcount == 0:
            return jsonify({"error": "Employee not found."}), 404

        conn.commit()

        return jsonify({
            "message": "Employee deleted successfully."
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


# ==================================================
# ATTENDANCE MANAGEMENT - ADMIN ONLY
# ==================================================

@app.route("/api/attendance", methods=["GET", "POST"])
@admin_required
def attendance():

    conn = get_db()

    if request.method == "POST":

        data = request.get_json() or {}

        try:
            employee_id = int(data["employee_id"])
            attendance_date = data["attendance_date"]
            status = data["status"]

            if status not in ["Present", "Absent", "Late"]:
                return jsonify({"error": "Invalid attendance status."}), 400

            datetime.strptime(attendance_date, "%Y-%m-%d")

            conn.execute("""
                INSERT INTO attendance
                (employee_id, attendance_date, status)
                VALUES (?, ?, ?)
            """, (
                employee_id,
                attendance_date,
                status
            ))

            conn.commit()

            return jsonify({
                "message": "Attendance recorded successfully."
            }), 201

        except sqlite3.IntegrityError:
            return jsonify({
                "error": (
                    "Attendance already exists for this employee "
                    "and date, or employee does not exist."
                )
            }), 400

        except (KeyError, ValueError, TypeError) as error:
            return jsonify({"error": str(error)}), 400

        finally:
            conn.close()

    try:
        records = conn.execute("""
            SELECT
                attendance.*,
                employees.name
            FROM attendance
            JOIN employees
            ON attendance.employee_id = employees.id
            ORDER BY attendance.attendance_date DESC,
                     attendance.id DESC
        """).fetchall()

        return jsonify([dict(row) for row in records])

    finally:
        conn.close()


# ==================================================
# LEAVE MANAGEMENT
# ==================================================

@app.route("/api/leaves", methods=["GET", "POST"])
@any_login_required
def leaves():

    conn = get_db()

    if request.method == "POST":

        data = request.get_json() or {}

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

            if session.get("role") == "employee":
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
            return jsonify({"error": "Invalid employee ID."}), 400

        except (KeyError, ValueError, TypeError) as error:
            return jsonify({"error": str(error)}), 400

        finally:
            conn.close()

    if session.get("role") == "admin":

        try:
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

    try:
        records = conn.execute("""
            SELECT *
            FROM leaves
            WHERE employee_id = ?
            ORDER BY id DESC
        """, (session["employee_id"],)).fetchall()

        return jsonify({
            "leaves": [dict(row) for row in records]
        })

    finally:
        conn.close()


# ==================================================
# ADMIN: APPROVE OR REJECT LEAVE
# ==================================================

@app.route("/api/leaves/<int:leave_id>", methods=["PUT"])
@admin_required
def update_leave(leave_id):

    data = request.get_json() or {}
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
            return jsonify({"error": "Leave request not found."}), 404

        conn.commit()

        return jsonify({
            "message": "Leave status updated successfully."
        })

    finally:
        conn.close()


# ==================================================
# PAYROLL MANAGEMENT - ADMIN ONLY
# ==================================================

@app.route("/api/payroll", methods=["GET", "POST"])
@admin_required
def payroll():

    conn = get_db()

    if request.method == "POST":

        data = request.get_json() or {}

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
                return jsonify({"error": "Employee not found."}), 404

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

        except (KeyError, ValueError, TypeError) as error:
            return jsonify({"error": str(error)}), 400

        finally:
            conn.close()

    try:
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


# ==================================================
# DASHBOARD SUMMARY - ADMIN
# ==================================================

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


# ==================================================
# EMPLOYEE: PERSONAL PROFILE
# ==================================================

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


# ==================================================
# EMPLOYEE: PERSONAL ATTENDANCE
# ==================================================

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


# ==================================================
# EMPLOYEE: PERSONAL PAYROLL
# ==================================================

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


# ==================================================
# INDIVIDUAL PAYSLIP PDF GENERATOR
# ==================================================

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


# ==================================================
# EMPLOYEE: DOWNLOAD OWN PAYSLIP
# ==================================================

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


# ==================================================
# ADMIN: DOWNLOAD ANY EMPLOYEE PAYSLIP
# ==================================================

@app.route("/admin/payslip/<int:payroll_id>")
@admin_required
def admin_payslip(payroll_id):

    result = generate_payslip_pdf(payroll_id)

    if result is None:
        return jsonify({
            "error": "Payslip not found."
        }), 404

    return result


# ==================================================
# PDF REPORT GENERATION
# ==================================================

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


# ==================================================
# ADMIN: DOWNLOAD PDF REPORTS
# ==================================================

@app.route("/reports/<report_type>")
@admin_required
def download_report(report_type):

    result = generate_pdf_report(report_type)

    if result is None:
        return jsonify({"error": "Report not found."}), 404

    return result


# ==================================================
# APPLICATION VERSION / HEALTH CHECK
# ==================================================

@app.route("/health")
def health():
    return jsonify({
        "application": "HRM Pro",
        "version": "2026.12.16",
        "database": str(DB.resolve()),
        "status": "running"
    })


# ==================================================
# APPLICATION START
# ==================================================

if __name__ == "__main__":

    init_db()

    print("\nHRM Pro Updated Build 16-12-2026")
    print(f"Database in use: {DB.resolve()}")
    print("Open in Chrome: http://127.0.0.1:5001/")
    app.run(
        host="127.0.0.1",
        port=5001,
        debug=True,
        use_reloader=False
    )