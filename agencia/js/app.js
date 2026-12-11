const state = {
  currentUser: window.CURRENT_USER || null,
  appointments: [],
  users: []
};

const toastEl = document.getElementById("toast");
const appointmentsBody = document.getElementById("appointmentsBody");
const appointmentForm = document.getElementById("appointmentForm");
const fechaInput = document.getElementById("fecha");
const searchInput = document.getElementById("searchInput");
const statusFilter = document.getElementById("statusFilter");
const rubroFilter = document.getElementById("rubroFilter");
const dateFromFilter = document.getElementById("dateFromFilter");
const dateToFilter = document.getElementById("dateToFilter");
const scopeFilter = document.getElementById("scopeFilter");
const exportCsvBtn = document.getElementById("exportCsvBtn");
const backupDbBtn = document.getElementById("backupDbBtn");

const editModal = document.getElementById("editModal");
const closeEditModalBtn = document.getElementById("closeEditModalBtn");
const editAppointmentForm = document.getElementById("editAppointmentForm");

const userModal = document.getElementById("userModal");
const openUserModalBtn = document.getElementById("openUserModalBtn");
const closeUserModalBtn = document.getElementById("closeUserModalBtn");
const createUserForm = document.getElementById("createUserForm");

const navItems = document.querySelectorAll(".nav-item[data-view]");
const viewPanels = document.querySelectorAll(".view-panel");
const viewTitle = document.getElementById("viewTitle");
const viewSubtitle = document.getElementById("viewSubtitle");

const VIEW_META = {
  appointments: {
    title: "Citas y Captación de Empresas",
    subtitle: "Registra prospectos, filtra por estado o fecha y contacta por WhatsApp"
  },
  analytics: {
    title: "Rendimiento y Embudo Comercial",
    subtitle: "Distribución por estado de seguimiento y rubro de empresa"
  },
  users: {
    title: "Gestión de Usuarios y Roles",
    subtitle: "Administra cuentas de captadores y administradores del sistema"
  }
};

function showToast(msg) {
  toastEl.textContent = msg;
  toastEl.classList.add("show");
  setTimeout(() => toastEl.classList.remove("show"), 2800);
}

function escapeHtml(value) {
  return String(value || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function formatPhoneForWA(rawPhone) {
  let digits = (rawPhone || "").replace(/\D/g, "");
  if (digits.startsWith("0") && digits.length === 11) {
    digits = "58" + digits.slice(1);
  }
  return digits;
}

function buildWhatsAppUrl(item) {
  const phone = formatPhoneForWA(item.telefono);
  const serviceText = item.servicio ? ` (${item.servicio})` : "";
  const text = `Hola ${item.nombre}, te escribimos de nuestro equipo de marketing (${item.creado_por || "Agencia"}) por ${item.empresa} (${item.rubro})${serviceText} respecto a la cita programada el ${item.fecha} a las ${item.hora}.`;
  return `https://wa.me/${phone}?text=${encodeURIComponent(text)}`;
}

function switchView(viewName) {
  navItems.forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.view === viewName);
  });
  viewPanels.forEach((panel) => {
    panel.classList.toggle("active", panel.id === `view-${viewName}`);
  });
  const meta = VIEW_META[viewName] || VIEW_META.appointments;
  viewTitle.textContent = meta.title;
  viewSubtitle.textContent = meta.subtitle;

  if (viewName === "analytics") {
    renderAnalytics();
  }
  if (viewName === "users" && state.currentUser.rol === "Administrador") {
    fetchUsers();
  }
}

navItems.forEach((btn) => {
  btn.addEventListener("click", () => switchView(btn.dataset.view));
});

async function fetchAppointments() {
  const res = await fetch("/api/appointments");
  if (res.status === 401) {
    window.location.href = "/login";
    return;
  }
  state.appointments = await res.json();
  updateKpis();
  renderAppointments();
  if (document.getElementById("view-analytics").classList.contains("active")) {
    renderAnalytics();
  }
}

async function fetchUsers() {
  if (state.currentUser.rol !== "Administrador") return;
  const res = await fetch("/api/users");
  if (!res.ok) return;
  state.users = await res.json();
  renderUsersTable();
}

