const ADMIN_NAV = [
  { key: "dashboard", label: "Dashboard", href: "dashboard.html", icon: "home" },
  { key: "requisitions", label: "Requisitions", href: "requisitions.html", icon: "list" },
  { key: "inventory", label: "Inventory", href: "inventory.html", icon: "box" },
  { key: "suppliers", label: "Suppliers", href: "suppliers.html", icon: "send" },
  { key: "users", label: "Users", href: "users.html", icon: "user" },
  { key: "audit", label: "Audit log", href: "audit.html", icon: "shield" },
  { key: "profile", label: "Manage profile", href: "../staff/manage-profile.html", icon: "user" },
];

const body = () => document.getElementById("pageBody");

async function renderDashboard() {
  const reqs = await api.get("/requisitions/");
  setBody(body(), pageHead("Admin dashboard", "Overview of requisition approvals.") +
    `<div class="stats">
      ${statCard("Awaiting your approval", reqs.filter((r) => r.status === "PENDING_ADMIN").length, "Requisitions at admin stage", "check")}
      ${statCard("Supplier follow-up", reqs.filter((r) => r.status === "PENDING_FOLLOWUP").length, "Approved requests with stock shortages", "send")}
    </div>`);
}

async function renderRequisitions() {
  const reqs = await api.get("/requisitions/");
  const rows = reqs.map((r) => `<tr>
      <td class="ref">${procurementRef(r)}</td>
      <td>${escapeHtml(r.staff_name || "")}<div class="item-sub">${escapeHtml(r.department || "")}</div></td>
      <td>${requestItemsCell(r.items)}</td>
      <td><div>${escapeHtml(r.required_for || "")}</div><div class="item-sub">${escapeHtml(r.request_reason || "")}</div></td>
      <td>${approvalPill(r.head_approval_status)}</td>
      <td>${approvalPill(r.admin_approval_status)}</td>
      <td>${formatDate(r.created_at)}</td>
      <td>${statusPill(r.status)}</td>
      <td>${r.status === "PENDING_ADMIN"
        ? `<button class="btn btn-sm btn-primary" data-act="sign" data-id="${r.id}">Approve</button>
           <button class="btn btn-sm" data-act="decline" data-id="${r.id}">Decline</button>`
        : ""}</td>
    </tr>
    `).join("");
  setBody(body(), pageHead("Requisitions", "Approve or decline requests after Department Head item decisions.") +
    dataTable(["Request ID", "Staff", "Requested items", "Purpose / specifications", "Head approval", "Admin approval", "Date", "Status", "Action"],
      rows, "No requisitions yet."));
  wireActions(body(), {
    sign: async (btn) => {
      const req = await api.put(`/requisitions/${btn.dataset.id}/sign-admin`);
      return req.status === "PENDING_FOLLOWUP"
        ? "Request approved. Accepted items with insufficient stock are marked for supplier follow-up."
        : "Requisition approved.";
    },
    decline: async (btn) => {
      const reason = window.prompt("Reason for declining (at least 3 characters)");
      if (!reason) throw new Error("Decline cancelled.");
      await api.put(`/requisitions/${btn.dataset.id}/decline`, { reason });
      return "Requisition declined.";
    },
  }, renderRequisitions);
}

