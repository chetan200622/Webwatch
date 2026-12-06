/* WebWatch Frontend Dashboard Controller */

const state = {
    currentView: "overview",
    dashboardData: null,
    charts: {
        overviewResponse: null,
        overviewAvailability: null,
        analyticsResponse: null,
        analyticsAvailability: null,
        individualHistory: null,
    },
    refreshTimer: null,
};

const VIEW_TITLES = {
    overview: "Overview",
    monitors: "Website Monitors",
    analytics: "Analytics",
    incidents: "Incident Logs",
    notifications: "Notifications",
};

const LINE_COLORS = [
    "#4f46e5",
    "#0ea5e9",
    "#16a34a",
    "#d97706",
    "#dc2626",
    "#7c3aed",
];

document.addEventListener("DOMContentLoaded", () => {
    bindNavigation();
    bindModals();
    bindActions();
    refreshIcons();
    fetchDashboard();
    state.refreshTimer = setInterval(fetchDashboard, 10000);
});

function refreshIcons() {
    if (typeof lucide !== "undefined" && typeof lucide.createIcons === "function") {
        lucide.createIcons();
    }
}

function bindNavigation() {
    const navButtons = document.querySelectorAll(".nav-item[data-view]");
    navButtons.forEach((btn) => {
        btn.addEventListener("click", () => {
            switchView(btn.dataset.view);
            closeMobileSidebar();
        });
    });

    const headerNotifBtn = document.getElementById("header-notifications-btn");
    if (headerNotifBtn) {
        headerNotifBtn.addEventListener("click", () => switchView("notifications"));
    }

    const mobileBtn = document.getElementById("mobile-menu-btn");
    const backdrop = document.getElementById("sidebar-backdrop");
    if (mobileBtn) {
        mobileBtn.addEventListener("click", openMobileSidebar);
    }
    if (backdrop) {
        backdrop.addEventListener("click", closeMobileSidebar);
    }
}

function openMobileSidebar() {
    document.getElementById("sidebar").classList.add("open");
    document.getElementById("sidebar-backdrop").classList.remove("hidden");
}

function closeMobileSidebar() {
    document.getElementById("sidebar").classList.remove("open");
    document.getElementById("sidebar-backdrop").classList.add("hidden");
}

function switchView(viewName) {
    if (!VIEW_TITLES[viewName]) return;
    state.currentView = viewName;

    document.querySelectorAll(".nav-item[data-view]").forEach((btn) => {
        btn.classList.toggle("active", btn.dataset.view === viewName);
    });

    document.querySelectorAll(".view-section").forEach((sec) => {
        sec.classList.toggle("active", sec.id === `view-${viewName}`);
    });

    const summarySec = document.getElementById("summary-section");
    if (summarySec) {
        const showSummary = viewName === "overview" || viewName === "analytics";
        summarySec.classList.toggle("hidden", !showSummary);
    }

    document.getElementById("page-title").textContent = VIEW_TITLES[viewName];

    if (state.dashboardData) {
        renderCharts(state.dashboardData);
    }
}

function bindModals() {
    const openAddBtn = document.getElementById("open-add-modal-btn");
    if (openAddBtn) {
        openAddBtn.addEventListener("click", () => {
            document.getElementById("add-website-form").reset();
            hideAddFormError();
            openModal("add-website-modal");
            document.getElementById("website-name-input").focus();
        });
    }

    document.querySelectorAll("[data-close-modal]").forEach((el) => {
        el.addEventListener("click", () => closeModal(el.dataset.closeModal));
    });

    document.addEventListener("keydown", (event) => {
        if (event.key === "Escape") {
            closeModal("add-website-modal");
            closeModal("history-modal");
        }
    });

    const addForm = document.getElementById("add-website-form");
    if (addForm) {
        addForm.addEventListener("submit", handleAddWebsiteSubmit);
    }
}

function openModal(modalId) {
    const modal = document.getElementById(modalId);
    if (modal) modal.classList.remove("hidden");
}

