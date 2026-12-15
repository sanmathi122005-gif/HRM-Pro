
from flask import Flask, render_template, request, jsonify
import sqlite3
from pathlib import Path

app = Flask(__name__)

DB = Path(__file__).with_name("database.db")


def get_db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = get_db()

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

    conn.commit()
    conn.close()


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/api/employees", methods=["GET", "POST"])
def employees():
    conn = get_db()

    if request.method == "POST":
        data = request.get_json()

        conn.execute("""
            INSERT INTO employees
            (name, email, phone, department, designation, basic_salary, joining_date)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            data["name"],
            data.get("email"),
            data.get("phone"),
            data.get("department"),
            data.get("designation"),
            data["basic_salary"],
            data.get("joining_date")
        ))

        conn.commit()
        conn.close()
        return jsonify({"message": "Employee added successfully"})

    records = conn.execute(
        "SELECT * FROM employees ORDER BY id DESC"
    ).fetchall()

    conn.close()
    return jsonify([dict(row) for row in records])


@app.route("/api/employees/<int:employee_id>", methods=["PUT", "DELETE"])
def employee_detail(employee_id):
    conn = get_db()

    if request.method == "PUT":
        data = request.get_json()

        conn.execute("""
            UPDATE employees
            SET name=?, email=?, phone=?, department=?,
                designation=?, basic_salary=?, joining_date=?
            WHERE id=?
        """, (
            data["name"],
            data.get("email"),
            data.get("phone"),
            data.get("department"),
            data.get("designation"),
            data["basic_salary"],
            data.get("joining_date"),
            employee_id
        ))

        conn.commit()
        conn.close()
        return jsonify({"message": "Employee updated successfully"})

    try:
        conn.execute("DELETE FROM employees WHERE id=?", (employee_id,))
        conn.commit()
        conn.close()
        return jsonify({"message": "Employee deleted successfully"})
    except sqlite3.IntegrityError:
        conn.close()
        return jsonify({"error": "Employee has related records"}), 400


@app.route("/api/attendance", methods=["GET", "POST"])
def attendance():
    conn = get_db()

    if request.method == "POST":
        data = request.get_json()

        try:
            conn.execute("""
                INSERT INTO attendance
                (employee_id, attendance_date, status)
                VALUES (?, ?, ?)
            """, (
                data["employee_id"],
                data["attendance_date"],
                data["status"]
            ))
            conn.commit()
            message = "Attendance recorded successfully"
            status_code = 200
        except sqlite3.IntegrityError:
            message = "Attendance already recorded for this date"
            status_code = 400

        conn.close()
        return jsonify({"message": message}), status_code

    records = conn.execute("""
        SELECT attendance.*, employees.name
        FROM attendance
        JOIN employees ON attendance.employee_id = employees.id
        ORDER BY attendance.id DESC
    """).fetchall()

    conn.close()
    return jsonify([dict(row) for row in records])


@app.route("/api/leaves", methods=["GET", "POST"])
def leaves():
    conn = get_db()

    if request.method == "POST":
        data = request.get_json()

        conn.execute("""
            INSERT INTO leaves
            (employee_id, leave_type, from_date, to_date, reason)
            VALUES (?, ?, ?, ?, ?)
        """, (
            data["employee_id"],
            data["leave_type"],
            data["from_date"],
            data["to_date"],
            data.get("reason")
        ))

        conn.commit()
        conn.close()
        return jsonify({"message": "Leave request submitted"})

    records = conn.execute("""
        SELECT leaves.*, employees.name
        FROM leaves
        JOIN employees ON leaves.employee_id = employees.id
        ORDER BY leaves.id DESC
    """).fetchall()

    conn.close()
    return jsonify([dict(row) for row in records])


@app.route("/api/leaves/<int:leave_id>", methods=["PUT"])
def update_leave(leave_id):
    data = request.get_json()
    status = data.get("status")

    if status not in ["Approved", "Rejected"]:
        return jsonify({"error": "Invalid leave status"}), 400

    conn = get_db()
    conn.execute(
        "UPDATE leaves SET status=? WHERE id=?",
        (status, leave_id)
    )
    conn.commit()
    conn.close()

    return jsonify({"message": "Leave status updated"})


@app.route("/api/payroll", methods=["GET", "POST"])
def payroll():
    conn = get_db()

    if request.method == "POST":
        data = request.get_json()

        employee = conn.execute(
            "SELECT basic_salary FROM employees WHERE id=?",
            (data["employee_id"],)
        ).fetchone()

        if employee is None:
            conn.close()
            return jsonify({"error": "Employee not found"}), 404

        basic = float(employee["basic_salary"])
        allowance = float(data.get("allowance", 0))
        deduction = float(data.get("deduction", 0))
        net = basic + allowance - deduction

        try:
            conn.execute("""
                INSERT INTO payroll
                (employee_id, pay_month, basic_salary, allowance,
                 deduction, net_salary, generated_date)
                VALUES (?, ?, ?, ?, ?, ?, DATE('now'))
            """, (
                data["employee_id"],
                data["pay_month"],
                basic,
                allowance,
                deduction,
                net
            ))
            conn.commit()
            message = "Payroll generated successfully"
            status_code = 200
        except sqlite3.IntegrityError:
            message = "Payroll already generated for this employee and month"
            status_code = 400

        conn.close()
        return jsonify({"message": message}), status_code

    records = conn.execute("""
        SELECT payroll.*, employees.name
        FROM payroll
        JOIN employees ON payroll.employee_id = employees.id
        ORDER BY payroll.id DESC
    """).fetchall()

    conn.close()
    return jsonify([dict(row) for row in records])


@app.route("/api/dashboard")
def dashboard():
    conn = get_db()

    employee_count = conn.execute(
        "SELECT COUNT(*) FROM employees"
    ).fetchone()[0]

    present_count = conn.execute("""
        SELECT COUNT(*) FROM attendance
        WHERE attendance_date = DATE('now') AND status = 'Present'
    """).fetchone()[0]

    pending_count = conn.execute("""
        SELECT COUNT(*) FROM leaves WHERE status = 'Pending'
    """).fetchone()[0]

    payroll_total = conn.execute("""
        SELECT COALESCE(SUM(net_salary), 0)
        FROM payroll
        WHERE pay_month = strftime('%Y-%m', 'now')
    """).fetchone()[0]

    conn.close()

    return jsonify({
        "employees": employee_count,
        "present": present_count,
        "pending_leaves": pending_count,
        "payroll_total": payroll_total
    })


if __name__ == "__main__":
    init_db()
    app.run(debug=True, port=5001)