async function renderInventory() {
  const items = await api.get("/inventory/");
  const rows = items.map((i) => `<tr>
      <td class="ref">#${i.id}</td>
      <td><input class="input inventory-name" value="${escapeHtml(i.item_name)}" maxlength="100"></td>
      <td><input class="input inventory-department" value="${escapeHtml(i.department_category)}" maxlength="100"></td>
      <td><input class="input inventory-subcategory" value="${escapeHtml(i.sub_category || "")}" maxlength="100"></td>
      <td><input class="input inventory-stock" type="number" min="0" value="${i.quantity_in_stock}"></td>
      <td><select class="input inventory-active">
        <option value="true" ${i.active ? "selected" : ""}>Active</option>
        <option value="false" ${i.active ? "" : "selected"}>Inactive</option>
      </select></td>
      <td>
        <button class="btn btn-sm btn-primary" data-act="saveInventory" data-id="${i.id}">Save</button>
        ${i.active ? `<button class="btn btn-sm" data-act="deactivateInventory" data-id="${i.id}">Deactivate</button>` : ""}
      </td>
    </tr>`).join("");
  setBody(body(), pageHead("Inventory", "Stationery items and stock on hand.") +
    dataTable(["Item ID", "Item", "Department", "Sub-category", "In stock", "Status", "Actions"], rows, "No items yet.") +
    formCard("Add an item", [
      field("iName", "Item name", textInput("iName", { required: true })),
      field("iCat", "Department category", textInput("iCat", { required: true })),
      field("iSub", "Sub-category (optional)", textInput("iSub")),
      field("iQty", "Quantity in stock", textInput("iQty", { type: "number", required: true, min: 0 })),
    ].join(""), "Add item", "itemForm"));

  onFormSubmit(document.getElementById("itemForm"), async (data) => {
    await api.post("/inventory/", {
      item_name: data.get("iName").trim(),
      department_category: data.get("iCat").trim(),
      sub_category: data.get("iSub").trim() || null,
      quantity_in_stock: Number(data.get("iQty")),
    });
    return "Item added.";
  }, renderInventory);
  wireActions(body(), {
    saveInventory: async (button) => {
      const row = button.closest("tr");
      await api.put(`/inventory/${button.dataset.id}`, {
        item_name: row.querySelector(".inventory-name").value.trim(),
        department_category: row.querySelector(".inventory-department").value.trim(),
        sub_category: row.querySelector(".inventory-subcategory").value.trim() || null,
        quantity_in_stock: Number(row.querySelector(".inventory-stock").value),
        active: row.querySelector(".inventory-active").value === "true",
      });
      return "Inventory item updated.";
    },
    deactivateInventory: async (button) => {
      if (!window.confirm("Deactivate this inventory item? Existing request history will be retained.")) {
        throw new Error("Deactivation cancelled.");
      }
      await api.delete(`/inventory/${button.dataset.id}`);
      return "Inventory item deactivated.";
    },
  }, renderInventory);
}

