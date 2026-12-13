(() => {
  const STAFF_TOKEN_KEY = "santa_revolver_staff_token";

  const logoEl = document.getElementById("screen-logo");
  const titleEl = document.getElementById("screen-title");
  const subtitleEl = document.getElementById("screen-subtitle");
  const footerTextEl = document.getElementById("screen-footer-text");
  const attendeeLinkEl = document.getElementById("screen-attendee-link");
  const stepTimeEl = document.getElementById("step-time");
  const timeoutMinutesDisplay = document.getElementById("timeout-minutes-display");

  const loadingCard = document.getElementById("screen-loading-card");
  const loginCard = document.getElementById("screen-login-card");
  const unauthorizedCard = document.getElementById("screen-unauthorized-card");
  const timeoutCard = document.getElementById("screen-timeout-card");
  const activeCard = document.getElementById("screen-active-card");

  const loginForm = document.getElementById("screen-login-form");
  const loginErrorEl = document.getElementById("screen-login-error");
  const emailInput = document.getElementById("screen-email");
  const passwordInput = document.getElementById("screen-password");
  const unauthorizedEmailEl = document.getElementById("unauthorized-email");
  const adminUserDisplayEl = document.getElementById("admin-user-display");

  const qrContainer = document.getElementById("qrcode");
  const timerBar = document.getElementById("timer-bar");
  const timerSecondsEl = document.getElementById("timer-seconds");
  const passcodeDisplayEl = document.getElementById("passcode-display");
  const windowMetaEl = document.getElementById("screen-window-meta");

  function resolveCampaignSlug() {
    const fromAttr = document.body.dataset.campaignSlug;
    if (fromAttr && fromAttr.trim()) {
      return fromAttr.trim();
    }
    const match = window.location.pathname.match(/^\/screen\/([^/]+)/);
    if (match && match[1]) {
      return decodeURIComponent(match[1]);
    }
    return "cloud-day-ai-pro";
  }

  const campaignSlug = resolveCampaignSlug();

  let campaign = {
    slug: campaignSlug,
    name: titleEl ? titleEl.textContent : "Google AI Pro Trial Redeem",
    logo_emoji: logoEl ? logoEl.textContent : "🎁",
    subtitle: subtitleEl ? subtitleEl.textContent : "",
    footer_text: footerTextEl ? footerTextEl.textContent : "",
    step_seconds: 30,
    screen_timeout_minutes: 15
  };

  let currentUser = null;
  let timerInterval = null;
  let targetExpiryMs = 0;
  let stepDurationMs = 30000;
  let inactivityTimeoutMs = 15 * 60 * 1000;
  let lastActivityTime = Date.now();
  let isFetching = false;
  let isTimedOut = false;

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

  function extractErrorMessage(data, fallback) {
    if (!data) return fallback;
    if (typeof data.detail === "string" && data.detail) return data.detail;
    if (Array.isArray(data.detail) && data.detail.length > 0) {
      return data.detail.map((d) => d.msg || JSON.stringify(d)).join("; ");
    }
    if (typeof data.message === "string" && data.message) return data.message;
    return fallback;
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

  function applyCampaignConfig() {
    if (logoEl) logoEl.textContent = campaign.logo_emoji || "🎁";
    if (titleEl) titleEl.textContent = campaign.name || "Stage Projection";
    if (subtitleEl && campaign.subtitle) subtitleEl.textContent = campaign.subtitle;
    if (footerTextEl && campaign.footer_text) footerTextEl.textContent = campaign.footer_text;
    if (attendeeLinkEl) attendeeLinkEl.href = `/c/${encodeURIComponent(campaign.slug)}`;

    const stepSec = Number(campaign.step_seconds) || 30;
    stepDurationMs = stepSec * 1000;
    if (stepTimeEl) stepTimeEl.textContent = String(stepSec);

    const timeoutMinutes = Number(campaign.screen_timeout_minutes) || 15;
    inactivityTimeoutMs = timeoutMinutes * 60 * 1000;
    if (timeoutMinutesDisplay) timeoutMinutesDisplay.textContent = String(timeoutMinutes);

    document.title = `Stage Projection — ${campaign.name}`;
  }

  function stopTimerLoop() {
    if (timerInterval) {
      clearInterval(timerInterval);
      timerInterval = null;
    }
  }

  function hideAllCards() {
    loadingCard.style.display = "none";
    loginCard.style.display = "none";
    unauthorizedCard.style.display = "none";
    timeoutCard.style.display = "none";
    activeCard.style.display = "none";
  }

  function showLoading() {
    hideAllCards();
    loadingCard.style.display = "flex";
  }

  function showLogin(errorMsg = "") {
    stopTimerLoop();
    hideAllCards();
    if (errorMsg) {
      loginErrorEl.textContent = errorMsg;
      loginErrorEl.style.display = "block";
    } else {
      loginErrorEl.style.display = "none";
      loginErrorEl.textContent = "";
    }
    loginCard.style.display = "flex";
  }

  function showUnauthorized(email) {
    stopTimerLoop();
    hideAllCards();
    unauthorizedEmailEl.textContent = email || "Unknown account";
    unauthorizedCard.style.display = "flex";
  }

  function showTimeout() {
    stopTimerLoop();
    hideAllCards();
    isTimedOut = true;
    qrContainer.replaceChildren();
    passcodeDisplayEl.textContent = "------";
    timeoutCard.style.display = "flex";
  }

  function showActive(email) {
    hideAllCards();
    adminUserDisplayEl.textContent = email || "";
    activeCard.style.display = "flex";
  }

  function recordActivity() {
    if (!isTimedOut) {
      lastActivityTime = Date.now();
    }
  }

  ["mousemove", "mousedown", "keydown", "touchstart", "scroll", "click"].forEach((evt) => {
    window.addEventListener(evt, recordActivity, { passive: true });
  });

  function renderQrCode(claimUrl) {
    qrContainer.replaceChildren();
    if (typeof QRCode === "undefined") {
      qrContainer.textContent = claimUrl;
      return;
    }
    new QRCode(qrContainer, {
      text: claimUrl,
      width: 260,
      height: 260,
      colorDark: "#0f172a",
      colorLight: "#ffffff",
      correctLevel: QRCode.CorrectLevel.M
    });
  }

  function formatPasscode(code) {
    const clean = String(code || "").trim();
    if (clean.length === 6) {
      return `${clean.slice(0, 3)} ${clean.slice(3)}`;
    }
    return clean || "------";
  }

  async function refreshToken() {
    if (isFetching || isTimedOut) return false;
    isFetching = true;
    try {
      const data = await apiRequest(`/api/v1/screen/${encodeURIComponent(campaign.slug)}/token`);
      if (!data || !data.token) {
        throw new Error("Server did not return a valid projection token.");
      }

      const stepSec = Number(data.step_seconds) || Number(campaign.step_seconds) || 30;
      const remSec = Math.max(1, Number(data.remaining_seconds) || stepSec);
      stepDurationMs = stepSec * 1000;
      targetExpiryMs = Date.now() + remSec * 1000;

      if (stepTimeEl) stepTimeEl.textContent = String(stepSec);

      const claimUrl = `${window.location.origin}/c/${encodeURIComponent(campaign.slug)}?token=${encodeURIComponent(data.token)}`;
      renderQrCode(claimUrl);

      passcodeDisplayEl.textContent = formatPasscode(data.passcode);
      if (adminUserDisplayEl && data.admin_email) {
        adminUserDisplayEl.textContent = data.admin_email;
      }
      if (windowMetaEl) {
        windowMetaEl.textContent = data.hourly_window_utc
          ? `UTC rotation window: ${data.hourly_window_utc}`
          : "";
      }
      return true;
    } finally {
      isFetching = false;
    }
  }

  function startTimerLoop() {
    stopTimerLoop();
    timerInterval = setInterval(async () => {
      const now = Date.now();
      if (now - lastActivityTime >= inactivityTimeoutMs) {
        showTimeout();
        return;
      }

      const remainingMs = Math.max(0, targetExpiryMs - now);
      const remainingSec = Math.ceil(remainingMs / 1000);
      const progressPct = Math.min(100, Math.max(0, (remainingMs / stepDurationMs) * 100));

      timerBar.style.width = `${progressPct}%`;
      timerSecondsEl.textContent = `${remainingSec}s remaining`;

      if (remainingMs <= 400 && !isFetching) {
        try {
          await refreshToken();
        } catch (err) {
          console.error("Auto token refresh error:", err);
          if (err.status === 401) {
            setAuthToken("");
            currentUser = null;
            showLogin("Your operator session expired. Please sign in again.");
          } else if (err.status === 403) {
            showUnauthorized(currentUser ? currentUser.email : "");
          }
        }
      }
    }, 100);
  }

  async function startProjection() {
    isTimedOut = false;
    lastActivityTime = Date.now();
    showLoading();
    try {
      await refreshToken();
      showActive(currentUser ? currentUser.email : "");
      startTimerLoop();
    } catch (err) {
      console.error("Projection start error:", err);
      if (err.status === 401) {
        setAuthToken("");
        currentUser = null;
        showLogin("Please sign in with an authorized operator account.");
      } else if (err.status === 403) {
        showUnauthorized(currentUser ? currentUser.email : "");
      } else {
        showLogin(err.message || "Unable to initialize stage projection.");
      }
    }
  }

  function handleLogout() {
    stopTimerLoop();
    setAuthToken("");
    currentUser = null;
    isTimedOut = false;
    qrContainer.replaceChildren();
    passcodeDisplayEl.textContent = "------";
    showLogin();
  }

  // Event bindings
  loginForm.addEventListener("submit", async (evt) => {
    evt.preventDefault();
    const email = emailInput.value.trim();
    const password = passwordInput.value;
    showLoading();
    try {
      const data = await apiRequest("/api/v1/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password })
      });
      setAuthToken(data.access_token);
      currentUser = data.user;
      await startProjection();
    } catch (err) {
      showLogin(err.message || "Sign-in failed. Verify your credentials.");
    }
  });

  document.getElementById("btn-fill-stage").addEventListener("click", () => {
    emailInput.value = "stage@gmail.com";
    passwordInput.value = "stage-demo-pass";
  });

  document.getElementById("btn-fill-org").addEventListener("click", () => {
    emailInput.value = "organizer@gmail.com";
    passwordInput.value = "organizer-demo-pass";
  });

  document.getElementById("btn-switch-account").addEventListener("click", handleLogout);
  document.getElementById("btn-unauthorized-logout").addEventListener("click", handleLogout);
  document.getElementById("btn-admin-logout").addEventListener("click", handleLogout);
  document.getElementById("btn-lock-screen").addEventListener("click", () => {
    showTimeout();
  });
  document.getElementById("btn-resume-projection").addEventListener("click", async () => {
    if (!getAuthToken()) {
      showLogin();
      return;
    }
    await startProjection();
  });

  async function init() {
    showLoading();
    try {
      const data = await apiRequest(`/api/v1/campaigns/${encodeURIComponent(campaignSlug)}`);
      campaign = Object.assign(campaign, data);
      applyCampaignConfig();
    } catch (err) {
      console.warn("Campaign metadata load warning:", err);
      applyCampaignConfig();
    }

    const token = getAuthToken();
    if (!token) {
      showLogin();
      return;
    }

    try {
      currentUser = await apiRequest("/api/v1/auth/me");
      await startProjection();
    } catch (_) {
      setAuthToken("");
      currentUser = null;
      showLogin();
    }
  }

  init();
})();
