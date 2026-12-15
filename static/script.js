
const API = "/api";

let employeesData = [];

const $ = (id) => document.getElementById(id);


// --------------------------------------------------
// COMMON HELPERS
// --------------------------------------------------

async function apiRequest(url, options = {}) {
    const response = await fetch(API + url, {
        headers: {
            "Content-Type": "application/json"
        },
        ...options
    });

    let data = {};

    try {
        data = await response.json();
    } catch {
        data = {};
    }

    if (!response.ok) {
        throw new Error(
            data.error || data.message || "Something went wrong"
        );
    }

    return data;
}


function escapeHTML(value) {
    return String(value ?? "").replace(/[&<>"']/g, char => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;"
    })[char]);
}


function money(value) {
    return "₹" + Number(value || 0).toLocaleString("en-IN", {
        maximumFractionDigits: 2
    });
}


function showMessage(message, type = "success") {
    const box = $("message");

    if (!box) return;

    box.textContent = message;
    box.className = "toast " + type;

    setTimeout(() => {
        box.className = "toast";
    }, 3000);
}


// --------------------------------------------------
// NAVIGATION
// --------------------------------------------------

function showSection(sectionId) {
    const selectedSection = $(sectionId);

    if (!selectedSection) return;

    document.querySelectorAll(".page-section").forEach(section => {
        section.classList.remove("active-section");
    });

    selectedSection.classList.add("active-section");

    document.querySelectorAll(".nav-link").forEach(link => {
        link.classList.toggle(
            "active",
            link.dataset.section === sectionId
        );
    });

    const titles = {
        dashboard: "Dashboard",
        employees: "Employee Management",
        attendance: "Attendance Management",
        leaves: "Leave Management",
        payroll: "Payroll Management",
        reports: "Reports"
    };

    $("pageTitle").textContent = titles[sectionId] || "Dashboard";

    if (sectionId === "dashboard") loadDashboard();
    if (sectionId === "employees") loadEmployees();
    if (sectionId === "attendance") loadAttendance();
    if (sectionId === "leaves") loadLeaves();
    if (sectionId === "payroll") loadPayroll();
}


document.querySelectorAll(".nav-link").forEach(link => {
    link.addEventListener("click", event => {
        event.preventDefault();
        showSection(link.dataset.section);
    });
});


// --------------------------------------------------
// DASHBOARD
// --------------------------------------------------

async function loadDashboard() {
    try {
        const data = await apiRequest("/dashboard");

        $("employeeCount").textContent = data.employees;
        $("presentCount").textContent = data.present;
        $("pendingCount").textContent = data.pending_leaves;
        $("payrollTotal").textContent = money(data.payroll_total);

    } catch (error) {
        showMessage(error.message, "error");
    }
}


// --------------------------------------------------
// EMPLOYEE MANAGEMENT
// --------------------------------------------------

async function loadEmployees() {
    try {
        employeesData = await apiRequest("/employees");

        displayEmployees(employeesData);
        updateEmployeeSelects();

    } catch (error) {
        showMessage(error.message, "error");
    }
}


function displayEmployees(records) {
    const table = $("employeeTable");

    if (!records.length) {
        table.innerHTML = `
            <tr>
                <td colspan="6" class="empty">No employees found.</td>
            </tr>
        `;
        return;
    }

    table.innerHTML = records.map(emp => `
        <tr>
            <td>EMP-${emp.id}</td>
            <td>${escapeHTML(emp.name)}</td>
            <td>${escapeHTML(emp.department)}</td>
            <td>${escapeHTML(emp.designation)}</td>
            <td>${money(emp.basic_salary)}</td>
            <td>
                <button class="action-btn edit-btn"
                    onclick="editEmployee(${emp.id})">
                    Edit
                </button>

                <button class="action-btn delete-btn"
                    onclick="deleteEmployee(${emp.id})">
                    Delete
                </button>
            </td>
        </tr>
    `).join("");
}


function updateEmployeeSelects() {
    const selectIds = [
        "attendanceEmployee",
        "leaveEmployee",
        "payrollEmployee"
    ];

    selectIds.forEach(id => {
        const select = $(id);

        if (!select) return;

        const oldValue = select.value;

        select.innerHTML = `
            <option value="">Select Employee</option>
        `;

        employeesData.forEach(emp => {
            select.innerHTML += `
                <option value="${emp.id}">
                    ${escapeHTML(emp.name)} (EMP-${emp.id})
                </option>
            `;
        });

        if (employeesData.some(emp => String(emp.id) === oldValue)) {
            select.value = oldValue;
        }
    });
}


// ADD / UPDATE EMPLOYEE

