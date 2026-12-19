const API = "/api";
const $ = id => document.getElementById(id);

let employeesData = [];
let currentEmployeePage = 1;
const EMPLOYEES_PER_PAGE = 5;

// -----------------------------------------------------
// COMMON FUNCTIONS
// -----------------------------------------------------

async function apiRequest(url, options = {}) {
    const response = await fetch(API + url, {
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
            data.error || data.message || "Request failed."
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
    box.className = "toast message " + type;

    window.clearTimeout(showMessage.timer);

    showMessage.timer = window.setTimeout(() => {
        box.textContent = "";
        box.className = "toast";
    }, 3500);
}

function emptyRow(columns, message) {
    return `
        <tr>
            <td colspan="${columns}" class="empty">
                ${escapeHTML(message)}
            </td>
        </tr>
    `;
}

// -----------------------------------------------------
// NAVIGATION
// -----------------------------------------------------

function showSection(sectionId) {
    const selectedSection = $(sectionId);
    if (!selectedSection) return;

    document.querySelectorAll(".page-section").forEach(section => {
        section.classList.toggle(
            "active-section",
            section.id === sectionId
        );
    });

    document.querySelectorAll(".nav-link[data-section]").forEach(link => {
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

    if ($("pageTitle")) {
        $("pageTitle").textContent = titles[sectionId] || "Dashboard";
    }

    if (sectionId === "dashboard") loadDashboard();
    if (sectionId === "employees") loadEmployees();
    if (sectionId === "attendance") loadAttendance();
    if (sectionId === "leaves") loadLeaves();
    if (sectionId === "payroll") loadPayroll();
}

window.showSection = showSection;

// -----------------------------------------------------
// DASHBOARD SUMMARY
// -----------------------------------------------------

async function loadDashboard() {
    try {
        const data = await apiRequest("/dashboard");

        if ($("employeeCount")) {
            $("employeeCount").textContent = data.employees ?? 0;
        }

        if ($("presentCount")) {
            $("presentCount").textContent = data.present ?? 0;
        }

        if ($("pendingCount")) {
            $("pendingCount").textContent = data.pending_leaves ?? 0;
        }

        if ($("payrollTotal")) {
            $("payrollTotal").textContent = money(data.payroll_total);
        }

    } catch (error) {
        showMessage(error.message, "error");
    }
}

// -----------------------------------------------------
// EMPLOYEE MANAGEMENT
// -----------------------------------------------------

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

        employeesData.forEach(employee => {
            const option = document.createElement("option");
            option.value = employee.id;
            option.textContent =
                `${employee.name} (EMP-${employee.id})`;
            select.appendChild(option);
        });

        if (employeesData.some(
            employee => String(employee.id) === oldValue
        )) {
            select.value = oldValue;
        }
    });
}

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
    if (!table) return;

    const totalRecords = records.length;
    const totalPages = Math.ceil(totalRecords / EMPLOYEES_PER_PAGE);

    if (currentEmployeePage > totalPages) {
        currentEmployeePage = Math.max(1, totalPages);
    }

    if (!totalRecords) {
        table.innerHTML = emptyRow(6, "No employees found.");
        const pagination = $("employeePagination");
        if (pagination) pagination.innerHTML = "";
        return;
    }

    const startIndex = (currentEmployeePage - 1) * EMPLOYEES_PER_PAGE;
    const pageRecords = records.slice(
        startIndex,
        startIndex + EMPLOYEES_PER_PAGE
    );

    table.innerHTML = pageRecords.map(employee => `
        <tr>
            <td>EMP-${escapeHTML(employee.id)}</td>
            <td>${escapeHTML(employee.name)}</td>
            <td>${escapeHTML(employee.department)}</td>
            <td>${escapeHTML(employee.designation)}</td>
            <td>${money(employee.basic_salary)}</td>
            <td>
                <button type="button"
                    class="action-btn edit-btn"
                    data-edit-employee="${employee.id}">
                    Edit
                </button>

                <button type="button"
                   class="action-btn delete-btn"
                   data-delete-employee="${employee.id}">
                   Deactivate
                </button>
            </td>
        </tr>
    `).join("");

    const pagination = $("employeePagination");

    if (pagination) {
        pagination.innerHTML = `
            <button type="button" id="employeePrevPage"
                ${currentEmployeePage === 1 ? "disabled" : ""}>
                Previous
            </button>

            <span>Page ${currentEmployeePage} of ${totalPages}
                (${totalRecords} employees)</span>

            <button type="button" id="employeeNextPage"
                ${currentEmployeePage === totalPages ? "disabled" : ""}>
                Next
            </button>
        `;
    }
}

