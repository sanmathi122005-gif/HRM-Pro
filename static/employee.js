
"use strict";

// =============================================
// HRM PRO - EMPLOYEE DASHBOARD JAVASCRIPT
// =============================================

const API = "/api";

let employeeProfile = {};
let attendanceRecords = [];
let leaveRecords = [];
let payrollRecords = [];

const $ = (id) => document.getElementById(id);


// =============================================
// COMMON HELPERS
// =============================================

function escapeHTML(value) {
    return String(value ?? "").replace(/[&<>"']/g, char => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#039;"
    })[char]);
}

function formatCurrency(value) {
    return "₹" + Number(value || 0).toLocaleString("en-IN", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2
    });
}

function formatDate(value) {
    if (!value) return "-";
    return escapeHTML(String(value).split("T")[0]);
}

function getValue(object, keys, fallback = "") {
    for (const key of keys) {
        if (
            object &&
            object[key] !== undefined &&
            object[key] !== null
        ) {
            return object[key];
        }
    }

    return fallback;
}

function getArray(data, keys = []) {
    if (Array.isArray(data)) return data;

    for (const key of keys) {
        if (Array.isArray(data?.[key])) return data[key];
    }

    return [];
}

function getStatusClass(status) {
    const value = String(status || "").toLowerCase();

    if (value === "present" || value === "approved") {
        return "status status-present";
    }

    if (value === "absent" || value === "rejected") {
        return "status status-absent";
    }

    if (value === "late" || value === "pending") {
        return "status status-pending";
    }

    return "status";
}

function showMessage(message, type = "success") {
    const box = $("message");

    if (!box) {
        alert(message);
        return;
    }

    box.textContent = message;
    box.className = `message ${type}`;
    box.classList.remove("hidden");

    setTimeout(() => {
        box.classList.add("hidden");
    }, 5000);
}

async function apiRequest(url, options = {}) {
    const response = await fetch(API + url, {
        ...options,
        headers: {
            "Content-Type": "application/json",
            ...(options.headers || {})
        }
    });

    const data = await response.json().catch(() => ({}));

    if (response.status === 401 || response.status === 403) {
        throw new Error(data.message || "Please log in again.");
    }

    if (!response.ok) {
        throw new Error(data.message || data.error || "Request failed.");
    }

    return data;
}


// =============================================
// NAVIGATION
// =============================================

function showEmployeeSection(sectionId) {
    document.querySelectorAll(".page-section").forEach(section => {
        section.classList.remove("active-section");
    });

    document.querySelectorAll(".nav-link").forEach(button => {
        button.classList.remove("active");
    });

    const section = $(sectionId);

    if (!section) return;

    section.classList.add("active-section");

    const navButton = document.querySelector(
        `.nav-link[data-section="${sectionId}"]`
    );

    if (navButton) {
        navButton.classList.add("active");
    }

    const titles = {
        dashboard: "My Dashboard",
        profile: "My Profile",
        attendance: "My Attendance",
        leaves: "My Leave Requests",
        payroll: "My Payroll"
    };

    if ($("pageTitle")) {
        $("pageTitle").textContent = titles[sectionId] || "Employee Dashboard";
    }
}

document.querySelectorAll(".nav-link").forEach(button => {
    button.addEventListener("click", () => {
        showEmployeeSection(button.dataset.section);
    });
});

document.querySelectorAll("[data-go]").forEach(button => {
    button.addEventListener("click", () => {
        showEmployeeSection(button.dataset.go);
    });
});


// =============================================
// EMPLOYEE PROFILE
// =============================================

async function loadEmployeeProfile() {
    const data = await apiRequest("/employee/me");

    employeeProfile = data.employee || data;

    renderEmployeeProfile();
}