function updateKpis() {
  const total = state.appointments.length;
  const pending = state.appointments.filter(
    (a) => a.estado === "Agendado" || a.estado === "Contactado"
  ).length;
  const proposals = state.appointments.filter((a) => a.estado === "Propuesta").length;
  const closed = state.appointments.filter((a) => a.estado === "Cerrado").length;
  const mine = state.appointments.filter(
    (a) => Number(a.user_id) === Number(state.currentUser.id)
  ).length;
  const convRate = total > 0 ? Math.round((closed / total) * 100) : 0;

  document.getElementById("kpiTotal").textContent = total;
  document.getElementById("kpiPending").textContent = pending;
  document.getElementById("kpiProposals").textContent = proposals;
  document.getElementById("kpiClosed").textContent = closed;
  document.getElementById("kpiClosedSub").textContent = `${convRate}% de conversión`;
  document.getElementById("kpiMine").textContent = mine;
}

function getFilteredAppointments() {
  const q = searchInput.value.trim().toLowerCase();
  const st = statusFilter.value;
  const rb = rubroFilter.value;
  const dFrom = dateFromFilter.value;
  const dTo = dateToFilter.value;
  const scope = scopeFilter ? scopeFilter.value : "mine";

  return state.appointments.filter((item) => {
    const scopeOk =
      state.currentUser.rol !== "Administrador" ||
      scope === "all" ||
      Number(item.user_id) === Number(state.currentUser.id);
    const statusOk = st === "all" || item.estado === st;
    const rubroOk = rb === "all" || item.rubro === rb;
    const fromOk = !dFrom || item.fecha >= dFrom;
    const toOk = !dTo || item.fecha <= dTo;
    const queryOk =
      !q ||
      (item.nombre || "").toLowerCase().includes(q) ||
      (item.empresa || "").toLowerCase().includes(q) ||
      (item.rubro || "").toLowerCase().includes(q) ||
      (item.servicio || "").toLowerCase().includes(q) ||
      (item.correo || "").toLowerCase().includes(q) ||
      (item.telefono || "").toLowerCase().includes(q) ||
      (item.creado_por || "").toLowerCase().includes(q);

    return scopeOk && statusOk && rubroOk && fromOk && toOk && queryOk;
  });
}

function renderAppointments() {
  const rows = getFilteredAppointments();
  if (rows.length === 0) {
    appointmentsBody.innerHTML = `<tr><td colspan="6" class="empty-cell">No se encontraron citas con los filtros seleccionados.</td></tr>`;
    return;
  }

  const statuses = ["Agendado", "Contactado", "Propuesta", "Cerrado", "Descartado"];

  appointmentsBody.innerHTML = rows
    .map((item) => {
      const opts = statuses
        .map((s) => `<option value="${s}" ${item.estado === s ? "selected" : ""}>${s}</option>`)
        .join("");

      const canDelete =
        state.currentUser.rol === "Administrador" ||
        Number(item.user_id) === Number(state.currentUser.id);

      return `
        <tr>
          <td>
            <div class="lead-title">${escapeHtml(item.nombre)}</div>
            <div class="lead-company">${escapeHtml(item.empresa)}</div>
            <span class="pill pill-rubro">${escapeHtml(item.rubro)}</span>
            ${item.servicio ? `<span class="pill pill-rubro">${escapeHtml(item.servicio)}</span>` : ""}
          </td>
          <td>
            <div><strong>${escapeHtml(item.telefono)}</strong></div>
            <div style="font-size:0.78rem; color:#64748b;">${escapeHtml(item.correo)}</div>
            ${item.notas ? `<div style="font-size:0.76rem; color:#475569; margin-top:0.2rem;"><em>${escapeHtml(item.notas)}</em></div>` : ""}
          </td>
          <td>
            <div><strong>${escapeHtml(item.fecha)}</strong></div>
            <div>${escapeHtml(item.hora)}</div>
          </td>
          <td>
            <select class="status-select status-${escapeHtml(item.estado)}" onchange="updateStatus(${item.id}, this.value)">
              ${opts}
            </select>
          </td>
          <td>
            <span class="pill pill-user">${escapeHtml(item.creado_por || "Asesor")}</span>
          </td>
          <td>
            <div class="row-actions">
              <a class="btn-xs btn-wa" href="${buildWhatsAppUrl(item)}" target="_blank" rel="noopener">WhatsApp</a>
              <button type="button" class="btn-xs btn-edit" onclick="openEditModal(${item.id})">Editar</button>
              ${canDelete ? `<button type="button" class="btn-xs btn-del" onclick="deleteAppointment(${item.id})">Borrar</button>` : ""}
            </div>
          </td>
        </tr>
      `;
    })
    .join("");
}