async function saveEmployee(event) {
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

    if (!data.name || !Number.isFinite(data.basic_salary) ||
        data.basic_salary < 0) {
        showMessage("Enter a valid employee name and salary.", "error");
        return;
    }

    try {
        if (id) {
            await apiRequest("/employees/" + id, {
                method: "PUT",
                body: JSON.stringify(data)
            });

            showMessage("Employee updated successfully.");
        } else {
            await apiRequest("/employees", {
                method: "POST",
                body: JSON.stringify(data)
            });

            showMessage("Employee added successfully.");
        }

        resetEmployeeForm();
        await loadEmployees();
        await loadDashboard();

    } catch (error) {
        showMessage(error.message, "error");
    }
}

function editEmployee(id) {
    const employee = employeesData.find(
        item => Number(item.id) === Number(id)
    );

    if (!employee) return;

    $("employeeId").value = employee.id;
    $("empName").value = employee.name || "";
    $("empEmail").value = employee.email || "";
    $("empPhone").value = employee.phone || "";
    $("empDepartment").value = employee.department || "";
    $("empDesignation").value = employee.designation || "";
    $("empSalary").value = employee.basic_salary ?? 0;
    $("empJoining").value = employee.joining_date || "";

    $("employeeSubmit").textContent = "Update Employee";

    if ($("cancelEdit")) {
        $("cancelEdit").style.display = "inline-flex";
    }

    $("employeeForm").scrollIntoView({
        behavior: "smooth",
        block: "start"
    });
}

async function deleteEmployee(id) {
    if (!confirm("Are you sure you want to deactivate this employee?")) {
        return;
    }

    try {
        await apiRequest("/employees/" + id, {
            method: "DELETE"
        });

        showMessage("Employee deactivated successfully.");

        await loadEmployees();
        await loadDashboard();

    } catch (error) {
        showMessage(error.message, "error");
    }
}

function resetEmployeeForm() {
    $("employeeForm").reset();
    $("employeeId").value = "";
    $("employeeSubmit").textContent = "Add Employee";

    if ($("cancelEdit")) {
        $("cancelEdit").style.display = "inline-flex";
    }
}

// -----------------------------------------------------
// EMPLOYEE SEARCH
// -----------------------------------------------------

function setupEmployeeSearch() {
    $("employeeSearch")?.addEventListener("input", event => {
        currentEmployeePage = 1;

        const search = event.target.value.toLowerCase();

        const filtered = employeesData.filter(employee =>
            String(employee.id).includes(search) ||
            (employee.name || "").toLowerCase().includes(search) ||
            (employee.department || "").toLowerCase().includes(search) ||
            (employee.designation || "").toLowerCase().includes(search)
        );

        displayEmployees(filtered);
    });

    $("employeePagination")?.addEventListener("click", event => {
        if (event.target.id === "employeePrevPage" &&
            currentEmployeePage > 1) {
            currentEmployeePage--;
        }

        if (event.target.id === "employeeNextPage") {
            currentEmployeePage++;
        }

        const search = $("employeeSearch")?.value.toLowerCase() || "";

        const filtered = employeesData.filter(employee =>
            String(employee.id).includes(search) ||
            (employee.name || "").toLowerCase().includes(search) ||
            (employee.department || "").toLowerCase().includes(search) ||
            (employee.designation || "").toLowerCase().includes(search)
        );

        displayEmployees(filtered);
    });
}

// -----------------------------------------------------
// ATTENDANCE MANAGEMENT
// -----------------------------------------------------

async function loadAttendance() {
    try {
        const records = await apiRequest("/attendance");
        const table = $("attendanceTable");

        if (!table) return;

        if (!records.length) {
            table.innerHTML = emptyRow(
                3,
                "No attendance records found."
            );
            return;
        }

        table.innerHTML = records.map(item => {
            const statusClass = String(item.status || "")
                .toLowerCase().replace(/\s+/g, "-");

            return `
                <tr>
                    <td>${escapeHTML(item.name)}</td>
                    <td>${escapeHTML(item.attendance_date)}</td>
                    <td>
                        <span class="status status-${statusClass}">
                            ${escapeHTML(item.status)}
                        </span>
                    </td>
                </tr>
            `;
        }).join("");

    } catch (error) {
        showMessage(error.message, "error");
    }
}

async function saveAttendance(event) {
    event.preventDefault();

    const data = {
        employee_id: Number($("attendanceEmployee").value),
        attendance_date: $("attendanceDate").value,
        status: $("attendanceStatus").value
    };

    if (!data.employee_id || !data.attendance_date) {
        showMessage("Select an employee and attendance date.", "error");
        return;
    }

    try {
        await apiRequest("/attendance", {
            method: "POST",
            body: JSON.stringify(data)
        });

        showMessage("Attendance recorded successfully.");

        $("attendanceForm").reset();
        $("attendanceDate").value = getLocalDate();

        await loadAttendance();
        await loadDashboard();

    } catch (error) {
        showMessage(error.message, "error");
    }
}

// -----------------------------------------------------
// LEAVE MANAGEMENT
// -----------------------------------------------------

