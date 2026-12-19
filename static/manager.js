// =====================================================
// HRM PRO - MANAGER DASHBOARD
// HR Manager and Payroll Manager
// =====================================================

const API = "/api";
const $ = id => document.getElementById(id);

let employees = [];
let attendanceRecords = [];
let leaveRecords = [];
let payrollRecords = [];


// =====================================================
// COMMON FUNCTIONS
// =====================================================

async function managerRequest(url, options = {}) {
    const response = await fetch(url, {
        credentials: "same-origin",
        ...options,
        headers: {
            "Content-Type": "application/json",
            ...(options.headers || {})
        }
    });

    const data = await response.json().catch(() => ({}));

    if (!response.ok) {
        throw new Error(data.error || data.message || "Request failed.");
    }

    return data;
}

function showManagerMessage(message, type = "success") {
    const box = $("managerMessage");

    if (!box) return;

    box.textContent = message;
    box.className = "toast message " + type;

    setTimeout(() => {
        box.textContent = "";
        box.className = "toast";
    }, 4000);
}

function escapeHTML(value) {
    return String(value ?? "").replace(/[&<>"']/g, character => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;"
    })[character]);
}

function money(value) {
    return "₹" + Number(value || 0).toLocaleString("en-IN", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2
    });
}

function getRows(data) {
    if (Array.isArray(data)) return data;

    if (Array.isArray(data.records)) return data.records;
    if (Array.isArray(data.employees)) return data.employees;
    if (Array.isArray(data.attendance)) return data.attendance;
    if (Array.isArray(data.leaves)) return data.leaves;
    if (Array.isArray(data.payroll)) return data.payroll;

    return [];
}


// =====================================================
// PAGE NAVIGATION
// =====================================================

document.addEventListener("DOMContentLoaded", () => {

    document.querySelectorAll(".nav-link[data-section]").forEach(link => {

        link.addEventListener("click", event => {
            event.preventDefault();

            const sectionId = link.dataset.section;
            openManagerSection(sectionId);
        });

    });

    $("changePasswordForm")?.addEventListener(
        "submit",
        changeManagerPassword
    );

    $("managerEmployeeForm")?.addEventListener(
        "submit",
        saveManagerEmployee
    );

    $("managerEmployeeClear")?.addEventListener(
        "click",
        clearEmployeeForm
    );

    $("managerAttendanceForm")?.addEventListener(
        "submit",
        saveManagerAttendance
    );

    $("managerPayrollForm")?.addEventListener(
        "submit",
        saveManagerPayroll
    );

    $("managerPayrollClear")?.addEventListener(
        "click",
        clearPayrollForm
    );

    const today = new Date().toISOString().split("T")[0];

    if ($("mAttendanceDate")) {
        $("mAttendanceDate").value = today;
    }

    openManagerSection("dashboard");

});


function openManagerSection(sectionId) {

    const target = $(sectionId);

    if (!target) return;

    document.querySelectorAll(".page-section").forEach(section => {
        section.classList.remove("active-section");
    });

    target.classList.add("active-section");

    document.querySelectorAll(".nav-link").forEach(link => {
        link.classList.toggle(
            "active",
            link.dataset.section === sectionId
        );
    });

    const headings = {
        dashboard: "Dashboard",
        employees: "Employee Management",
        attendance: "Attendance Management",
        leaves: "Leave Management",
        payroll: "Payroll Management",
        reports: "Reports",
        changePassword: "Change Password"
    };

    if ($("managerPageTitle")) {
        $("managerPageTitle").textContent = headings[sectionId] || "Dashboard";
    }

    if (sectionId === "employees") {
        loadEmployees();
    }

    if (sectionId === "attendance") {
        loadEmployees();
        loadAttendance();
    }

    if (sectionId === "leaves") {
        loadLeaves();
    }

    if (sectionId === "payroll") {
        loadEmployees();
        loadPayroll();
    }
}