$("employeeForm").addEventListener("submit", async event => {
    event.preventDefault();

    const id = $("employeeId").value;

    const data = {
        name: $("empName").value.trim(),
        email: $("empEmail").value.trim(),
        phone: $("empPhone").value.trim(),
        department: $("empDepartment").value,
        designation: $("empDesignation").value.trim(),
        basic_salary: Number($("empSalary").value),
        joining_date: $("empJoining").value
    };

    if (
        !data.name ||
        data.basic_salary < 0 ||
        !Number.isFinite(data.basic_salary)
    ) {
        showMessage(
            "Enter a valid employee name and salary.",
            "error"
        );
        return;
    }

    try {
        if (id) {
            await apiRequest("/employees/" + id, {
                method: "PUT",
                body: JSON.stringify(data)
            });

            showMessage("Employee updated successfully");

        } else {
            await apiRequest("/employees", {
                method: "POST",
                body: JSON.stringify(data)
            });

            showMessage("Employee added successfully");
        }

        resetEmployeeForm();

        await loadEmployees();
        await loadDashboard();

    } catch (error) {
        showMessage(error.message, "error");
    }
});


// EDIT EMPLOYEE

function editEmployee(id) {
    const emp = employeesData.find(item => item.id === id);

    if (!emp) return;

    $("employeeId").value = emp.id;
    $("empName").value = emp.name || "";
    $("empEmail").value = emp.email || "";
    $("empPhone").value = emp.phone || "";
    $("empDepartment").value = emp.department || "";
    $("empDesignation").value = emp.designation || "";
    $("empSalary").value = emp.basic_salary || 0;
    $("empJoining").value = emp.joining_date || "";

    $("employeeSubmit").textContent = "Update Employee";

    window.scrollTo({
        top: 0,
        behavior: "smooth"
    });
}


// DELETE EMPLOYEE

async function deleteEmployee(id) {
    if (!confirm("Are you sure you want to delete this employee?")) {
        return;
    }

    try {
        await apiRequest("/employees/" + id, {
            method: "DELETE"
        });

        showMessage("Employee deleted successfully");

        await loadEmployees();
        await loadDashboard();

    } catch (error) {
        showMessage(error.message, "error");
    }
}


// RESET EMPLOYEE FORM

function resetEmployeeForm() {
    $("employeeForm").reset();
    $("employeeId").value = "";
    $("employeeSubmit").textContent = "Add Employee";
}


// EMPLOYEE SEARCH

$("employeeSearch").addEventListener("input", event => {
    const search = event.target.value.toLowerCase();

    const filtered = employeesData.filter(emp =>
        String(emp.id).includes(search) ||
        (emp.name || "").toLowerCase().includes(search) ||
        (emp.department || "").toLowerCase().includes(search) ||
        (emp.designation || "").toLowerCase().includes(search)
    );

    displayEmployees(filtered);
});


// --------------------------------------------------
// ATTENDANCE MANAGEMENT
// --------------------------------------------------

async function loadAttendance() {
    try {
        const records = await apiRequest("/attendance");
        const table = $("attendanceTable");

        if (!records.length) {
            table.innerHTML = `
                <tr>
                    <td colspan="3" class="empty">
                        No attendance records found.
                    </td>
                </tr>
            `;
            return;
        }

        table.innerHTML = records.map(item => `
            <tr>
                <td>${escapeHTML(item.name)}</td>
                <td>${escapeHTML(item.attendance_date)}</td>
                <td>
                    <span class="status status-${String(item.status).toLowerCase().replace(" ", "-")}">
                        ${escapeHTML(item.status)}
                    </span>
                </td>
            </tr>
        `).join("");

    } catch (error) {
        showMessage(error.message, "error");
    }
}


// SAVE ATTENDANCE

$("attendanceForm").addEventListener("submit", async event => {
    event.preventDefault();

    const data = {
        employee_id: Number($("attendanceEmployee").value),
        attendance_date: $("attendanceDate").value,
        status: $("attendanceStatus").value
    };

    try {
        await apiRequest("/attendance", {
            method: "POST",
            body: JSON.stringify(data)
        });

        showMessage("Attendance recorded successfully");

        $("attendanceForm").reset();

        $("attendanceDate").value =
            new Date().toISOString().slice(0, 10);

        await loadAttendance();
        await loadDashboard();

    } catch (error) {
        showMessage(error.message, "error");
    }
});


// --------------------------------------------------
// LEAVE MANAGEMENT
// --------------------------------------------------

async function loadLeaves() {
    try {
        const records = await apiRequest("/leaves");
        const table = $("leaveTable");

        if (!records.length) {
            table.innerHTML = `
                <tr>
                    <td colspan="7" class="empty">
                        No leave requests found.
                    </td>
                </tr>
            `;
            return;
        }

        table.innerHTML = records.map(item => {
            const statusClass = String(item.status).toLowerCase();

            return `
                <tr>
                    <td>${escapeHTML(item.name)}</td>
                    <td>${escapeHTML(item.leave_type)}</td>
                    <td>${escapeHTML(item.from_date)}</td>
                    <td>${escapeHTML(item.to_date)}</td>
                    <td>${escapeHTML(item.reason)}</td>

                    <td>
                        <span class="status status-${statusClass}">
                            ${escapeHTML(item.status)}
                        </span>
                    </td>

                    <td>
                        ${item.status === "Pending" ? `
                            <button class="action-btn approve-btn"
                                onclick="updateLeave(${item.id}, 'Approved')">
                                Approve
                            </button>

                            <button class="action-btn reject-btn"
                                onclick="updateLeave(${item.id}, 'Rejected')">
                                Reject
                            </button>
                        ` : "-"}
                    </td>
                </tr>
            `;
        }).join("");

    } catch (error) {
        showMessage(error.message, "error");
    }
}