async function renderUsers() {
  const users = await api.get("/users/");
  const roleLabels = { STAFF: "Staff", DEPT_HEAD: "Department Head", ADMIN: "Administrator" };
  const cards = users.map((u) => {
    const role = u.role.toUpperCase();
    const isOtherAdmin = role === "ADMIN" && u.id !== session.user()?.id;
    const controlPrefix = `user-${u.id}`;
    return `<article class="card admin-user-card">
      <header class="admin-user-card-head">
        <div class="admin-user-identity">
          <div class="admin-user-avatar">${escapeHtml(initials(u.full_name))}</div>
          <div><h2>${escapeHtml(u.full_name)}</h2><p>${escapeHtml(u.email)}</p></div>
        </div>
        <div class="admin-user-badges">
          <span class="admin-user-role">${escapeHtml(roleLabels[role] || role)}</span>
          <span class="admin-user-status ${u.active ? "is-active" : "is-inactive"}">${u.active ? "Active" : "Inactive"}</span>
        </div>
      </header>
      <div class="admin-user-fields">
        <div class="field"><label for="${controlPrefix}-name">Full name</label><input id="${controlPrefix}-name" class="input user-name" value="${escapeHtml(u.full_name)}" maxlength="100"></div>
        <div class="field"><label for="${controlPrefix}-email">Work email</label><input id="${controlPrefix}-email" class="input user-email" type="email" value="${escapeHtml(u.email)}" maxlength="100"
          ${isOtherAdmin ? "disabled title=\"Only the account owner can change this Admin email\"" : ""}></div>
        <div class="field"><label for="${controlPrefix}-department">Department</label><input id="${controlPrefix}-department" class="input user-department" value="${escapeHtml(u.department)}" maxlength="100"></div>
        <div class="field"><label for="${controlPrefix}-role">Role</label><select id="${controlPrefix}-role" class="input user-role">
          ${[["STAFF", "Staff"], ["DEPT_HEAD", "Department Head"], ["ADMIN", "Administrator"]]
            .map(([value, label]) => `<option value="${value}" ${value === role ? "selected" : ""}>${label}</option>`).join("")}
        </select></div>
        <div class="field"><label for="${controlPrefix}-active">Account status</label><select id="${controlPrefix}-active" class="input user-active">
          <option value="true" ${u.active ? "selected" : ""}>Active</option>
          <option value="false" ${u.active ? "" : "selected"}>Inactive</option>
        </select></div>
        <div class="field"><label for="${controlPrefix}-password">Reset password</label><input id="${controlPrefix}-password" class="input user-password" type="password" minlength="8" placeholder="Leave blank to keep"></div>
        <div class="field"><label for="${controlPrefix}-phone">Phone</label><input id="${controlPrefix}-phone" class="input user-phone" type="tel" value="${escapeHtml(u.phone_number || "")}" maxlength="50"></div>
        <div class="field"><label for="${controlPrefix}-extension">Extension</label><input id="${controlPrefix}-extension" class="input user-extension" value="${escapeHtml(u.extension || "")}" maxlength="20"></div>
        <div class="field"><label for="${controlPrefix}-job-title">Job title</label><input id="${controlPrefix}-job-title" class="input user-job-title" value="${escapeHtml(u.job_title || "")}" maxlength="100"></div>
        <div class="field"><label for="${controlPrefix}-office">Office / station</label><input id="${controlPrefix}-office" class="input user-office" value="${escapeHtml(u.office || "")}" maxlength="100"></div>
      </div>
      <footer class="admin-user-card-foot">
        <span class="admin-user-code">${escapeHtml(staffCode(u.id))}</span>
        <div class="admin-user-actions">
          <button class="btn btn-sm btn-primary" data-act="saveUser" data-id="${u.id}">Save changes</button>
          ${u.active ? `<button class="btn btn-sm" data-act="deactivateUser" data-id="${u.id}">Deactivate</button>` : ""}
        </div>
      </footer>
    </article>`;
  }).join("");
  const createUserCard = `<section class="card admin-create-user-card">
      <div class="card-head">
        <div><h2>Create a user</h2><p>Add an account and assign its department and portal role.</p></div>
        <div class="icon-box">${icon("user")}</div>
      </div>
      <div class="card-body">
        <form id="userForm" novalidate>
          <div class="admin-user-create-grid">
            ${field("uName", "Full name", textInput("uName", { required: true }))}
            ${field("uEmail", "Unique work email", textInput("uEmail", { type: "email", required: true }))}
            ${field("uDept", "Department", textInput("uDept", { required: true }))}
            ${field("uPhone", "Phone number", textInput("uPhone"))}
            ${field("uExtension", "Extension", textInput("uExtension"))}
            ${field("uJobTitle", "Job title", textInput("uJobTitle"))}
            ${field("uOffice", "Office / station", textInput("uOffice"))}
            ${field("uRole", "Role", selectInput("uRole", [["STAFF", "Staff"], ["DEPT_HEAD", "Department Head"], ["ADMIN", "Administrator"]]))}
            ${field("uPass", "Initial password (min 8)", textInput("uPass", { type: "password", minlength: 8 }))}
          </div>
          <div class="admin-user-create-foot">
            <p>Email addresses are unique and assigned by an Administrator.</p>
            <button class="btn btn-primary" type="submit">${icon("plus-circle")}Create user</button>
          </div>
        </form>
      </div>
    </section>`;
  const userList = `<section class="admin-user-list">
      <div class="admin-user-list-head"><div><h2>Existing users</h2><p>Manage account access and work details.</p></div>
        <div class="admin-user-list-tools">
          <input id="userSearch" class="input admin-user-search" type="search" aria-label="Search users by name" placeholder="Search users by name..." ${users.length ? "" : "disabled"}>
          <span id="userResultCount" class="admin-user-count" aria-live="polite">${users.length} ${users.length === 1 ? "account" : "accounts"}</span>
        </div>
      </div>
      ${cards || `<div class="card admin-user-empty">No users yet.</div>`}
      <div id="userSearchEmpty" class="card admin-user-empty" hidden>No users match that name.</div>
    </section>`;
  setBody(body(), pageHead("Users", "Manage staff, department heads and administrator accounts.") +
    createUserCard + userList);

  document.getElementById("userSearch").addEventListener("input", (event) => {
    const query = event.target.value.trim().toLocaleLowerCase();
    const userCards = body().querySelectorAll(".admin-user-card");
    let visibleCount = 0;
    userCards.forEach((card) => {
      const name = card.querySelector(".admin-user-identity h2").textContent.toLocaleLowerCase();
      const matches = name.includes(query);
      card.hidden = !matches;
      if (matches) visibleCount += 1;
    });
    document.getElementById("userResultCount").textContent = query
      ? `Showing ${visibleCount} of ${users.length} accounts`
      : `${users.length} ${users.length === 1 ? "account" : "accounts"}`;
    document.getElementById("userSearchEmpty").hidden = !query || visibleCount > 0;
  });

  onFormSubmit(document.getElementById("userForm"), async (data) => {
    const password = data.get("uPass");
    await api.post("/users/", {
      full_name: data.get("uName").trim(),
      email: data.get("uEmail").trim(),
      department: data.get("uDept").trim(),
      role: data.get("uRole"),
      phone_number: data.get("uPhone").trim() || null,
      extension: data.get("uExtension").trim() || null,
      job_title: data.get("uJobTitle").trim() || null,
      office: data.get("uOffice").trim() || null,
      ...(password ? { password } : {}),
    });
    return "User created.";
  }, renderUsers);
  wireActions(body(), {
    saveUser: async (button) => {
      const card = button.closest(".admin-user-card");
      const password = card.querySelector(".user-password").value;
      await api.put(`/users/${button.dataset.id}`, {
        full_name: card.querySelector(".user-name").value.trim(),
        email: card.querySelector(".user-email").value.trim(),
        department: card.querySelector(".user-department").value.trim(),
        role: card.querySelector(".user-role").value,
        active: card.querySelector(".user-active").value === "true",
        phone_number: card.querySelector(".user-phone").value.trim() || null,
        extension: card.querySelector(".user-extension").value.trim() || null,
        job_title: card.querySelector(".user-job-title").value.trim() || null,
        office: card.querySelector(".user-office").value.trim() || null,
        ...(password ? { password } : {}),
      });
      return "User updated.";
    },
    deactivateUser: async (button) => {
      if (!window.confirm("Deactivate this account? It will no longer be able to sign in.")) {
        throw new Error("Deactivation cancelled.");
      }
      await api.delete(`/users/${button.dataset.id}`);
      return "User deactivated.";
    },
  }, renderUsers);
}