function renderEmployeeProfile() {
    const employee = employeeProfile;

    const name = getValue(employee, ["name", "employee_name"], "Employee");
    const employeeId = getValue(employee, ["employee_id", "id"], "-");

    const profileFields = {
        employeeName: name,
        employeeId: employeeId,
        employeeEmail: getValue(employee, ["email"], "-"),
        employeePhone: getValue(employee, ["phone", "phone_number"], "-"),
        employeeDepartment: getValue(employee, ["department"], "-"),
        employeeDesignation: getValue(employee, ["designation"], "-"),
        employeeJoiningDate: getValue(employee, ["joining_date"], "-"),
        employeeSalary: formatCurrency(
            getValue(employee, ["basic_salary", "salary"], 0)
        )
    };

    Object.entries(profileFields).forEach(([id, value]) => {
        const element = $(id);

        if (element) {
            element.textContent = value;
        }
    });

    if ($("welcomeName")) {
        $("welcomeName").textContent = name;
    }

    if ($("profileName")) {
        $("profileName").textContent = name;
    }

    if ($("profileAvatar")) {
        $("profileAvatar").textContent = name.charAt(0).toUpperCase();
    }
}


// =============================================
// ATTENDANCE
// =============================================

async function loadEmployeeAttendance() {
    const data = await apiRequest("/employee/attendance");

    attendanceRecords = getArray(
        data,
        ["attendance", "records", "data"]
    );

    renderEmployeeAttendance();
}

function renderEmployeeAttendance() {
    const table = $("employeeAttendanceTable");

    if (!table) return;

    if (!attendanceRecords.length) {
        table.innerHTML = `
            <tr><td colspan="3">No attendance records available.</td></tr>
        `;
        return;
    }

    table.innerHTML = attendanceRecords.map(record => {
        const date = getValue(
            record,
            ["attendance_date", "date"]
        );

        const status = getValue(record, ["status"], "Unknown");

        return `
            <tr>
                <td>${formatDate(date)}</td>
                <td>
                    <span class="${getStatusClass(status)}">
                        ${escapeHTML(status)}
                    </span>
                </td>
                <td>${escapeHTML(getValue(record, ["remarks"], "-"))}</td>
            </tr>
        `;
    }).join("");

    if ($("attendanceCount")) {
        $("attendanceCount").textContent = attendanceRecords.length;
    }

    const present = attendanceRecords.filter(record =>
        String(getValue(record, ["status"], "")).toLowerCase() === "present"
    ).length;

    if ($("myPresentCount")) {
        $("myPresentCount").textContent = present;
    }
}


// =============================================
// LEAVE MANAGEMENT
// =============================================

async function loadEmployeeLeaves() {
    const data = await apiRequest("/leaves");

    leaveRecords = getArray(
        data,
        ["leaves", "requests", "data"]
    );

    renderEmployeeLeaves();
}

function renderEmployeeLeaves() {
    const table = $("employeeLeaveTable");

    if (!table) return;

    if (!leaveRecords.length) {
        table.innerHTML = `
            <tr><td colspan="5">You have not submitted any leave requests.</td></tr>
        `;
        return;
    }

    table.innerHTML = leaveRecords.map(leave => {
        const status = getValue(leave, ["status"], "Pending");

        return `
            <tr>
                <td>${escapeHTML(getValue(leave, ["leave_type", "type"], "-"))}</td>
                <td>${formatDate(getValue(leave, ["from_date", "start_date"]))}</td>
                <td>${formatDate(getValue(leave, ["to_date", "end_date"]))}</td>
                <td>${escapeHTML(getValue(leave, ["reason"], "-"))}</td>
                <td>
                    <span class="${getStatusClass(status)}">
                        ${escapeHTML(status)}
                    </span>
                </td>
            </tr>
        `;
    }).join("");

    if ($("leaveCount")) {
        $("leaveCount").textContent = leaveRecords.length;
    }

    const pending = leaveRecords.filter(leave =>
        String(getValue(leave, ["status"], "")).toLowerCase() === "pending"
    ).length;

    if ($("pendingLeaveCount")) {
        $("pendingLeaveCount").textContent = pending;
    }
}