function closeModal(modalId) {
    const modal = document.getElementById(modalId);
    if (modal) modal.classList.add("hidden");
}

function bindActions() {
    const checkAllBtn = document.getElementById("check-all-btn");
    const monitorsCheckAllBtn = document.getElementById("monitors-check-all-btn");
    if (checkAllBtn) checkAllBtn.addEventListener("click", handleCheckAll);
    if (monitorsCheckAllBtn) monitorsCheckAllBtn.addEventListener("click", handleCheckAll);

    const searchInput = document.getElementById("monitor-search-input");
    if (searchInput) {
        searchInput.addEventListener("input", () => {
            if (state.dashboardData) {
                renderMonitorsTables(state.dashboardData.monitors);
            }
        });
    }
}

async function fetchDashboard() {
    try {
        const res = await fetch("/api/dashboard", { cache: "no-store" });
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const data = await res.json();
        state.dashboardData = data;
        renderDashboard(data);
    } catch (err) {
        updateSystemStatus(false, "Connection Error");
    }
}

function renderDashboard(data) {
    const { summary, monitors, incidents, notifications } = data;

    updateSystemStatus(
        Boolean(summary.scheduler_running),
        summary.scheduler_running ? "Monitoring Active (60s)" : "Scheduler Stopped"
    );

    renderSummaryCards(summary);
    renderMonitorsTables(monitors);
    renderAnalyticsTable(monitors);
    renderIncidentsTable(incidents);
    renderNotifications(notifications);
    renderBadges(incidents, notifications);
    renderCharts(data);
    refreshIcons();
}

function updateSystemStatus(isActive, label) {
    const pill = document.getElementById("system-status-pill");
    const text = document.getElementById("system-status-text");
    if (!pill || !text) return;

    pill.classList.remove("status-pill-neutral", "status-pill-active", "status-pill-warning");
    pill.classList.add(isActive ? "status-pill-active" : "status-pill-warning");
    text.textContent = label;
}

function renderSummaryCards(summary) {
    document.getElementById("card-total-websites").textContent = summary.total_websites ?? 0;
    document.getElementById("card-online-websites").textContent = summary.online_websites ?? 0;
    document.getElementById("card-offline-websites").textContent = summary.offline_websites ?? 0;

    document.getElementById("card-average-uptime").textContent =
        summary.average_uptime !== null && summary.average_uptime !== undefined
            ? `${summary.average_uptime.toFixed(2)}%`
            : "Not Checked";

    document.getElementById("card-average-response").textContent =
        summary.average_response_time !== null && summary.average_response_time !== undefined
            ? `${Math.round(summary.average_response_time)} ms`
            : "Not Checked";
}

function renderBadges(incidents, notifications) {
    const openIncidents = incidents.filter((i) => i.status === "Open").length;
    const incBadge = document.getElementById("sidebar-incident-count");
    if (incBadge) {
        incBadge.textContent = openIncidents;
        incBadge.classList.toggle("hidden", openIncidents === 0);
    }

    const notifCount = notifications.length;
    const sideNotif = document.getElementById("sidebar-notification-count");
    const headNotif = document.getElementById("header-notification-badge");
    if (sideNotif) {
        sideNotif.textContent = notifCount;
        sideNotif.classList.toggle("hidden", notifCount === 0);
    }
    if (headNotif) {
        headNotif.textContent = notifCount > 99 ? "99+" : notifCount;
        headNotif.classList.toggle("hidden", notifCount === 0);
    }
}

function statusBadgeHtml(status) {
    const map = {
        Online: "badge-online",
        Offline: "badge-offline",
        Warning: "badge-warning",
    };
    const cls = map[status] || "badge-neutral";
    return `<span class="status-badge ${cls}"><span class="status-dot"></span>${escapeHtml(status || "Not Checked")}</span>`;
}