function renderBars(containerId, countsMap, total) {
  const el = document.getElementById(containerId);
  const entries = Object.entries(countsMap).sort((a, b) => b[1] - a[1]);
  if (!entries.length || total === 0) {
    el.innerHTML = `<p style="color:#64748b; font-size:0.86rem;">Sin datos disponibles todavía.</p>`;
    return;
  }
  el.innerHTML = entries
    .map(([label, count]) => {
      const pct = Math.round((count / total) * 100);
      return `
        <div class="bar-row">
          <div class="bar-label">
            <span>${escapeHtml(label)}</span>
            <span>${count} (${pct}%)</span>
          </div>
          <div class="bar-track">
            <div class="bar-fill" style="width:${pct}%;"></div>
          </div>
        </div>
      `;
    })
    .join("");
}

function renderAnalytics() {
  const total = state.appointments.length;
  const byStatus = {};
  const byRubro = {};

  state.appointments.forEach((a) => {
    byStatus[a.estado] = (byStatus[a.estado] || 0) + 1;
    byRubro[a.rubro] = (byRubro[a.rubro] || 0) + 1;
  });

  renderBars("statusBreakdown", byStatus, total);
  renderBars("rubroBreakdown", byRubro, total);
}

function renderUsersTable() {
  const tbody = document.getElementById("usersTableBody");
  if (!tbody) return;
  if (!state.users.length) {
    tbody.innerHTML = `<tr><td colspan="5" class="empty-cell">No hay usuarios registrados.</td></tr>`;
    return;
  }

  tbody.innerHTML = state.users
    .map((u) => {
      const isSelf = Number(u.id) === Number(state.currentUser.id);
      const statusBadge = u.activo
        ? `<span class="pill pill-active">Activo</span>`
        : `<span class="pill pill-inactive">Inactivo</span>`;

      const toggleBtn = !isSelf
        ? `<button type="button" class="btn-xs btn-edit" onclick="toggleUserActive(${u.id}, ${u.activo ? 0 : 1})">${u.activo ? "Desactivar" : "Activar"}</button>`
        : `<span style="font-size:0.75rem; color:#64748b;">Sesión actual</span>`;

      return `
        <tr>
          <td><strong>${escapeHtml(u.nombre)}</strong></td>
          <td>${escapeHtml(u.correo)}</td>
          <td><span class="pill pill-user">${escapeHtml(u.rol)}</span></td>
          <td>${statusBadge}</td>
          <td>${toggleBtn}</td>
        </tr>
      `;
    })
    .join("");
}

window.toggleUserActive = async function (userId, nextActive) {
  const res = await fetch(`/api/users/${userId}/active`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ activo: Boolean(nextActive) })
  });
  if (res.ok) {
    showToast("Estado de usuario actualizado");
    await fetchUsers();
  } else {
    const err = await res.json();
    showToast(err.error || "No se pudo actualizar el usuario");
  }
};

window.updateStatus = async function (id, estado) {
  const res = await fetch(`/api/appointments/${id}/status`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ estado })
  });
  if (res.ok) {
    showToast(`Estado actualizado a ${estado}`);
    await fetchAppointments();
  } else {
    const err = await res.json();
    showToast(err.error || "Error al actualizar estado");
  }
};

window.openEditModal = function (id) {
  const item = state.appointments.find((a) => Number(a.id) === Number(id));
  if (!item) return;

  document.getElementById("editId").value = item.id;
  document.getElementById("editNombre").value = item.nombre;
  document.getElementById("editEmpresa").value = item.empresa;
  document.getElementById("editRubro").value = item.rubro;
  document.getElementById("editServicio").value = item.servicio || "Marketing 360°";
  document.getElementById("editEstado").value = item.estado;
  document.getElementById("editCorreo").value = item.correo;
  document.getElementById("editTelefono").value = item.telefono;
  document.getElementById("editFecha").value = item.fecha;
  document.getElementById("editHora").value = item.hora;
  document.getElementById("editNotas").value = item.notas || "";

  editModal.classList.add("active");
};