async function renderSuppliers() {
  const suppliers = await api.get("/suppliers/");
  const rows = suppliers.map((supplier) => `<tr data-supplier-id="${supplier.id}">
      <td><input class="input supplier-name" value="${escapeHtml(supplier.name)}" maxlength="100"></td>
      <td><input class="input supplier-email" type="email" value="${escapeHtml(supplier.email)}" maxlength="254"></td>
      <td><input class="input supplier-phone" value="${escapeHtml(supplier.phone || "")}" maxlength="50"></td>
      <td><input class="input supplier-departments" value="${escapeHtml(supplier.departments.join(", "))}" placeholder="IT, Finance"></td>
      <td><select class="input supplier-active">
        <option value="true" ${supplier.active ? "selected" : ""}>Active</option>
        <option value="false" ${supplier.active ? "" : "selected"}>Inactive</option>
      </select></td>
      <td>
        <button class="btn btn-sm btn-primary" data-act="saveSupplier" data-id="${supplier.id}">Save</button>
        ${supplier.active ? `<button class="btn btn-sm" data-act="deactivateSupplier" data-id="${supplier.id}">Deactivate</button>` : ""}
      </td>
    </tr>`).join("");
  setBody(body(), pageHead("Suppliers", "Maintain supplier contact details and assign each supplier to one or more departments.") +
    dataTable(["Supplier", "Email", "Phone", "Departments", "Status", "Actions"], rows, "No suppliers yet.") +
    formCard("Add a supplier", [
      field("sName", "Supplier name", textInput("sName", { required: true })),
      field("sEmail", "Email (add when available)", textInput("sEmail", { type: "email" })),
      field("sPhone", "Phone (optional)", textInput("sPhone")),
      field("sDepartments", "Departments (comma-separated)", textInput("sDepartments", { required: true, placeholder: "IT, Finance" })),
    ].join(""), "Add supplier", "supplierForm") +
    `<p class="hint">Deactivated suppliers are retained in the database for history and can be reactivated by editing their details.</p>`);

  wireActions(body(), {
    saveSupplier: async (button) => {
      const row = button.closest("tr");
      await api.put(`/suppliers/${button.dataset.id}`, {
        name: row.querySelector(".supplier-name").value.trim(),
        email: row.querySelector(".supplier-email").value.trim(),
        phone: row.querySelector(".supplier-phone").value.trim() || null,
        departments: row.querySelector(".supplier-departments").value.split(",").map((value) => value.trim()).filter(Boolean),
        active: row.querySelector(".supplier-active").value === "true",
      });
      return "Supplier updated.";
    },
    deactivateSupplier: async (button) => {
      if (!window.confirm("Deactivate this supplier? It will be retained but will no longer receive requests.")) {
        throw new Error("Deactivation cancelled.");
      }
      await api.delete(`/suppliers/${button.dataset.id}`);
      return "Supplier deactivated.";
    },
  }, renderSuppliers);

  onFormSubmit(document.getElementById("supplierForm"), async (data) => {
    await api.post("/suppliers/", {
      name: data.get("sName").trim(),
      email: data.get("sEmail").trim(),
      phone: data.get("sPhone").trim() || null,
      departments: data.get("sDepartments").split(",").map((value) => value.trim()).filter(Boolean),
    });
    return "Supplier added.";
  }, renderSuppliers);
}