function buildMonitorRowsHtml(monitors) {
    if (!monitors || monitors.length === 0) {
        return `<tr><td colspan="8" class="empty-state">No websites registered yet. Click "Add Website" to start monitoring.</td></tr>`;
    }

    return monitors
        .map((m) => {
            const codeDisplay = m.http_status_code !== null && m.http_status_code !== undefined
                ? escapeHtml(String(m.http_status_code))
                : "—";
            const rtDisplay = m.response_time !== null && m.response_time !== undefined
                ? `${Math.round(m.response_time)} ms`
                : "—";
            const uptimeDisplay = m.uptime_percentage !== null && m.uptime_percentage !== undefined
                ? `${m.uptime_percentage.toFixed(2)}%`
                : "Not Checked";
            const lastChecked = m.last_checked_at ? formatTimestamp(m.last_checked_at) : "Not Checked";

            return `
                <tr>
                    <td>
                        <button class="website-name-btn" data-action="history" data-id="${m.id}">
                            ${escapeHtml(m.name)}
                        </button>
                    </td>
                    <td>
                        <a class="url-link" href="${escapeHtml(m.url)}" target="_blank" rel="noopener noreferrer">
                            ${escapeHtml(m.url)}
                        </a>
                    </td>
                    <td>${statusBadgeHtml(m.current_status)}</td>
                    <td>${codeDisplay}</td>
                    <td>${rtDisplay}</td>
                    <td><strong>${uptimeDisplay}</strong></td>
                    <td>${lastChecked}</td>
                    <td>
                        <div class="action-group">
                            <button class="btn btn-secondary btn-sm" data-action="check" data-id="${m.id}">
                                Check Now
                            </button>
                            <button class="btn btn-secondary btn-sm" data-action="history" data-id="${m.id}">
                                History
                            </button>
                            <button class="btn btn-danger-ghost btn-sm" data-action="delete" data-id="${m.id}" data-name="${escapeHtml(m.name)}">
                                Remove
                            </button>
                        </div>
                    </td>
                </tr>
            `;
        })
        .join("");
}

function renderMonitorsTables(monitors) {
    const overviewTbody = document.getElementById("overview-monitors-tbody");
    const monitorsTbody = document.getElementById("monitors-tbody");

    if (overviewTbody) {
        overviewTbody.innerHTML = buildMonitorRowsHtml(monitors);
        bindTableActions(overviewTbody);
    }

    if (monitorsTbody) {
        const query = (document.getElementById("monitor-search-input")?.value || "")
            .trim()
            .toLowerCase();
        const filtered = query
            ? monitors.filter(
                  (m) =>
                      m.name.toLowerCase().includes(query) ||
                      m.url.toLowerCase().includes(query)
              )
            : monitors;
        monitorsTbody.innerHTML = buildMonitorRowsHtml(filtered);
        bindTableActions(monitorsTbody);
    }
}

function bindTableActions(container) {
    container.querySelectorAll("button[data-action]").forEach((btn) => {
        btn.addEventListener("click", async () => {
            const id = Number(btn.dataset.id);
            const action = btn.dataset.action;

            if (action === "check") {
                await handleCheckSingle(id, btn);
            } else if (action === "history") {
                await openHistoryModal(id);
            } else if (action === "delete") {
                await handleDeleteMonitor(id, btn.dataset.name);
            }
        });
    });
}

function renderAnalyticsTable(monitors) {
    const tbody = document.getElementById("analytics-tbody");
    if (!tbody) return;

    if (!monitors || monitors.length === 0) {
        tbody.innerHTML = `<tr><td colspan="7" class="empty-state">Add websites to view per-monitor analytics.</td></tr>`;
        return;
    }

    tbody.innerHTML = monitors
        .map((m) => {
            const uptimeDisplay =
                m.uptime_percentage !== null && m.uptime_percentage !== undefined
                    ? `${m.uptime_percentage.toFixed(2)}%`
                    : "Not Checked";
            const latestRt =
                m.response_time !== null && m.response_time !== undefined
                    ? `${Math.round(m.response_time)} ms`
                    : "—";
            const avgRt =
                m.average_response_time !== null && m.average_response_time !== undefined
                    ? `${Math.round(m.average_response_time)} ms`
                    : "—";

            return `
                <tr>
                    <td><strong>${escapeHtml(m.name)}</strong></td>
                    <td>${statusBadgeHtml(m.current_status)}</td>
                    <td>${m.successful_checks} / ${m.total_checks}</td>
                    <td><strong>${uptimeDisplay}</strong></td>
                    <td>${latestRt}</td>
                    <td>${avgRt}</td>
                    <td>
                        <button class="btn btn-secondary btn-sm" data-analytics-history="${m.id}">
                            View History
                        </button>
                    </td>
                </tr>
            `;
        })
        .join("");

    tbody.querySelectorAll("button[data-analytics-history]").forEach((btn) => {
        btn.addEventListener("click", () => {
            openHistoryModal(Number(btn.dataset.analyticsHistory));
        });
    });
}