// =====================================================
// EMPLOYEE MANAGEMENT - HR MANAGER
// =====================================================

async function loadEmployees() {

    if (!$("managerEmployeeTable") && !$("mAttendanceEmployee") && !$("mPayrollEmployee")) {
        return;
    }

    try {

        const data = await managerRequest(API + "/employees");
        employees = getRows(data);

        renderEmployeeTable();
        populateEmployeeDropdowns();

    } catch (error) {
        showManagerMessage(error.message, "error");
    }
}


function renderEmployeeTable() {

    const tbody = $("managerEmployeeTable")?.querySelector("tbody");

    if (!tbody) return;

    if (!employees.length) {
        tbody.innerHTML = `
            <tr><td colspan="7">No employee records found.</td></tr>
        `;
        return;
    }

    tbody.innerHTML = employees.map(employee => `
        <tr>
            <td>${escapeHTML(employee.id)}</td>
            <td>${escapeHTML(employee.name)}</td>
            <td>${escapeHTML(employee.email)}</td>
            <td>${escapeHTML(employee.department)}</td>
            <td>${escapeHTML(employee.designation)}</td>
            <td>${money(employee.basic_salary)}</td>
            <td>
                <button type="button"
                    class="secondary-btn"
                    onclick="editManagerEmployee(${Number(employee.id)})">
                    Edit
                </button>
            </td>
        </tr>
    `).join("");
}


function populateEmployeeDropdowns() {

    const dropdownIds = [
        "mAttendanceEmployee",
        "mPayrollEmployee"
    ];

    dropdownIds.forEach(id => {

        const dropdown = $(id);

        if (!dropdown) return;

        const previousValue = dropdown.value;

        dropdown.innerHTML = `
            <option value="">Select Employee</option>
        `;

        employees.forEach(employee => {

            const option = document.createElement("option");

            option.value = employee.id;
            option.textContent =
                `${employee.name} (${employee.department || "N/A"})`;

            dropdown.appendChild(option);

        });

        if (previousValue) {
            dropdown.value = previousValue;
        }

    });
}


async function saveManagerEmployee(event) {

    event.preventDefault();

    const id = $("managerEmployeeId").value;

    const payload = {
        name: $("mEmpName").value.trim(),
        email: $("mEmpEmail").value.trim(),
        phone: $("mEmpPhone").value.trim(),
        department: $("mEmpDepartment").value.trim(),
        designation: $("mEmpDesignation").value.trim(),
        basic_salary: Number($("mEmpSalary").value),
        joining_date: $("mEmpJoining").value
    };

    try {

        const url = id
            ? `${API}/employees/${id}`
            : `${API}/employees`;

        const method = id ? "PUT" : "POST";

        const result = await managerRequest(url, {
            method,
            body: JSON.stringify(payload)
        });

        showManagerMessage(result.message || "Employee saved successfully.");

        clearEmployeeForm();
        await loadEmployees();

    } catch (error) {
        showManagerMessage(error.message, "error");
    }
}


function editManagerEmployee(id) {

    const employee = employees.find(item => Number(item.id) === Number(id));

    if (!employee) return;

    $("managerEmployeeId").value = employee.id;
    $("mEmpName").value = employee.name || "";
    $("mEmpEmail").value = employee.email || "";
    $("mEmpPhone").value = employee.phone || "";
    $("mEmpDepartment").value = employee.department || "";
    $("mEmpDesignation").value = employee.designation || "";
    $("mEmpSalary").value = employee.basic_salary || "";
    $("mEmpJoining").value = employee.joining_date || "";

    $("managerEmployeeForm").scrollIntoView({
        behavior: "smooth",
        block: "start"
    });
}


function clearEmployeeForm() {

    $("managerEmployeeForm")?.reset();

    if ($("managerEmployeeId")) {
        $("managerEmployeeId").value = "";
    }
}


// =====================================================
// ATTENDANCE MANAGEMENT - HR MANAGER
// =====================================================

