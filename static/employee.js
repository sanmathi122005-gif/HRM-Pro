const EMP_API = "/api";
const emp$ = id => document.getElementById(id);

// -----------------------------------------------------
// COMMON FUNCTIONS
// -----------------------------------------------------

async function employeeRequest(url, options = {}) {
    const response = await fetch(EMP_API + url, {
        credentials: "same-origin",
        headers: {
            "Content-Type": "application/json",
            ...(options.headers || {})
        },
        ...options
    });

    const data = await response.json().catch(() => ({}));

    if (!response.ok) {
        throw new Error(
            data.error || data.message || "Unable to load information."
        );
    }

    return data;
}

function employeeEscape(value) {
    return String(value ?? "").replace(/[&<>"']/g, char => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;"
    })[char]);
}

function employeeMoney(value) {
    return "₹" + Number(value || 0).toLocaleString("en-IN", {
        maximumFractionDigits: 2
    });
}

function employeeMessage(message, type = "success") {
    const box = emp$("message");
    if (!box) return;

    box.textContent = message;
    box.className = "message " + type;
    box.hidden = false;

    window.clearTimeout(employeeMessage.timer);

    employeeMessage.timer = window.setTimeout(() => {
        box.hidden = true;
        box.textContent = "";
    }, 3500);
}

function employeeEmptyRow(columns, message) {
    return `
        <tr>
            <td colspan="${columns}" class="empty">
                ${employeeEscape(message)}
            </td>
        </tr>
    `;
}

// -----------------------------------------------------
// EMPLOYEE PROFILE
// -----------------------------------------------------

async function loadEmployeeProfile() {
    try {
        const response = await employeeRequest("/employee/me");
        const employee = response.employee;

        if (!employee) {
            throw new Error("Employee profile not found.");
        }

        const fields = {
            welcomeName: employee.name,
            employeeId: "EMP-" + employee.id,
            employeeName: employee.name,
            employeeEmail: employee.email,
            employeePhone: employee.phone,
            employeeDepartment: employee.department,
            employeeDesignation: employee.designation,
            employeeJoiningDate: employee.joining_date,
            employeeSalary: employeeMoney(employee.basic_salary)
        };

        Object.entries(fields).forEach(([id, value]) => {
            const element = emp$(id);

            if (element) {
                element.textContent = value || "-";
            }
        });

    } catch (error) {
        console.error("Profile loading error:", error);
        employeeMessage(error.message, "error");
    }
}

// -----------------------------------------------------
// EMPLOYEE ATTENDANCE
// -----------------------------------------------------

async function loadEmployeeAttendance() {
    try {
        const response = await employeeRequest("/employee/attendance");
        const records = response.attendance || [];
        const table = emp$("employeeAttendanceTable");

        if (!table) return;

        if (emp$("attendanceCount")) {
            emp$("attendanceCount").textContent = records.length;
        }

        if (!records.length) {
            table.innerHTML = employeeEmptyRow(
                3,
                "No attendance records found."
            );
            return;
        }

        table.innerHTML = records.map(record => {
            const statusClass = String(record.status || "")
                .toLowerCase().replace(/\s+/g, "-");

            return `
                <tr>
                    <td>${employeeEscape(record.attendance_date)}</td>
                    <td>
                        <span class="status status-${statusClass}">
                            ${employeeEscape(record.status)}
                        </span>
                    </td>
                    <td>-</td>
                </tr>
            `;
        }).join("");

    } catch (error) {
        console.error("Attendance loading error:", error);
        employeeMessage(error.message, "error");
    }
}

// -----------------------------------------------------
// EMPLOYEE LEAVE HISTORY
// -----------------------------------------------------

async function loadEmployeeLeaves() {
    try {
        // The existing Flask app uses /api/leaves for employees too.
        const response = await employeeRequest("/leaves");
        const records = Array.isArray(response) ? response : (response.leaves || []);
        const table = emp$("employeeLeaveTable");

        if (!table) return;

        if (emp$("leaveCount")) {
            emp$("leaveCount").textContent = records.length;
        }

        if (!records.length) {
            table.innerHTML = employeeEmptyRow(
                6,
                "No leave requests found."
            );
            return;
        }

        table.innerHTML = records.map(leave => {
            const statusClass = String(leave.status || "")
                .toLowerCase();

            return `
                <tr>
                    <td>${employeeEscape(leave.leave_type)}</td>
                    <td>${employeeEscape(leave.from_date)}</td>
                    <td>${employeeEscape(leave.to_date)}</td>
                    <td>${employeeEscape(leave.reason || "-")}</td>
                                        <td>
                        <span class="status status-${statusClass}">
                            ${employeeEscape(leave.status)}
                        </span>
                    </td>
                    <td>
                        ${
                            leave.status === "Pending"
                            ? `<button type="button"
                                  class="btn btn-danger"
                                  onclick="cancelEmployeeLeave(${Number(leave.id)})">
                                  Cancel
                               </button>`
                            : "-"
                        }
                    </td>
                </tr>
            `;
        }).join("");

    } catch (error) {
        console.error("Leave loading error:", error);
        employeeMessage(error.message, "error");
    }
}