function renderIncidentsTable(incidents) {
    const tbody = document.getElementById("incidents-tbody");
    if (!tbody) return;

    if (!incidents || incidents.length === 0) {
        tbody.innerHTML = `<tr><td colspan="5" class="empty-state">No downtime incidents recorded. All monitored websites are healthy.</td></tr>`;
        return;
    }

    tbody.innerHTML = incidents
        .map((inc) => {
            const badgeClass = inc.status === "Open" ? "badge-offline" : "badge-online";
            return `
                <tr>
                    <td>
                        <div><strong>${escapeHtml(inc.monitor_name)}</strong></div>
                        <div class="modal-subtitle">${escapeHtml(inc.monitor_url)}</div>
                    </td>
                    <td><span class="status-badge ${badgeClass}">${escapeHtml(inc.status)}</span></td>
                    <td>${formatTimestamp(inc.downtime_start)}</td>
                    <td>${inc.recovery_time ? formatTimestamp(inc.recovery_time) : "Ongoing"}</td>
                    <td>${formatDuration(inc.downtime_duration)}</td>
                </tr>
            `;
        })
        .join("");
}

function renderNotifications(notifications) {
    const list = document.getElementById("notifications-list");
    if (!list) return;

    if (!notifications || notifications.length === 0) {
        list.innerHTML = `<div class="empty-state">No notifications yet. Alerts appear here when a website goes offline or recovers.</div>`;
        return;
    }

    list.innerHTML = notifications
        .map((n) => {
            let iconName = "alert-circle";
            let iconCls = "notif-downtime";
            if (n.notification_type === "recovery") {
                iconName = "check-circle-2";
                iconCls = "notif-recovery";
            } else if (n.notification_type === "warning") {
                iconName = "alert-triangle";
                iconCls = "notif-warning";
            }

            return `
                <div class="notification-item">
                    <div class="notif-icon ${iconCls}">
                        <i data-lucide="${iconName}"></i>
                    </div>
                    <div class="notif-body">
                        <div class="notif-title">${escapeHtml(n.monitor_name)}</div>
                        <div class="notif-message">${escapeHtml(n.message)}</div>
                    </div>
                    <div class="notif-time">${formatTimestamp(n.created_at)}</div>
                </div>
            `;
        })
        .join("");
}

function renderCharts(data) {
    if (typeof Chart === "undefined") return;

    renderResponseLineChart(
        "overview-response-chart",
        "overview-response-empty",
        "overviewResponse",
        data.response_history
    );
    renderAvailabilityDoughnut(
        "overview-availability-chart",
        "overview-availability-empty",
        "overviewAvailability",
        data.summary
    );

    if (state.currentView === "analytics") {
        renderResponseLineChart(
            "analytics-response-chart",
            "analytics-response-empty",
            "analyticsResponse",
            data.response_history
        );
        renderAvailabilityDoughnut(
            "analytics-availability-chart",
            "analytics-availability-empty",
            "analyticsAvailability",
            data.summary
        );
    }
}