async function renderAudit() {
  const logs = await api.get("/audit-logs");
  const rows = logs.map((l) => `<tr>
      <td>${formatDate(l.created_at)}</td>
      <td>${escapeHtml(l.actor_role || "System")}</td>
      <td>${escapeHtml(l.action)}</td>
      <td>${escapeHtml(l.entity)}${l.entity_id ? ` #${l.entity_id}` : ""}</td>
      <td class="item-sub">${escapeHtml(l.details || "")}</td>
    </tr>`).join("");
  setBody(body(), pageHead("Audit log", "Recorded actions across requisitions and administration.") +
    dataTable(["When", "Actor", "Action", "Entity", "Details"], rows, "No audit entries yet."));
}

const PAGES = {
  dashboard: { title: "Admin dashboard", render: renderDashboard },
  requisitions: { title: "Requisitions", render: renderRequisitions },
  inventory: { title: "Inventory", render: renderInventory },
  suppliers: { title: "Suppliers", render: renderSuppliers },
  users: { title: "Users", render: renderUsers },
  audit: { title: "Audit log", render: renderAudit },
};

(async () => {
  const key = document.body.dataset.page;
  const page = PAGES[key];
  if (!page) {
    location.href = "dashboard.html";
    return;
  }
  const me = await loadCurrentStaff();
  if (!me) return;
  if (me.role !== "ADMIN") {
    location.href = roleHome(me.role);
    return;
  }
  renderShell(key, page.title, ADMIN_NAV, "ADMIN PORTAL");
  try {
    await page.render();
  } catch (error) {
    flash("error", error.message);
  }
})();