// -----------------------------------------------------
// APPLY FOR LEAVE
// -----------------------------------------------------

async function submitEmployeeLeave(event) {
    event.preventDefault();

    const fromDate = emp$("leaveFrom").value;
    const toDate = emp$("leaveTo").value;

    if (toDate < fromDate) {
        employeeMessage(
            "To Date cannot be earlier than From Date.",
            "error"
        );
        return;
    }

    const data = {
        leave_type: emp$("leaveType").value,
        from_date: fromDate,
        to_date: toDate,
        reason: emp$("leaveReason").value.trim()
    };

    try {
        // Flask identifies the employee from the logged-in session.
        await employeeRequest("/leaves", {
            method: "POST",
            body: JSON.stringify(data)
        });

        employeeMessage("Leave request submitted successfully.");

        emp$("employeeLeaveForm").reset();

        await loadEmployeeLeaves();

    } catch (error) {
        employeeMessage(error.message, "error");
    }
}


// -----------------------------------------------------
// CANCEL EMPLOYEE LEAVE
// -----------------------------------------------------

async function cancelEmployeeLeave(leaveId) {

    const confirmed = confirm(
        "Are you sure you want to cancel this leave request?"
    );

    if (!confirmed) return;

    try {
        const response = await employeeRequest(
            `/leaves/${leaveId}`,
            {
                method: "DELETE"
            }
        );

        employeeMessage(
            response.message || "Leave request cancelled successfully."
        );

        await loadEmployeeLeaves();

    } catch (error) {
        employeeMessage(error.message, "error");
    }
}

// -----------------------------------------------------
// EMPLOYEE PAYROLL
// -----------------------------------------------------

async function loadEmployeePayroll() {
    try {
        const response = await employeeRequest("/employee/payroll");
        const records = response.payroll || [];
        const table = emp$("employeePayrollTable");

        if (!table) return;

        if (emp$("payrollCount")) {
            emp$("payrollCount").textContent = records.length;
        }

        if (!records.length) {
            table.innerHTML = employeeEmptyRow(
                6,
                "No payroll records found."
            );
            return;
        }

        table.innerHTML = records.map(payroll => `
            <tr>
                <td>${employeeEscape(payroll.pay_month)}</td>
                <td>${employeeMoney(payroll.basic_salary)}</td>
                <td>${employeeMoney(payroll.allowance)}</td>
                <td>${employeeMoney(payroll.deduction)}</td>
                <td><strong>${employeeMoney(payroll.net_salary)}</strong></td>
                <td>
                    <a class="payslip-btn"
                       href="/employee/payslip/${Number(payroll.id)}">
                        Download PDF
                    </a>
                </td>
            </tr>
        `).join("");

    } catch (error) {
        console.error("Payroll loading error:", error);
        employeeMessage(error.message, "error");
    }
}




// -----------------------------------------------------
// CHANGE EMPLOYEE PASSWORD
// -----------------------------------------------------

async function changeEmployeePassword(event) {
    event.preventDefault();

    const currentPassword = emp$("currentPassword").value;
    const newPassword = emp$("newPassword").value;
    const confirmPassword = emp$("confirmPassword").value;

    if (newPassword.length < 8) {
        employeeMessage(
            "New password must contain at least 8 characters.",
            "error"
        );
        return;
    }

    if (newPassword !== confirmPassword) {
        employeeMessage(
            "New password and confirm password do not match.",
            "error"
        );
        return;
    }

    try {
        const response = await employeeRequest("/change-password", {
            method: "POST",
            body: JSON.stringify({
                current_password: currentPassword,
                new_password: newPassword,
                confirm_password: confirmPassword
            })
        });

        employeeMessage(
            response.message || "Password changed successfully."
        );

        emp$("changePasswordForm").reset();

    } catch (error) {
        employeeMessage(error.message, "error");
    }
}



// -----------------------------------------------------
// LOAD ALL EMPLOYEE INFORMATION
// -----------------------------------------------------

async function loadEmployeeDashboard() {
    await Promise.all([
        loadEmployeeProfile(),
        loadEmployeeAttendance(),
        loadEmployeeLeaves(),
        loadEmployeePayroll()
    ]);
}

// -----------------------------------------------------
// EVENT LISTENERS
// -----------------------------------------------------

document.addEventListener("DOMContentLoaded", () => {
    emp$("employeeLeaveForm")?.addEventListener(
        "submit",
        submitEmployeeLeave
    );

    emp$("changePasswordForm")?.addEventListener(
        "submit",
        changeEmployeePassword
    );

    loadEmployeeDashboard();
});