function renderResponseLineChart(canvasId, emptyId, chartKey, responseHistory) {
    const canvas = document.getElementById(canvasId);
    const emptyEl = document.getElementById(emptyId);
    if (!canvas) return;

    const validSeries = (responseHistory || []).filter(
        (s) => s.points && s.points.some((p) => p.response_time !== null)
    );

    if (validSeries.length === 0) {
        canvas.classList.add("hidden");
        if (emptyEl) emptyEl.classList.remove("hidden");
        if (state.charts[chartKey]) {
            state.charts[chartKey].destroy();
            state.charts[chartKey] = null;
        }
        return;
    }

    canvas.classList.remove("hidden");
    if (emptyEl) emptyEl.classList.add("hidden");

    const maxPoints = Math.max(...validSeries.map((s) => s.points.length));
    const longest = validSeries.reduce((a, b) =>
        a.points.length >= b.points.length ? a : b
    );
    const labels = longest.points.map((p) => formatShortTime(p.checked_at));

    const datasets = validSeries.map((series, idx) => {
        const color = LINE_COLORS[idx % LINE_COLORS.length];
        const padCount = maxPoints - series.points.length;
        const paddedData = [
            ...Array(padCount).fill(null),
            ...series.points.map((p) => p.response_time),
        ];
        return {
            label: series.name,
            data: paddedData,
            borderColor: color,
            backgroundColor: color,
            borderWidth: 2,
            pointRadius: 3,
            tension: 0.25,
            spanGaps: true,
        };
    });

    if (state.charts[chartKey]) {
        state.charts[chartKey].data.labels = labels;
        state.charts[chartKey].data.datasets = datasets;
        state.charts[chartKey].update("none");
        return;
    }

    state.charts[chartKey] = new Chart(canvas.getContext("2d"), {
        type: "line",
        data: { labels, datasets },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            interaction: { mode: "index", intersect: false },
            plugins: {
                legend: { position: "bottom", labels: { boxWidth: 12 } },
            },
            scales: {
                y: {
                    beginAtZero: true,
                    title: { display: true, text: "Response Time (ms)" },
                },
            },
        },
    });
}

function renderAvailabilityDoughnut(canvasId, emptyId, chartKey, summary) {
    const canvas = document.getElementById(canvasId);
    const emptyEl = document.getElementById(emptyId);
    if (!canvas) return;

    const total = summary.total_websites || 0;
    if (total === 0) {
        canvas.classList.add("hidden");
        if (emptyEl) emptyEl.classList.remove("hidden");
        if (state.charts[chartKey]) {
            state.charts[chartKey].destroy();
            state.charts[chartKey] = null;
        }
        return;
    }

    canvas.classList.remove("hidden");
    if (emptyEl) emptyEl.classList.add("hidden");

    const values = [
        summary.online_websites || 0,
        summary.warning_websites || 0,
        summary.offline_websites || 0,
        summary.not_checked_websites || 0,
    ];

    if (state.charts[chartKey]) {
        state.charts[chartKey].data.datasets[0].data = values;
        state.charts[chartKey].update("none");
        return;
    }

    state.charts[chartKey] = new Chart(canvas.getContext("2d"), {
        type: "doughnut",
        data: {
            labels: ["Online", "Warning", "Offline", "Not Checked"],
            datasets: [
                {
                    data: values,
                    backgroundColor: ["#16a34a", "#d97706", "#dc2626", "#94a3b8"],
                    borderWidth: 2,
                    borderColor: "#ffffff",
                },
            ],
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            cutout: "66%",
            plugins: {
                legend: { position: "bottom", labels: { boxWidth: 12 } },
            },
        },
    });
}

async function handleAddWebsiteSubmit(event) {
    event.preventDefault();
    hideAddFormError();

    const nameInput = document.getElementById("website-name-input");
    const urlInput = document.getElementById("website-url-input");
    const submitBtn = document.getElementById("submit-add-website-btn");

    const name = nameInput.value.trim();
    const url = urlInput.value.trim();

    if (!name) {
        showAddFormError("Please enter a website name.");
        return;
    }
    if (!url || (!url.startsWith("http://") && !url.startsWith("https://"))) {
        showAddFormError("Please enter a valid URL starting with http:// or https://.");
        return;
    }

    submitBtn.disabled = true;
    submitBtn.textContent = "Checking & Adding...";

    try {
        const res = await fetch("/api/monitors", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ name, url }),
        });
        const data = await res.json();

        if (!res.ok) {
            showAddFormError(data.error || "Failed to add website.");
            return;
        }

        closeModal("add-website-modal");
        showToast(`Added "${name}" (${data.initial_check?.status || "Checked"})`, "success");
        await fetchDashboard();
    } catch (err) {
        showAddFormError("Network error while adding website.");
    } finally {
        submitBtn.disabled = false;
        submitBtn.textContent = "Add Website";
    }
}