async function loadAttendance() {

    if (!$("managerAttendanceTable")) return;

    try {

        const data = await managerRequest(API + "/attendance");
        attendanceRecords = getRows(data);

        renderAttendance();

    } catch (error) {
        showManagerMessage(error.message, "error");
    }
}


function renderAttendance() {

    const tbody = $("managerAttendanceTable")?.querySelector("tbody");

    if (!tbody) return;

    if (!attendanceRecords.length) {
        tbody.innerHTML = `
            <tr><td colspan="3">No attendance records found.</td></tr>
        `;
        return;
    }

    tbody.innerHTML = attendanceRecords.map(record => `
        <tr>
            <td>${escapeHTML(record.name || record.employee_name || record.employee_id)}</td>
            <td>${escapeHTML(record.attendance_date)}</td>
            <td>${escapeHTML(record.status)}</td>
        </tr>
    `).join("");
}


async function saveManagerAttendance(event) {

    event.preventDefault();

    const payload = {
        employee_id: $("mAttendanceEmployee").value,
        attendance_date: $("mAttendanceDate").value,
        status: $("mAttendanceStatus").value
    };

    try {

        const result = await managerRequest(API + "/attendance", {
            method: "POST",
            body: JSON.stringify(payload)
        });

        showManagerMessage(result.message || "Attendance saved successfully.");

        $("managerAttendanceForm").reset();

        $("mAttendanceDate").value =
            new Date().toISOString().split("T")[0];

        await loadAttendance();

    } catch (error) {
        showManagerMessage(error.message, "error");
    }
}


// =====================================================
// LEAVE MANAGEMENT - HR MANAGER
// =====================================================

async function loadLeaves() {

    if (!$("managerLeaveTable")) return;

    try {

        const data = await managerRequest(API + "/leaves");
        leaveRecords = getRows(data);

        renderLeaves();

    } catch (error) {
        showManagerMessage(error.message, "error");
    }
}


function renderLeaves() {

    const tbody = $("managerLeaveTable")?.querySelector("tbody");

    if (!tbody) return;

    if (!leaveRecords.length) {
        tbody.innerHTML = `
            <tr><td colspan="7">No leave requests found.</td></tr>
        `;
        return;
    }

    tbody.innerHTML = leaveRecords.map(leave => {

        const status = String(leave.status || "Pending");

        const actionButtons = status.toLowerCase() === "pending"
            ? `
                <button type="button"
                    class="primary-btn"
                    onclick="updateLeaveStatus(${Number(leave.id)}, 'Approved')">
                    Approve
                </button>

                <button type="button"
                    class="secondary-btn"
                    onclick="updateLeaveStatus(${Number(leave.id)}, 'Rejected')">
                    Reject
                </button>
            `
            : escapeHTML(status);

        return `
            <tr>
                <td>${escapeHTML(leave.name || leave.employee_name || leave.employee_id)}</td>
                <td>${escapeHTML(leave.leave_type)}</td>
                <td>${escapeHTML(leave.from_date)}</td>
                <td>${escapeHTML(leave.to_date)}</td>
                <td>${escapeHTML(leave.reason)}</td>
                <td>${escapeHTML(status)}</td>
                <td>${actionButtons}</td>
            </tr>
        `;

    }).join("");
}


async function updateLeaveStatus(id, status) {

    if (!confirm(`Are you sure you want to ${status.toLowerCase()} this leave request?`)) {
        return;
    }

    try {

        const result = await managerRequest(`${API}/leaves/${id}`, {
            method: "PUT",
            body: JSON.stringify({ status })
        });

        showManagerMessage(result.message || `Leave ${status.toLowerCase()} successfully.`);

        await loadLeaves();

    } catch (error) {
        showManagerMessage(error.message, "error");
    }
}


// =====================================================
// PAYROLL MANAGEMENT - PAYROLL MANAGER
// =====================================================