// SUBMIT LEAVE REQUEST

$("leaveForm").addEventListener("submit", async event => {
    event.preventDefault();

    const from = $("leaveFrom").value;
    const to = $("leaveTo").value;

    if (to < from) {
        showMessage(
            "To Date cannot be earlier than From Date.",
            "error"
        );
        return;
    }

    const data = {
        employee_id: Number($("leaveEmployee").value),
        leave_type: $("leaveType").value,
        from_date: from,
        to_date: to,
        reason: $("leaveReason").value.trim()
    };

    try {
        await apiRequest("/leaves", {
            method: "POST",
            body: JSON.stringify(data)
        });

        showMessage("Leave request submitted successfully");

        $("leaveForm").reset();

        await loadLeaves();
        await loadDashboard();

    } catch (error) {
        showMessage(error.message, "error");
    }
});


// APPROVE / REJECT LEAVE

async function updateLeave(id, status) {
    try {
        await apiRequest("/leaves/" + id, {
            method: "PUT",
            body: JSON.stringify({ status })
        });

        showMessage(
            "Leave " + status.toLowerCase() + " successfully"
        );

        await loadLeaves();
        await loadDashboard();

    } catch (error) {
        showMessage(error.message, "error");
    }
}


// --------------------------------------------------
// PAYROLL MANAGEMENT
// --------------------------------------------------

async function loadPayroll() {
    try {
        const records = await apiRequest("/payroll");
        const table = $("payrollTable");

        if (!records.length) {
            table.innerHTML = `
                <tr>
                    <td colspan="6" class="empty">
                        No payroll records found.
                    </td>
                </tr>
            `;
            return;
        }

        table.innerHTML = records.map(item => `
            <tr>
                <td>${escapeHTML(item.name)}</td>
                <td>${escapeHTML(item.pay_month)}</td>
                <td>${money(item.basic_salary)}</td>
                <td>${money(item.allowance)}</td>
                <td>${money(item.deduction)}</td>
                <td><strong>${money(item.net_salary)}</strong></td>
            </tr>
        `).join("");

    } catch (error) {
        showMessage(error.message, "error");
    }
}


// GENERATE PAYROLL

$("payrollForm").addEventListener("submit", async event => {
    event.preventDefault();

    const allowance = Number($("allowance").value);
    const deduction = Number($("deduction").value);

    if (
        allowance < 0 ||
        deduction < 0 ||
        !Number.isFinite(allowance) ||
        !Number.isFinite(deduction)
    ) {
        showMessage(
            "Allowance and deduction must be valid non-negative amounts.",
            "error"
        );
        return;
    }

    const data = {
        employee_id: Number($("payrollEmployee").value),
        pay_month: $("payMonth").value,
        allowance,
        deduction
    };

    try {
        const employee = employeesData.find(
            item => item.id === data.employee_id
        );

        if (
            employee &&
            deduction > Number(employee.basic_salary) + allowance
        ) {
            showMessage(
                "Deduction cannot exceed the total salary.",
                "error"
            );
            return;
        }

        await apiRequest("/payroll", {
            method: "POST",
            body: JSON.stringify(data)
        });

        showMessage("Payroll generated successfully");

        $("payrollForm").reset();
        $("allowance").value = 0;
        $("deduction").value = 0;

        await loadPayroll();
        await loadDashboard();

    } catch (error) {
        showMessage(error.message, "error");
    }
});


// --------------------------------------------------
// PDF REPORT DOWNLOADS
// --------------------------------------------------

function downloadPDFReport(reportType) {

    const allowedReports = [
        "employees",
        "attendance",
        "leaves",
        "payroll"
    ];

    if (!allowedReports.includes(reportType)) {
        showMessage("Invalid report type.", "error");
        return;
    }

    // Flask report route handles PDF generation.
    window.location.href = `/reports/${reportType}`;
}


// --------------------------------------------------
// INITIALIZATION
// --------------------------------------------------

async function loadAll() {
    await loadEmployees();
    await loadDashboard();
    await loadAttendance();
    await loadLeaves();
    await loadPayroll();
}


document.addEventListener("DOMContentLoaded", () => {

    // Set today's date for attendance.
    $("attendanceDate").value =
        new Date().toISOString().slice(0, 10);

    // Set current month for payroll.
    const today = new Date();

    $("payMonth").value =
        today.getFullYear() + "-" +
        String(today.getMonth() + 1).padStart(2, "0");

    loadAll();
});