function showAddFormError(message) {
    const el = document.getElementById("add-form-error");
    if (el) {
        el.textContent = message;
        el.classList.remove("hidden");
    }
}

function hideAddFormError() {
    const el = document.getElementById("add-form-error");
    if (el) {
        el.textContent = "";
        el.classList.add("hidden");
    }
}

async function handleCheckSingle(monitorId, buttonEl) {
    const originalText = buttonEl.textContent;
    buttonEl.disabled = true;
    buttonEl.textContent = "Checking...";

    try {
        const res = await fetch(`/api/monitors/${monitorId}/check`, { method: "POST" });
        const data = await res.json();
        if (!res.ok) {
            showToast(data.error || "Failed to run check", "error");
            return;
        }
        showToast(
            `${data.check.name}: ${data.check.status} (${data.check.reason})`,
            data.check.status === "Offline" ? "error" : "success"
        );
        await fetchDashboard();
    } catch (err) {
        showToast("Error executing manual check", "error");
    } finally {
        buttonEl.disabled = false;
        buttonEl.textContent = originalText;
    }
}

async function handleCheckAll() {
    const buttons = [
        document.getElementById("check-all-btn"),
        document.getElementById("monitors-check-all-btn"),
    ].filter(Boolean);

    buttons.forEach((b) => (b.disabled = true));
    try {
        const res = await fetch("/api/monitors/check-all", { method: "POST" });
        const data = await res.json();
        if (!res.ok) throw new Error(data.error || "Check failed");
        showToast(`Checked ${data.checked} website(s)`, "success");
        await fetchDashboard();
    } catch (err) {
        showToast("Failed to check all monitors", "error");
    } finally {
        buttons.forEach((b) => (b.disabled = false));
    }
}

async function handleDeleteMonitor(monitorId, name) {
    if (!window.confirm(`Remove "${name}" from monitoring?`)) {
        return;
    }

    try {
        const res = await fetch(`/api/monitors/${monitorId}`, { method: "DELETE" });
        const data = await res.json();
        if (!res.ok) {
            showToast(data.error || "Failed to remove monitor", "error");
            return;
        }
        showToast(`Removed "${name}"`, "success");
        await fetchDashboard();
    } catch (err) {
        showToast("Error removing monitor", "error");
    }
}

