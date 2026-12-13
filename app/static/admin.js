(() => {
  const STAFF_TOKEN_KEY = "santa_revolver_staff_token";

  const authShell = document.getElementById("admin-auth-shell");
  const loginCard = document.getElementById("admin-login-card");
  const forbiddenCard = document.getElementById("admin-forbidden-card");
  const consoleEl = document.getElementById("admin-console");

  const loginForm = document.getElementById("admin-login-form");
  const loginErrorEl = document.getElementById("admin-login-error");
  const loginEmailInput = document.getElementById("admin-login-email");
  const loginPasswordInput = document.getElementById("admin-login-password");
  const forbiddenEmailEl = document.getElementById("admin-forbidden-email");
  const goScreenBtn = document.getElementById("btn-go-screen");

  const campaignSelect = document.getElementById("campaign-select");
  const campaignEmojiEl = document.getElementById("admin-campaign-emoji");
  const campaignMetaEl = document.getElementById("admin-campaign-meta");
  const currentEmailEl = document.getElementById("admin-current-email");
  const linkStageScreen = document.getElementById("link-stage-screen");
  const linkAttendeePage = document.getElementById("link-attendee-page");

  const toastContainer = document.getElementById("toast-container");

  let currentUser = null;
  let campaigns = [];
  let activeSlug = document.body.dataset.defaultCampaign || "cloud-day-ai-pro";
  let lastExportDownloadUrl = "";
  let lastExportFilename = "";

  function getAuthToken() {
    return localStorage.getItem(STAFF_TOKEN_KEY) || "";
  }

  function setAuthToken(token) {
    if (token) {
      localStorage.setItem(STAFF_TOKEN_KEY, token);
    } else {
      localStorage.removeItem(STAFF_TOKEN_KEY);
    }
  }

  function escapeHtml(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;")
      .replace(/`/g, "&#96;");
  }

  function sanitizeUrl(rawUrl, fallback = "") {
    const trimmed = String(rawUrl == null ? "" : rawUrl).trim();
    if (!trimmed || !/^https?:\/\//i.test(trimmed)) {
      return fallback;
    }
    try {
      const parsed = new URL(trimmed);
      if (parsed.protocol === "http:" || parsed.protocol === "https:") {
        return parsed.href;
      }
    } catch (_) {
      return fallback;
    }
    return fallback;
  }

  function extractErrorMessage(data, fallback) {
    if (!data) return fallback;
    if (typeof data.detail === "string" && data.detail) return data.detail;
    if (Array.isArray(data.detail) && data.detail.length > 0) {
      return data.detail.map((d) => d.msg || JSON.stringify(d)).join("; ");
    }
    if (typeof data.message === "string" && data.message) return data.message;
    return fallback;
  }

  function showToast(message, variant = "default") {
    const toast = document.createElement("div");
    toast.className = `toast${variant === "success" ? " toast-success" : variant === "error" ? " toast-error" : ""}`;
    toast.textContent = message;
    toastContainer.appendChild(toast);
    setTimeout(() => {
      toast.remove();
    }, 3600);
  }

  function formatDate(iso) {
    if (!iso) return "—";
    const dt = new Date(iso);
    if (Number.isNaN(dt.getTime())) return iso;
    return dt.toLocaleString("en-US", {
      month: "short",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit"
    });
  }

  async function apiRequest(path, options = {}) {
    const headers = Object.assign({ "Content-Type": "application/json" }, options.headers || {});
    const token = getAuthToken();
    if (token) {
      headers["Authorization"] = `Bearer ${token}`;
    }

    const response = await fetch(path, Object.assign({}, options, { headers }));
    let payload = null;
    try {
      payload = await response.json();
    } catch (_) {
      payload = null;
    }

    if (!response.ok) {
      const error = new Error(extractErrorMessage(payload, `Request failed (${response.status})`));
      error.status = response.status;
      error.code = payload && payload.code ? payload.code : "";
      throw error;
    }
    return payload;
  }

  function showLoginView(errorMsg = "") {
    consoleEl.style.display = "none";
    authShell.style.display = "flex";
    forbiddenCard.style.display = "none";
    loginCard.style.display = "block";
    if (errorMsg) {
      loginErrorEl.textContent = errorMsg;
      loginErrorEl.style.display = "block";
    } else {
      loginErrorEl.style.display = "none";
    }
  }

  function showForbiddenView(user) {
    consoleEl.style.display = "none";
    authShell.style.display = "flex";
    loginCard.style.display = "none";
    forbiddenCard.style.display = "block";
    forbiddenEmailEl.textContent = user ? user.email : "";
    goScreenBtn.style.display = user && user.is_screen_admin ? "inline-flex" : "none";
  }

  function showConsoleView() {
    authShell.style.display = "none";
    consoleEl.style.display = "flex";
    currentEmailEl.textContent = currentUser ? currentUser.email : "";
  }

  function getSelectedCampaign() {
    return campaigns.find((c) => c.slug === activeSlug) || campaigns[0] || null;
  }

  function updateCampaignHeader() {
    const camp = getSelectedCampaign();
    if (camp) {
      campaignEmojiEl.textContent = camp.logo_emoji || "🎁";
      campaignMetaEl.textContent = `${camp.name} · /c/${camp.slug}`;
      const domainLabel = camp.allowed_email_domain ? `@${camp.allowed_email_domain}` : "Any email domain";
      document.getElementById("kpi-domain-meta").textContent = `Domain rule: ${domainLabel}`;
    }
    linkStageScreen.href = `/screen/${encodeURIComponent(activeSlug)}`;
    linkAttendeePage.href = `/c/${encodeURIComponent(activeSlug)}`;
  }

  // ==========================================
  // Data Loaders
  // ==========================================

  async function loadCampaigns() {
    campaigns = await apiRequest("/api/v1/campaigns");
    campaignSelect.replaceChildren();
    campaigns.forEach((c) => {
      const opt = document.createElement("option");
      opt.value = c.slug;
      opt.textContent = `${c.logo_emoji || "🎁"} ${c.name} (${c.slug})`;
      campaignSelect.appendChild(opt);
    });

    if (campaigns.length > 0) {
      const exists = campaigns.some((c) => c.slug === activeSlug);
      if (!exists) {
        activeSlug = campaigns[0].slug;
      }
      campaignSelect.value = activeSlug;
    }
    updateCampaignHeader();
  }

  async function loadStats() {
    const stats = await apiRequest(`/api/v1/campaigns/${encodeURIComponent(activeSlug)}/stats`);

    const activeAvail = Number(stats.active_available) || 0;
    const activeTotal = Number(stats.active_total) || 0;
    const activeClaimed = Number(stats.active_claimed) || 0;
    const reservedAvail = Number(stats.reserved_available) || 0;
    const reservedTotal = Number(stats.reserved_total) || 0;
    const totalVouchers = Number(stats.total_vouchers) || 0;
    const claimedAttendees = Number(stats.total_claimed_attendees) || 0;

    const activePct = activeTotal > 0 ? Math.round((activeAvail / activeTotal) * 100) : 0;
    const reservedPct = reservedTotal > 0 ? Math.round((reservedAvail / reservedTotal) * 100) : 0;
    const claimedPct = totalVouchers > 0 ? Math.round((claimedAttendees / totalVouchers) * 100) : 0;

    document.getElementById("kpi-active-available").textContent = String(activeAvail);
    document.getElementById("kpi-active-meta").textContent =
      `${activeAvail} available · ${activeClaimed} claimed of ${activeTotal} active`;
    const activeBar = document.getElementById("kpi-active-bar");
    activeBar.style.width = `${activePct}%`;
    const isLowStock = activeTotal > 0 && activePct <= 15;
    activeBar.classList.toggle("is-low", isLowStock);

    const activeBadge = document.getElementById("kpi-active-badge");
    activeBadge.textContent = activeAvail === 0 ? "Exhausted" : isLowStock ? "Low Stock" : "Live";
    activeBadge.className = `badge ${activeAvail === 0 || isLowStock ? "badge-danger" : "badge-active"}`;

    document.getElementById("kpi-reserved-available").textContent = String(reservedAvail);
    document.getElementById("kpi-reserved-meta").textContent =
      `${reservedAvail} standby of ${reservedTotal} reserved`;
    document.getElementById("kpi-reserved-bar").style.width = `${reservedPct}%`;

    document.getElementById("kpi-claimed-total").textContent = String(claimedAttendees);
    document.getElementById("kpi-claimed-meta").textContent =
      `${claimedPct}% of ${totalVouchers} total vouchers distributed`;
    document.getElementById("kpi-claimed-bar").style.width = `${claimedPct}%`;

    document.getElementById("kpi-total-vouchers").textContent = String(totalVouchers);
    document.getElementById("kpi-campaign-slug").textContent = stats.campaign_slug;
  }

  async function loadVouchers() {
    const q = document.getElementById("voucher-search-q").value.trim();
    const status = document.getElementById("voucher-search-status").value;
    const sortBy = document.getElementById("voucher-search-sort").value || "id";

    const params = new URLSearchParams({
      campaign_slug: activeSlug,
      sort_by: sortBy
    });
    if (q) params.set("q", q);
    if (status) params.set("status", status);

    const tbody = document.getElementById("vouchers-table-body");
    try {
      const items = await apiRequest(`/api/v1/admin/vouchers?${params.toString()}`);
      document.getElementById("voucher-count-badge").textContent = `${items.length} results`;

      if (!items.length) {
        tbody.innerHTML = `<tr><td colspan="6" class="empty-cell">No vouchers matched your filter.</td></tr>`;
        return;
      }

      tbody.innerHTML = items
        .map((v) => {
          const isClaimed = Boolean(v.assigned_to);
          const badgeClass = isClaimed
            ? "badge-claimed"
            : v.status === "reserved"
              ? "badge-reserved"
              : "badge-active";
          const statusLabel = isClaimed ? "claimed" : v.status;
          const safeUrl = sanitizeUrl(v.coupon_url, "");
          const urlCell = safeUrl
            ? `<a class="url-truncate mono-cell" href="${escapeHtml(safeUrl)}" target="_blank" rel="noopener noreferrer" title="${escapeHtml(safeUrl)}">${escapeHtml(safeUrl)}</a>`
            : `<span class="url-truncate mono-cell" title="${escapeHtml(v.coupon_url)}">${escapeHtml(v.coupon_url)}</span>`;

          return `
            <tr>
              <td class="mono-cell">${escapeHtml(v.id)}</td>
              <td class="mono-cell"><strong>${escapeHtml(v.code)}</strong></td>
              <td><span class="badge ${badgeClass}">${escapeHtml(statusLabel)}</span></td>
              <td>${v.assigned_to ? escapeHtml(v.assigned_to) : '<span style="color:#94a3b8;">Unassigned</span>'}</td>
              <td>${escapeHtml(formatDate(v.assigned_at))}</td>
              <td>${urlCell}</td>
            </tr>
          `;
        })
        .join("");
    } catch (err) {
      tbody.innerHTML = `<tr><td colspan="6" class="empty-cell">${escapeHtml(err.message)}</td></tr>`;
    }
  }

  async function loadClaims() {
    const email = document.getElementById("claims-search-email").value.trim();
    const params = new URLSearchParams({ campaign_slug: activeSlug });
    if (email) params.set("email", email);

    const tbody = document.getElementById("claims-table-body");
    try {
      const items = await apiRequest(`/api/v1/admin/claims?${params.toString()}`);
      document.getElementById("claims-count-badge").textContent = `${items.length} claims`;

      if (!items.length) {
        tbody.innerHTML = `<tr><td colspan="6" class="empty-cell">No claims recorded for this filter.</td></tr>`;
        return;
      }

      tbody.innerHTML = items
        .map((c) => {
          const safeUrl = sanitizeUrl(c.coupon_url, "");
          const urlCell = safeUrl
            ? `<a class="url-truncate mono-cell" href="${escapeHtml(safeUrl)}" target="_blank" rel="noopener noreferrer">${escapeHtml(safeUrl)}</a>`
            : `<span class="url-truncate mono-cell">${escapeHtml(c.coupon_url)}</span>`;
          return `
          <tr>
            <td class="mono-cell">#${escapeHtml(c.id)}</td>
            <td><strong>${escapeHtml(c.email)}</strong></td>
            <td class="mono-cell">${escapeHtml(c.voucher_id)}</td>
            <td>${escapeHtml(formatDate(c.claimed_at))}</td>
            <td>${urlCell}</td>
            <td>
              <button type="button" class="btn btn-outline-danger btn-sm btn-row-reset" data-email="${escapeHtml(c.email)}">
                Reset
              </button>
            </td>
          </tr>
        `;
        })
        .join("");

      tbody.querySelectorAll(".btn-row-reset").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const targetEmail = btn.dataset.email;
          if (!targetEmail) return;
          await performAttendeeReset(targetEmail);
        });
      });
    } catch (err) {
      tbody.innerHTML = `<tr><td colspan="6" class="empty-cell">${escapeHtml(err.message)}</td></tr>`;
    }
  }

  async function loadAdmins() {
    const tbody = document.getElementById("admins-table-body");
    try {
      const admins = await apiRequest("/api/v1/admin/users");
      if (!admins.length) {
        tbody.innerHTML = `<tr><td colspan="4" class="empty-cell">No screen admins configured.</td></tr>`;
        return;
      }

      tbody.innerHTML = admins
        .map(
          (a) => `
          <tr>
            <td><strong>${escapeHtml(a.email)}</strong></td>
            <td><span class="badge ${a.role === "admin" ? "badge-active" : "badge-reserved"}">${escapeHtml(a.role)}</span></td>
            <td>${escapeHtml(formatDate(a.added_at))}</td>
            <td>
              <button type="button" class="btn btn-outline-danger btn-sm btn-remove-admin" data-email="${escapeHtml(a.email)}">
                Remove
              </button>
            </td>
          </tr>
        `
        )
        .join("");

      tbody.querySelectorAll(".btn-remove-admin").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const email = btn.dataset.email;
          try {
            await apiRequest(`/api/v1/admin/users/${encodeURIComponent(email)}`, { method: "DELETE" });
            showToast(`Removed ${email} from whitelist.`, "success");
            await loadAdmins();
          } catch (err) {
            showToast(err.message, "error");
          }
        });
      });
    } catch (err) {
      tbody.innerHTML = `<tr><td colspan="4" class="empty-cell">${escapeHtml(err.message)}</td></tr>`;
    }
  }

  async function loadWebhooks() {
    const tbody = document.getElementById("webhooks-table-body");
    try {
      const items = await apiRequest(`/api/v1/webhooks?campaign_slug=${encodeURIComponent(activeSlug)}`);
      if (!items.length) {
        tbody.innerHTML = `<tr><td colspan="5" class="empty-cell">No webhooks configured for this campaign.</td></tr>`;
        return;
      }

      tbody.innerHTML = items
        .map(
          (w) => `
          <tr>
            <td><strong>${escapeHtml(w.name)}</strong></td>
            <td><span class="url-truncate mono-cell" title="${escapeHtml(w.url)}">${escapeHtml(w.url)}</span></td>
            <td class="mono-cell">${escapeHtml(w.event_type)}</td>
            <td><span class="badge ${w.enabled ? "badge-claimed" : "badge-disabled"}">${w.enabled ? "Enabled" : "Disabled"}</span></td>
            <td style="white-space: nowrap;">
              <button type="button" class="btn btn-secondary btn-sm btn-fill-webhook-test" style="margin-top: 0; margin-right: 0.35rem;" data-url="${escapeHtml(w.url)}">
                Test
              </button>
              <button type="button" class="btn btn-outline-danger btn-sm btn-delete-webhook" data-id="${escapeHtml(w.id)}">
                Delete
              </button>
            </td>
          </tr>
        `
        )
        .join("");

      tbody.querySelectorAll(".btn-fill-webhook-test").forEach((btn) => {
        btn.addEventListener("click", () => {
          document.getElementById("webhook-test-url").value = btn.dataset.url || "";
          document.getElementById("webhook-test-url").focus();
        });
      });

      tbody.querySelectorAll(".btn-delete-webhook").forEach((btn) => {
        btn.addEventListener("click", async () => {
          try {
            await apiRequest(`/api/v1/webhooks/${encodeURIComponent(btn.dataset.id)}`, { method: "DELETE" });
            showToast("Webhook deleted.", "success");
            await loadWebhooks();
          } catch (err) {
            showToast(err.message, "error");
          }
        });
      });
    } catch (err) {
      tbody.innerHTML = `<tr><td colspan="5" class="empty-cell">${escapeHtml(err.message)}</td></tr>`;
    }
  }

  async function refreshAllDashboardData() {
    updateCampaignHeader();
    await Promise.all([loadStats(), loadVouchers(), loadClaims(), loadAdmins(), loadWebhooks()]);
  }

  // ==========================================
  // Operational Actions
  // ==========================================

  async function performAttendeeReset(email) {
    const feedback = document.getElementById("reset-feedback");
    try {
      const res = await apiRequest("/api/v1/admin/reset", {
        method: "POST",
        body: JSON.stringify({
          campaign_slug: activeSlug,
          email: email.trim()
        })
      });
      feedback.textContent = `Reset claim for ${res.email}. Recycled ${res.released_vouchers} voucher(s) back to active pool.`;
      feedback.className = "notice-banner notice-success";
      feedback.style.display = "block";
      showToast(`Reset ${res.email} (${res.released_vouchers} voucher recycled).`, "success");
      await Promise.all([loadStats(), loadVouchers(), loadClaims()]);
    } catch (err) {
      feedback.textContent = err.message;
      feedback.className = "notice-banner notice-error";
      feedback.style.display = "block";
      showToast(err.message, "error");
    }
  }

  function parseBulkUrls(rawText) {
    const lines = rawText.split(/\r?\n/);
    const urls = [];
    for (const rawLine of lines) {
      const line = rawLine.trim();
      if (!line) continue;
      if (/^https?:\/\//i.test(line)) {
        urls.push(line);
        continue;
      }
      const cols = line.split(",").map((c) => c.trim().replace(/^"|"$/g, ""));
      const httpCol = cols.find((c) => /^https?:\/\//i.test(c));
      if (httpCol) {
        urls.push(httpCol);
      } else if (!/^(url|coupon_url|code|link)$/i.test(cols[0])) {
        urls.push(cols[0]);
      }
    }
    return urls;
  }

  async function triggerAuthenticatedDownload(downloadUrl, filename) {
    if (!String(downloadUrl || "").startsWith("/api/v1/exports/download?")) {
      throw new Error("Invalid export download path.");
    }
    const response = await fetch(downloadUrl, {
      headers: { Authorization: `Bearer ${getAuthToken()}` }
    });
    if (!response.ok) {
      throw new Error(`Export download failed (${response.status})`);
    }
    const blob = await response.blob();
    const objectUrl = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = objectUrl;
    link.download = filename || "export.csv";
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(objectUrl), 1500);
  }

  async function runExport(format) {
    try {
      const res = await apiRequest("/api/v1/exports", {
        method: "POST",
        body: JSON.stringify({
          campaign_slug: activeSlug,
          format
        })
      });
      lastExportDownloadUrl = res.download_url;
      lastExportFilename = res.filename;

      const box = document.getElementById("export-result-box");
      document.getElementById("export-result-text").textContent =
        `Generated ${res.filename} (${res.row_count} claim row${res.row_count === 1 ? "" : "s"}).`;
      box.style.display = "block";

      await triggerAuthenticatedDownload(res.download_url, res.filename);
      showToast(`Downloaded ${res.filename}.`, "success");
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  // ==========================================
  // Event Bindings
  // ==========================================

  // Auth Events
  loginForm.addEventListener("submit", async (evt) => {
    evt.preventDefault();
    loginErrorEl.style.display = "none";
    try {
      const data = await apiRequest("/api/v1/auth/login", {
        method: "POST",
        body: JSON.stringify({
          email: loginEmailInput.value.trim(),
          password: loginPasswordInput.value
        })
      });
      setAuthToken(data.access_token);
      currentUser = data.user;
      await enterConsoleIfAuthorized();
    } catch (err) {
      showLoginView(err.message || "Sign-in failed.");
    }
  });

  document.getElementById("btn-fill-admin").addEventListener("click", () => {
    loginEmailInput.value = "organizer@gmail.com";
    loginPasswordInput.value = "organizer-demo-pass";
  });

  function signOut() {
    setAuthToken("");
    currentUser = null;
    showLoginView();
  }

  document.getElementById("btn-forbidden-signout").addEventListener("click", signOut);
  document.getElementById("btn-console-logout").addEventListener("click", signOut);

  // Navigation Tabs
  document.querySelectorAll(".admin-tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const tab = btn.dataset.tab;
      document.querySelectorAll(".admin-tab-btn").forEach((b) => b.classList.remove("is-active"));
      document.querySelectorAll(".admin-tab-panel").forEach((p) => p.classList.remove("is-active"));
      btn.classList.add("is-active");
      const panel = document.getElementById(`tab-${tab}`);
      if (panel) panel.classList.add("is-active");
    });
  });

  // Campaign Switch & Refresh
  campaignSelect.addEventListener("change", async () => {
    activeSlug = campaignSelect.value;
    await refreshAllDashboardData();
  });

  document.getElementById("btn-refresh-all").addEventListener("click", async () => {
    try {
      await refreshAllDashboardData();
      showToast("Dashboard refreshed.", "success");
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  // Release Reserved Pool
  document.querySelectorAll("[data-release-preset]").forEach((chip) => {
    chip.addEventListener("click", () => {
      document.getElementById("release-count-input").value = chip.dataset.releasePreset;
    });
  });

  document.getElementById("release-form").addEventListener("submit", async (evt) => {
    evt.preventDefault();
    const count = parseInt(document.getElementById("release-count-input").value, 10);
    const feedback = document.getElementById("release-feedback");
    try {
      const res = await apiRequest(`/api/v1/campaigns/${encodeURIComponent(activeSlug)}/release`, {
        method: "POST",
        body: JSON.stringify({ count })
      });
      feedback.textContent = `Released ${res.released} of ${res.requested} requested vouchers. Active available: ${res.active_available}, Reserved remaining: ${res.reserved_available}.`;
      feedback.className = "notice-banner notice-success";
      feedback.style.display = "block";
      showToast(`Released ${res.released} voucher(s) into active pool.`, "success");
      await Promise.all([loadStats(), loadVouchers()]);
    } catch (err) {
      feedback.textContent = err.message;
      feedback.className = "notice-banner notice-error";
      feedback.style.display = "block";
      showToast(err.message, "error");
    }
  });

  // Reset Attendee Form
  document.getElementById("reset-attendee-form").addEventListener("submit", async (evt) => {
    evt.preventDefault();
    const emailInput = document.getElementById("reset-email-input");
    await performAttendeeReset(emailInput.value);
    emailInput.value = "";
  });

  // Voucher Search & Claims Filter
  document.getElementById("voucher-search-form").addEventListener("submit", (evt) => {
    evt.preventDefault();
    loadVouchers();
  });
  document.getElementById("voucher-search-status").addEventListener("change", loadVouchers);
  document.getElementById("voucher-search-sort").addEventListener("change", loadVouchers);

  document.getElementById("claims-search-form").addEventListener("submit", (evt) => {
    evt.preventDefault();
    loadClaims();
  });

  // Bulk Import
  document.getElementById("import-file-input").addEventListener("change", (evt) => {
    const file = evt.target.files && evt.target.files[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      document.getElementById("import-urls-input").value = String(reader.result || "");
    };
    reader.readAsText(file);
  });

  document.getElementById("import-form").addEventListener("submit", async (evt) => {
    evt.preventDefault();
    const urls = parseBulkUrls(document.getElementById("import-urls-input").value);
    const activeLimit = parseInt(document.getElementById("import-active-limit").value, 10) || 0;
    const feedback = document.getElementById("import-feedback");

    if (!urls.length) {
      feedback.textContent = "Please paste at least one voucher URL to import.";
      feedback.className = "notice-banner notice-error";
      feedback.style.display = "block";
      return;
    }

    try {
      const res = await apiRequest("/api/v1/admin/vouchers/import", {
        method: "POST",
        body: JSON.stringify({
          campaign_slug: activeSlug,
          urls,
          active_limit: activeLimit
        })
      });
      feedback.textContent = `Imported ${res.imported_total} vouchers (${res.active_count} active, ${res.reserved_count} reserved) into ${res.campaign_slug}.`;
      feedback.className = "notice-banner notice-success";
      feedback.style.display = "block";
      showToast(`Imported ${res.imported_total} vouchers.`, "success");
      await Promise.all([loadStats(), loadVouchers()]);
    } catch (err) {
      feedback.textContent = err.message;
      feedback.className = "notice-banner notice-error";
      feedback.style.display = "block";
      showToast(err.message, "error");
    }
  });

  // Exports
  document.getElementById("btn-export-csv").addEventListener("click", () => runExport("csv"));
  document.getElementById("btn-export-json").addEventListener("click", () => runExport("json"));
  document.getElementById("btn-download-last-export").addEventListener("click", async () => {
    if (!lastExportDownloadUrl) return;
    try {
      await triggerAuthenticatedDownload(lastExportDownloadUrl, lastExportFilename);
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  // Admin Whitelist Add
  document.getElementById("admin-user-add-form").addEventListener("submit", async (evt) => {
    evt.preventDefault();
    const emailEl = document.getElementById("admin-add-email");
    const roleEl = document.getElementById("admin-add-role");
    try {
      const created = await apiRequest("/api/v1/admin/users", {
        method: "POST",
        body: JSON.stringify({
          email: emailEl.value.trim(),
          role: roleEl.value
        })
      });
      emailEl.value = "";
      showToast(`Added ${created.email} (${created.role}).`, "success");
      await loadAdmins();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  // Webhooks Create & Test
  document.getElementById("webhook-create-form").addEventListener("submit", async (evt) => {
    evt.preventDefault();
    const nameEl = document.getElementById("webhook-name-input");
    const urlEl = document.getElementById("webhook-url-input");
    const eventEl = document.getElementById("webhook-event-input");
    const enabledEl = document.getElementById("webhook-enabled-input");
    try {
      await apiRequest("/api/v1/webhooks", {
        method: "POST",
        body: JSON.stringify({
          campaign_slug: activeSlug,
          name: nameEl.value.trim(),
          url: urlEl.value.trim(),
          event_type: eventEl.value,
          enabled: enabledEl.checked
        })
      });
      nameEl.value = "";
      urlEl.value = "";
      showToast("Webhook added.", "success");
      await loadWebhooks();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  document.getElementById("webhook-test-form").addEventListener("submit", async (evt) => {
    evt.preventDefault();
    const resultEl = document.getElementById("webhook-test-result");
    resultEl.style.display = "block";
    resultEl.innerHTML = `<div class="notice-banner notice-info" style="margin-bottom: 0;">Sending test notification...</div>`;
    try {
      const res = await apiRequest("/api/v1/webhooks/test", {
        method: "POST",
        body: JSON.stringify({
          url: document.getElementById("webhook-test-url").value.trim(),
          message: document.getElementById("webhook-test-message").value.trim()
        })
      });
      const statusLabel = res.status_code != null ? `HTTP ${res.status_code}` : "No HTTP response";
      resultEl.innerHTML = `
        <div class="notice-banner ${res.ok ? "notice-success" : "notice-warning"}" style="margin-bottom: 0;">
          <strong>${res.ok ? "Delivered" : "Delivery Failed"} (${escapeHtml(statusLabel)})</strong>
          <div class="code-output">${escapeHtml(res.response_preview || "(empty response body)")}</div>
        </div>
      `;
    } catch (err) {
      resultEl.innerHTML = `<div class="notice-banner notice-error" style="margin-bottom: 0;">${escapeHtml(err.message)}</div>`;
    }
  });

  // Receipt HTML Template Live Preview
  document.getElementById("receipt-preview-form").addEventListener("submit", async (evt) => {
    evt.preventDefault();
    const outputEl = document.getElementById("receipt-preview-output");
    const rawEl = document.getElementById("receipt-preview-raw");
    try {
      const res = await apiRequest("/api/v1/exports/preview-receipt", {
        method: "POST",
        body: JSON.stringify({
          campaign_slug: activeSlug,
          template_source: document.getElementById("receipt-template-input").value,
          sample_email: document.getElementById("receipt-sample-email").value.trim(),
          sample_coupon_url: document.getElementById("receipt-sample-url").value.trim()
        })
      });
      const renderedHtml = res.rendered_html || "";
      const previewFrame = document.createElement("iframe");
      previewFrame.setAttribute("sandbox", "");
      previewFrame.setAttribute("title", "Rendered receipt preview");
      previewFrame.style.width = "100%";
      previewFrame.style.minHeight = "200px";
      previewFrame.style.border = "0";
      previewFrame.style.background = "#ffffff";
      previewFrame.style.borderRadius = "8px";
      previewFrame.srcdoc =
        "<!DOCTYPE html><html><head><meta charset=\"UTF-8\"><style>" +
        "body{font-family:Inter,-apple-system,BlinkMacSystemFont,sans-serif;margin:16px;color:#1e293b;line-height:1.5;}" +
        ".receipt{border:1px solid #e2e8f0;border-radius:8px;padding:16px;}" +
        ".receipt h3{margin:0 0 10px;color:#1a73e8;}" +
        ".receipt p{margin:4px 0;font-size:14px;}" +
        "a{color:#1a73e8;}" +
        "</style></head><body>" +
        renderedHtml +
        "</body></html>";
      outputEl.replaceChildren(previewFrame);
      rawEl.textContent = renderedHtml;
      rawEl.style.display = "block";
      showToast("Receipt preview rendered.", "success");
    } catch (err) {
      outputEl.innerHTML = `<div class="notice-banner notice-error" style="margin-bottom: 0;">${escapeHtml(err.message)}</div>`;
      rawEl.style.display = "none";
    }
  });

  // New Campaign Modal
  const newCampaignModal = document.getElementById("new-campaign-modal");
  function toggleNewCampaignModal(open) {
    newCampaignModal.classList.toggle("is-open", open);
  }

  document.getElementById("btn-open-new-campaign").addEventListener("click", () => toggleNewCampaignModal(true));
  document.getElementById("btn-close-campaign-modal").addEventListener("click", () => toggleNewCampaignModal(false));
  document.getElementById("btn-cancel-campaign-modal").addEventListener("click", () => toggleNewCampaignModal(false));
  newCampaignModal.addEventListener("click", (evt) => {
    if (evt.target === newCampaignModal) toggleNewCampaignModal(false);
  });

  document.getElementById("new-campaign-form").addEventListener("submit", async (evt) => {
    evt.preventDefault();
    try {
      const created = await apiRequest("/api/v1/campaigns", {
        method: "POST",
        body: JSON.stringify({
          slug: document.getElementById("new-camp-slug").value.trim(),
          name: document.getElementById("new-camp-name").value.trim(),
          logo_emoji: document.getElementById("new-camp-emoji").value.trim() || "🎁",
          subtitle: document.getElementById("new-camp-subtitle").value.trim(),
          official_url: document.getElementById("new-camp-official").value.trim(),
          footer_text: document.getElementById("new-camp-footer").value.trim(),
          allowed_email_domain: document.getElementById("new-camp-domain").value.trim(),
          step_seconds: parseInt(document.getElementById("new-camp-step").value, 10) || 30,
          screen_timeout_minutes: parseInt(document.getElementById("new-camp-timeout").value, 10) || 15,
          low_stock_threshold_pct: parseInt(document.getElementById("new-camp-threshold").value, 10) || 10
        })
      });
      activeSlug = created.slug;
      toggleNewCampaignModal(false);
      document.getElementById("new-campaign-form").reset();
      showToast(`Created campaign "${created.name}".`, "success");
      await loadCampaigns();
      await refreshAllDashboardData();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  // ==========================================
  // Bootstrap
  // ==========================================

  async function enterConsoleIfAuthorized() {
    if (!currentUser) {
      showLoginView();
      return;
    }
    if (currentUser.role !== "admin") {
      showForbiddenView(currentUser);
      return;
    }
    showConsoleView();
    try {
      await loadCampaigns();
      await refreshAllDashboardData();
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function init() {
    const token = getAuthToken();
    if (!token) {
      showLoginView();
      return;
    }
    try {
      currentUser = await apiRequest("/api/v1/auth/me");
      await enterConsoleIfAuthorized();
    } catch (_) {
      setAuthToken("");
      currentUser = null;
      showLoginView();
    }
  }

  init();
})();