window.deleteAppointment = async function (id) {
  const res = await fetch(`/api/appointments/${id}`, { method: "DELETE" });
  if (res.ok) {
    showToast("Cita eliminada");
    await fetchAppointments();
  } else {
    const err = await res.json();
    showToast(err.error || "No se pudo eliminar la cita");
  }
};

if (openUserModalBtn && userModal) {
  openUserModalBtn.addEventListener("click", () => userModal.classList.add("active"));
  closeUserModalBtn.addEventListener("click", () => userModal.classList.remove("active"));
  userModal.addEventListener("click", (e) => {
    if (e.target === userModal) userModal.classList.remove("active");
  });

  createUserForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const payload = {
      nombre: document.getElementById("newUserName").value.trim(),
      correo: document.getElementById("newUserEmail").value.trim(),
      password: document.getElementById("newUserPassword").value,
      rol: document.getElementById("newUserRole").value
    };

    const res = await fetch("/api/users", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });

    if (res.ok) {
      createUserForm.reset();
      userModal.classList.remove("active");
      showToast("Usuario creado con éxito");
      await fetchUsers();
    } else {
      const err = await res.json();
      showToast(err.error || "Error al crear usuario");
    }
  });
}

if (closeEditModalBtn && editModal) {
  closeEditModalBtn.addEventListener("click", () => editModal.classList.remove("active"));
  editModal.addEventListener("click", (e) => {
    if (e.target === editModal) editModal.classList.remove("active");
  });

  editAppointmentForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const id = document.getElementById("editId").value;
    const payload = {
      nombre: document.getElementById("editNombre").value.trim(),
      empresa: document.getElementById("editEmpresa").value.trim(),
      rubro: document.getElementById("editRubro").value,
      servicio: document.getElementById("editServicio").value,
      estado: document.getElementById("editEstado").value,
      correo: document.getElementById("editCorreo").value.trim(),
      telefono: document.getElementById("editTelefono").value.trim(),
      fecha: document.getElementById("editFecha").value,
      hora: document.getElementById("editHora").value,
      notas: document.getElementById("editNotas").value.trim()
    };

    const res = await fetch(`/api/appointments/${id}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });

    if (res.ok) {
      editModal.classList.remove("active");
      showToast("Cita actualizada");
      await fetchAppointments();
    } else {
      const err = await res.json();
      showToast(err.error || "Error al guardar cambios");
    }
  });
}

appointmentForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const payload = {
    nombre: document.getElementById("nombre").value.trim(),
    empresa: document.getElementById("empresa").value.trim(),
    rubro: document.getElementById("rubro").value,
    servicio: document.getElementById("servicio").value,
    estado: document.getElementById("estado").value,
    correo: document.getElementById("correo").value.trim(),
    telefono: document.getElementById("telefono").value.trim(),
    fecha: document.getElementById("fecha").value,
    hora: document.getElementById("hora").value,
    notas: document.getElementById("notas").value.trim()
  };

  const res = await fetch("/api/appointments", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload)
  });

  if (res.ok) {
    appointmentForm.reset();
    fechaInput.value = new Date().toISOString().split("T")[0];
    showToast("Cita registrada en SQLite");
    await fetchAppointments();
  } else {
    const err = await res.json();
    showToast(err.error || "Error al guardar cita");
  }
});

exportCsvBtn.addEventListener("click", () => {
  const params = new URLSearchParams();
  if (statusFilter.value !== "all") params.set("estado", statusFilter.value);
  if (rubroFilter.value !== "all") params.set("rubro", rubroFilter.value);
  if (dateFromFilter.value) params.set("from", dateFromFilter.value);
  if (dateToFilter.value) params.set("to", dateToFilter.value);
  if (scopeFilter && scopeFilter.value) params.set("scope", scopeFilter.value);
  if (searchInput.value.trim()) params.set("q", searchInput.value.trim());
  window.location.href = `/api/appointments/export?${params.toString()}`;
});

if (backupDbBtn) {
  backupDbBtn.addEventListener("click", () => {
    window.location.href = "/api/database/backup";
  });
}

[searchInput, statusFilter, rubroFilter, dateFromFilter, dateToFilter, scopeFilter].forEach((el) => {
  if (el) {
    el.addEventListener("input", renderAppointments);
    el.addEventListener("change", renderAppointments);
  }
});

(async function init() {
  fechaInput.value = new Date().toISOString().split("T")[0];
  await fetchAppointments();
})();
