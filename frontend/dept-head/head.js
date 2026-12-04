const HEAD_NAV = [
  { key: "dashboard", label: "Dashboard", href: "dashboard.html", icon: "home" },
  { key: "profile", label: "Manage profile", href: "../staff/manage-profile.html", icon: "user" },
];

const headBody = () => document.getElementById("pageBody");

function headDecisionItems(items) {
  return items.map((item) => `<div class="head-decision-item">
      <div class="item-name">${escapeHtml(item.item_name || "Unknown item")} × ${Number(item.quantity_requested)}</div>
      <label class="item-sub"><input type="checkbox" data-head-accept="${item.id}"> Accept this item</label>
      <input class="input" data-head-reason="${item.id}" maxlength="255" required
        aria-label="Reason for declining this item" placeholder="Required reason if declined">
    </div>`).join("");
}

async function renderHeadDashboard() {
  const reqs = await api.get("/requisitions/");
  const pending = reqs.filter((r) => r.status === "PENDING_HEAD");
  const row = (r, withActions) => `<tr>
      <td class="ref">${procurementRef(r)}</td>
      <td>${escapeHtml(r.staff_name || "")}</td>
      <td>${withActions ? headDecisionItems(r.items) : requestItemsCell(r.items)}</td>
      <td><div>${escapeHtml(r.required_for || "")}</div><div class="item-sub">${escapeHtml(r.request_reason || "")}</div></td>
      <td>${formatDate(r.created_at)}</td>
      <td>${statusPill(r.status)}</td>
      ${withActions ? `<td>
        <button class="btn btn-sm btn-primary" data-act="decide" data-id="${r.id}">Save item decisions</button>
      </td>` : ""}
    </tr>`;

  setBody(headBody(), pageHead("Department requests", `Requests from ${session.user()?.department || "your department"}.`) +
    `<div class="stats">
      ${statCard("Awaiting your approval", pending.length, "Pending head sign-off", "clock")}
      ${statCard("All department requests", reqs.length, "Newest first", "list")}
    </div>
    <h2 class="section-title">Pending your approval</h2>
    ${dataTable(["Request ID", "Staff", "Requested items", "Purpose / specifications", "Date", "Status", "Action"],
      pending.map((r) => row(r, true)).join(""), "Nothing waiting for your approval.")}
    <h2 class="section-title">All department requests</h2>
    ${dataTable(["Request ID", "Staff", "Requested items", "Purpose / specifications", "Date", "Status"],
      reqs.map((r) => row(r, false)).join(""), "No requests from your department yet.")}`);

  wireActions(headBody(), {
    decide: async (btn) => {
      const row = btn.closest("tr");
      const decisions = [...row.querySelectorAll("[data-head-accept]")].map((checkbox) => {
        const reason = row.querySelector(`[data-head-reason="${checkbox.dataset.headAccept}"]`);
        return {
          requisition_item_id: Number(checkbox.dataset.headAccept),
          accepted: checkbox.checked,
          reason: checkbox.checked ? null : reason.value.trim(),
        };
      });
      if (!decisions.length || decisions.some((item) => !item.accepted && !item.reason)) {
        throw new Error("Accept each item or enter a reason for every declined item.");
      }
      const req = await api.put(`/requisitions/${btn.dataset.id}/sign-head`, { items: decisions });
      const supplierStatus = req.supplier_notification_status
        ? ` ${req.supplier_notification_status}`
        : "";
      return `Department Head decisions saved. ${req.status === "PENDING_ADMIN" ? "Accepted items sent for Admin approval." : "All items were declined."}${supplierStatus}`;
    },
  }, renderHeadDashboard);

  headBody().querySelectorAll("[data-head-accept]").forEach((checkbox) => {
    checkbox.addEventListener("change", () => {
      const reason = headBody().querySelector(`[data-head-reason="${checkbox.dataset.headAccept}"]`);
      reason.disabled = checkbox.checked;
      reason.required = !checkbox.checked;
      if (checkbox.checked) reason.value = "";
    });
  });
}

(async () => {
  const me = await loadCurrentStaff();
  if (!me) return;
  if (me.role !== "DEPT_HEAD") {
    location.href = roleHome(me.role);
    return;
  }
  renderShell("dashboard", "Department head dashboard", HEAD_NAV, "DEPARTMENT HEAD PORTAL");
  try {
    await renderHeadDashboard();
  } catch (error) {
    flash("error", error.message);
  }
})();