async function openHistoryModal(monitorId) {
    try {
        const res = await fetch(`/api/monitors/${monitorId}/history`, { cache: "no-store" });
        const data = await res.json();
        if (!res.ok) {
            showToast(data.error || "Could not load monitor history", "error");
            return;
        }

        const { monitor, history, incidents } = data;
        document.getElementById("history-modal-title").textContent = monitor.name;
        document.getElementById("history-modal-url").textContent = monitor.url;

        const uptimeText =
            monitor.uptime_percentage !== null && monitor.uptime_percentage !== undefined
                ? `${monitor.uptime_percentage.toFixed(2)}%`
                : "Not Checked";
        const avgRtText =
            monitor.average_response_time !== null && monitor.average_response_time !== undefined
                ? `${Math.round(monitor.average_response_time)} ms`
                : "—";

        document.getElementById("history-stats-row").innerHTML = `
            <div class="history-stat-box">
                <div class="history-stat-label">Current Status</div>
                <div class="history-stat-val">${statusBadgeHtml(monitor.current_status)}</div>
            </div>
            <div class="history-stat-box">
                <div class="history-stat-label">Observed Uptime</div>
                <div class="history-stat-val">${uptimeText}</div>
            </div>
            <div class="history-stat-box">
                <div class="history-stat-label">Avg Response Time</div>
                <div class="history-stat-val">${avgRtText}</div>
            </div>
            <div class="history-stat-box">
                <div class="history-stat-label">Total Checks</div>
                <div class="history-stat-val">${monitor.total_checks}</div>
            </div>
        `;

        const historyTbody = document.getElementById("history-modal-tbody");
        historyTbody.innerHTML =
            history.length === 0
                ? `<tr><td colspan="4" class="empty-state">No checks recorded yet.</td></tr>`
                : history
                      .map(
                          (h) => `
                            <tr>
                                <td>${statusBadgeHtml(h.status)}</td>
                                <td>${h.http_status_code ?? "—"}</td>
                                <td>${h.response_time !== null ? `${Math.round(h.response_time)} ms` : "—"}</td>
                                <td>${formatTimestamp(h.checked_at)}</td>
                            </tr>
                        `
                      )
                      .join("");

        const incTbody = document.getElementById("history-incidents-tbody");
        incTbody.innerHTML =
            incidents.length === 0
                ? `<tr><td colspan="4" class="empty-state">No incidents recorded for this website.</td></tr>`
                : incidents
                      .map(
                          (i) => `
                            <tr>
                                <td><span class="status-badge ${i.status === "Open" ? "badge-offline" : "badge-online"}">${escapeHtml(i.status)}</span></td>
                                <td>${formatTimestamp(i.downtime_start)}</td>
                                <td>${i.recovery_time ? formatTimestamp(i.recovery_time) : "Ongoing"}</td>
                                <td>${formatDuration(i.downtime_duration)}</td>
                            </tr>
                        `
                      )
                      .join("");

        renderIndividualChart(history);
        openModal("history-modal");
    } catch (err) {
        showToast("Failed to load website history", "error");
    }
}

function renderIndividualChart(history) {
    const canvas = document.getElementById("individual-history-chart");
    if (!canvas || typeof Chart === "undefined") return;

    if (state.charts.individualHistory) {
        state.charts.individualHistory.destroy();
        state.charts.individualHistory = null;
    }

    const ordered = [...history].reverse();
    const labels = ordered.map((h) => formatShortTime(h.checked_at));
    const values = ordered.map((h) => h.response_time);

    state.charts.individualHistory = new Chart(canvas.getContext("2d"), {
        type: "line",
        data: {
            labels,
            datasets: [
                {
                    label: "Response Time (ms)",
                    data: values,
                    borderColor: "#4f46e5",
                    backgroundColor: "rgba(79, 70, 229, 0.1)",
                    fill: true,
                    tension: 0.25,
                    pointRadius: 3,
                    spanGaps: true,
                },
            ],
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            scales: {
                y: { beginAtZero: true },
            },
        },
    });
}

function showToast(message, type = "success") {
    const container = document.getElementById("toast-container");
    if (!container) return;

    const toast = document.createElement("div");
    toast.className = `toast toast-${type}`;
    toast.textContent = message;
    container.appendChild(toast);

    setTimeout(() => {
        toast.remove();
    }, 3500);
}

function formatTimestamp(isoString) {
    if (!isoString) return "—";
    const date = new Date(isoString);
    if (Number.isNaN(date.getTime())) return isoString;
    return date.toLocaleString();
}

function formatShortTime(isoString) {
    if (!isoString) return "";
    const date = new Date(isoString);
    if (Number.isNaN(date.getTime())) return isoString;
    return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

function formatDuration(seconds) {
    if (seconds === null || seconds === undefined) return "Ongoing";
    const total = Math.round(seconds);
    if (total < 60) return `${total}s`;
    const mins = Math.floor(total / 60);
    const secs = total % 60;
    if (mins < 60) return `${mins}m ${secs}s`;
    const hours = Math.floor(mins / 60);
    const remMins = mins % 60;
    return `${hours}h ${remMins}m`;
}

function escapeHtml(str) {
    return String(str)
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
}