$("employeeLeaveForm")?.addEventListener("submit", async event => {
    event.preventDefault();

    const fromDate = $("leaveFrom")?.value;
    const toDate = $("leaveTo")?.value;

    if (!fromDate || !toDate) {
        showMessage("Please select both leave dates.", "error");
        return;
    }

    if (toDate < fromDate) {
        showMessage("To date cannot be earlier than from date.", "error");
        return;
    }

    const payload = {
        leave_type: $("leaveType")?.value,
        from_date: fromDate,
        to_date: toDate,
        reason: $("leaveReason")?.value.trim() || ""
    };

    try {
        const result = await apiRequest("/leaves", {
            method: "POST",
            body: JSON.stringify(payload)
        });

        showMessage(result.message || "Leave request submitted successfully.");

        $("employeeLeaveForm").reset();

        await loadEmployeeLeaves();

    } catch (error) {
        showMessage(error.message, "error");
    }
});


// =============================================
// EMPLOYEE PAYROLL
// =============================================

async function loadEmployeePayroll() {
    const data = await apiRequest("/employee/payroll");

    payrollRecords = getArray(
        data,
        ["payroll", "records", "data"]
    );

    renderEmployeePayroll();
}

function renderEmployeePayroll() {
    const table = $("employeePayrollTable");

    if (!table) return;

    if (!payrollRecords.length) {
        table.innerHTML = `
            <tr><td colspan="6">No payroll records available.</td></tr>
        `;
        return;
    }

    table.innerHTML = payrollRecords.map(record => {
        const payrollId = getValue(record, ["id", "payroll_id"]);

        const payslipUrl = `/employee/payslip/${encodeURIComponent(payrollId)}`;

        return `
            <tr>
                <td>${escapeHTML(getValue(record, ["pay_month", "month"], "-"))}</td>
                <td>${formatCurrency(getValue(record, ["basic_salary"], 0))}</td>
                <td>${formatCurrency(getValue(record, ["allowance"], 0))}</td>
                <td>${formatCurrency(getValue(record, ["deduction"], 0))}</td>
                <td><strong>${formatCurrency(getValue(record, ["net_salary"], 0))}</strong></td>
                <td>
                    <a class="primary-btn"
                       href="${payslipUrl}"
                       target="_blank"
                       rel="noopener">
                       Download Payslip
                    </a>
                </td>
            </tr>
        `;
    }).join("");

    if ($("payrollCount")) {
        $("payrollCount").textContent = payrollRecords.length;
    }
}


// =============================================
// EMPLOYEE DASHBOARD SUMMARY
// =============================================

function updateEmployeeDashboard() {
    if ($("dashboardEmployeeName")) {
        $("dashboardEmployeeName").textContent =
            getValue(employeeProfile, ["name", "employee_name"], "Employee");
    }

    if ($("dashboardDepartment")) {
        $("dashboardDepartment").textContent =
            getValue(employeeProfile, ["department"], "-");
    }

    if ($("dashboardDesignation")) {
        $("dashboardDesignation").textContent =
            getValue(employeeProfile, ["designation"], "-");
    }

    if ($("dashboardSalary")) {
        $("dashboardSalary").textContent = formatCurrency(
            getValue(employeeProfile, ["basic_salary", "salary"], 0)
        );
    }

    if ($("dashboardAttendance")) {
        $("dashboardAttendance").textContent = attendanceRecords.length;
    }

    if ($("dashboardLeaves")) {
        $("dashboardLeaves").textContent = leaveRecords.length;
    }

    if ($("dashboardPayroll")) {
        $("dashboardPayroll").textContent = payrollRecords.length;
    }
}


// =============================================
// LOAD ALL EMPLOYEE DATA
// =============================================

async function initializeEmployeeDashboard() {
    try {
        await loadEmployeeProfile();

        const results = await Promise.allSettled([
            loadEmployeeAttendance(),
            loadEmployeeLeaves(),
            loadEmployeePayroll()
        ]);

        results.forEach(result => {
            if (result.status === "rejected") {
                console.error("Employee module error:", result.reason);
            }
        });

        updateEmployeeDashboard();

        showEmployeeSection("dashboard");

    } catch (error) {
        console.error("Employee dashboard error:", error);
        showMessage(error.message, "error");
    }
}

initializeEmployeeDashboard();