async function loadPayroll() {

    if (!$("managerPayrollTable")) return;

    try {

        const data = await managerRequest(API + "/payroll");
        payrollRecords = getRows(data);

        renderPayroll();

    } catch (error) {
        showManagerMessage(error.message, "error");
    }
}


function renderPayroll() {

    const tbody = $("managerPayrollTable")?.querySelector("tbody");

    if (!tbody) return;

    if (!payrollRecords.length) {
        tbody.innerHTML = `
            <tr><td colspan="7">No payroll records found.</td></tr>
        `;
        return;
    }

    tbody.innerHTML = payrollRecords.map(record => `
        <tr>
            <td>${escapeHTML(record.name || record.employee_name || record.employee_id)}</td>
            <td>${escapeHTML(record.pay_month)}</td>
            <td>${money(record.basic_salary)}</td>
            <td>${money(record.allowance)}</td>
            <td>${money(record.deduction)}</td>
            <td>${money(record.net_salary)}</td>
            <td>
                <button type="button"
                    class="secondary-btn"
                    onclick="editManagerPayroll(${Number(record.id)})">
                    Edit
                </button>

                <a class="primary-btn"
                    href="/manager/payslip/${encodeURIComponent(record.id)}"
                    target="_blank">
                    Payslip
                </a>
            </td>
        </tr>
    `).join("");
}


async function saveManagerPayroll(event) {

    event.preventDefault();

    const id = $("managerPayrollId").value;
    const employeeId = $("mPayrollEmployee").value;

    const payload = {
        employee_id: employeeId,
        pay_month: $("mPayMonth").value,
        allowance: Number($("mAllowance").value || 0),
        deduction: Number($("mDeduction").value || 0)
    };

    try {

        const url = id
            ? `${API}/payroll/${id}`
            : `${API}/payroll`;

        const method = id ? "PUT" : "POST";

        const result = await managerRequest(url, {
            method,
            body: JSON.stringify(payload)
        });

        showManagerMessage(result.message || "Payroll saved successfully.");

        clearPayrollForm();
        await loadPayroll();

    } catch (error) {
        showManagerMessage(error.message, "error");
    }
}


function editManagerPayroll(id) {

    const record = payrollRecords.find(item => Number(item.id) === Number(id));

    if (!record) return;

    $("managerPayrollId").value = record.id;
    $("mPayrollEmployee").value = record.employee_id;
    $("mPayMonth").value = record.pay_month || "";
    $("mAllowance").value = record.allowance || 0;
    $("mDeduction").value = record.deduction || 0;

    $("managerPayrollForm").scrollIntoView({
        behavior: "smooth",
        block: "start"
    });
}


function clearPayrollForm() {

    $("managerPayrollForm")?.reset();

    if ($("managerPayrollId")) {
        $("managerPayrollId").value = "";
    }

    if ($("mAllowance")) $("mAllowance").value = 0;
    if ($("mDeduction")) $("mDeduction").value = 0;
}


// =====================================================
// CHANGE PASSWORD - BOTH MANAGER ROLES
// =====================================================

async function changeManagerPassword(event) {

    event.preventDefault();

    const currentPassword = $("current_password").value;
    const newPassword = $("new_password").value;
    const confirmPassword = $("confirm_password").value;

    const message = $("passwordMessage");

    if (newPassword.length < 8) {

        message.className = "toast message error";
        message.textContent =
            "New password must contain at least 8 characters.";

        return;
    }

    if (newPassword !== confirmPassword) {

        message.className = "toast message error";
        message.textContent =
            "New password and confirmation do not match.";

        return;
    }

    try {

        const result = await managerRequest(API + "/change-password", {
            method: "POST",
            body: JSON.stringify({
                current_password: currentPassword,
                new_password: newPassword,
                confirm_password: confirmPassword
            })
        });

        message.className = "toast message success";
        message.textContent =
            result.message || "Password updated successfully.";

        $("changePasswordForm").reset();

    } catch (error) {

        message.className = "toast message error";
        message.textContent = error.message;

    }
}