async function loadLeaves() {
    try {
        const records = await apiRequest("/leaves");
        const table = $("leaveTable");

        if (!table) return;

        if (!records.length) {
            table.innerHTML = emptyRow(
                7,
                "No leave requests found."
            );
            return;
        }

        table.innerHTML = records.map(item => {
            const statusClass = String(item.status || "")
                .toLowerCase();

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
                            <button type="button"
                                class="action-btn approve-btn"
                                data-leave-id="${item.id}"
                                data-leave-status="Approved">
                                Approve
                            </button>

                            <button type="button"
                                class="action-btn reject-btn"
                                data-leave-id="${item.id}"
                                data-leave-status="Rejected">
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

async function saveLeave(event) {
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

        showMessage("Leave request submitted successfully.");

        $("leaveForm").reset();

        await loadLeaves();
        await loadDashboard();

    } catch (error) {
        showMessage(error.message, "error");
    }
}

async function updateLeave(id, status) {
    try {
        await apiRequest("/leaves/" + id, {
            method: "PUT",
            body: JSON.stringify({ status })
        });

        showMessage("Leave " + status.toLowerCase() + " successfully.");

        await loadLeaves();
        await loadDashboard();

    } catch (error) {
        showMessage(error.message, "error");
    }
}

// -----------------------------------------------------
// PAYROLL MANAGEMENT
// -----------------------------------------------------

async function loadPayroll() {
    try {
        const records = await apiRequest("/payroll");
        const table = $("payrollTable");

        if (!table) return;

        if (!records.length) {
            table.innerHTML = emptyRow(
                6,
                "No payroll records found."
            );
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

async function savePayroll(event) {
    event.preventDefault();

    const allowance = Number($("allowance").value || 0);
    const deduction = Number($("deduction").value || 0);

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

    if (!data.employee_id || !data.pay_month) {
        showMessage("Select an employee and payroll month.", "error");
        return;
    }

    const employee = employeesData.find(
        item => Number(item.id) === data.employee_id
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

    try {
        await apiRequest("/payroll", {
            method: "POST",
            body: JSON.stringify(data)
        });

        showMessage("Payroll generated successfully.");

        $("payrollForm").reset();
        $("allowance").value = 0;
        $("deduction").value = 0;
        $("payMonth").value = getLocalMonth();

        await loadPayroll();
        await loadDashboard();

    } catch (error) {
        showMessage(error.message, "error");
    }
}

// -----------------------------------------------------
// PDF REPORT DOWNLOADS
// -----------------------------------------------------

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

    window.location.href = `/reports/${reportType}`;
}

window.downloadPDFReport = downloadPDFReport;

// -----------------------------------------------------
// DATE HELPERS
// -----------------------------------------------------

function getLocalDate() {
    const date = new Date();
    const year = date.getFullYear();
    const month = String(date.getMonth() + 1).padStart(2, "0");
    const day = String(date.getDate()).padStart(2, "0");

    return `${year}-${month}-${day}`;
}

function getLocalMonth() {
    return getLocalDate().slice(0, 7);
}

// -----------------------------------------------------
// EVENT LISTENERS
// -----------------------------------------------------

function setupEvents() {
    document.querySelectorAll(".nav-link[data-section]")
        .forEach(link => {
            link.addEventListener("click", event => {
                event.preventDefault();
                showSection(link.dataset.section);
            });
        });

    $("employeeForm")?.addEventListener("submit", saveEmployee);
    $("attendanceForm")?.addEventListener("submit", saveAttendance);
    $("leaveForm")?.addEventListener("submit", saveLeave);
    $("payrollForm")?.addEventListener("submit", savePayroll);

    $("cancelEdit")?.addEventListener("click", resetEmployeeForm);

    $("employeeTable")?.addEventListener("click", event => {
        const editButton = event.target.closest("[data-edit-employee]");
        const deleteButton = event.target.closest("[data-delete-employee]");

        if (editButton) {
            editEmployee(editButton.dataset.editEmployee);
        }

        if (deleteButton) {
            deleteEmployee(deleteButton.dataset.deleteEmployee);
        }
    });

    $("leaveTable")?.addEventListener("click", event => {
        const button = event.target.closest("[data-leave-id]");
        if (!button) return;

        updateLeave(
            button.dataset.leaveId,
            button.dataset.leaveStatus
        );
    });

    setupEmployeeSearch();
}

// -----------------------------------------------------
// INITIALIZATION
// -----------------------------------------------------

async function loadAll() {
    await loadEmployees();

    await Promise.all([
        loadDashboard(),
        loadAttendance(),
        loadLeaves(),
        loadPayroll()
    ]);
}

document.addEventListener("DOMContentLoaded", () => {
    setupEvents();

    if ($("attendanceDate")) {
        $("attendanceDate").value = getLocalDate();
    }

    if ($("payMonth")) {
        $("payMonth").value = getLocalMonth();
    }

    loadAll();
});