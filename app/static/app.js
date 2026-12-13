(() => {
  const TOKEN_KEY = "santa_revolver_token";

  const cardBody = document.getElementById("card-body");
  const brandEmojiEl = document.getElementById("brand-emoji");
  const brandTitleEl = document.getElementById("brand-title");
  const brandSubtitleEl = document.getElementById("brand-subtitle");
  const footerTextEl = document.getElementById("footer-text");
  const footerScreenLinkEl = document.getElementById("footer-screen-link");

  function resolveCampaignSlug() {
    const fromAttr = document.body.dataset.campaignSlug;
    if (fromAttr && fromAttr.trim()) {
      return fromAttr.trim();
    }
    const match = window.location.pathname.match(/^\/c\/([^/]+)/);
    if (match && match[1]) {
      return decodeURIComponent(match[1]);
    }
    return "cloud-day-ai-pro";
  }

  const campaignSlug = resolveCampaignSlug();
  const urlParams = new URLSearchParams(window.location.search);
  let incomingToken = urlParams.get("token");

  let campaign = {
    slug: campaignSlug,
    name: brandTitleEl ? brandTitleEl.textContent : "Google AI Pro Trial Redeem",
    logo_emoji: brandEmojiEl ? brandEmojiEl.textContent : "🎁",
    subtitle: brandSubtitleEl
      ? brandSubtitleEl.textContent
      : "Scan the live on-site QR code with your phone to claim your exclusive voucher.",
    official_url: "https://cloud.google.com",
    footer_text: footerTextEl
      ? footerTextEl.textContent
      : "© 2026 Santa Revolver | On-Site Dynamic Verification · One Claim Per Account",
    allowed_email_domain: "gmail.com",
    step_seconds: 30,
    screen_timeout_minutes: 15,
    status: "active"
  };

  let currentUser = null;
  let html5QrCodeScanner = null;

  function getAuthToken() {
    return localStorage.getItem(TOKEN_KEY) || "";
  }

  function setAuthToken(token) {
    if (token) {
      localStorage.setItem(TOKEN_KEY, token);
    } else {
      localStorage.removeItem(TOKEN_KEY);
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
      error.payload = payload;
      throw error;
    }
    return payload;
  }

  function applyCampaignBranding() {
    if (brandEmojiEl) brandEmojiEl.textContent = campaign.logo_emoji || "🎁";
    if (brandTitleEl) brandTitleEl.textContent = campaign.name || "Voucher Redemption";
    if (brandSubtitleEl) {
      brandSubtitleEl.textContent = campaign.subtitle || "";
    }
    if (footerTextEl) footerTextEl.textContent = campaign.footer_text || "";
    if (footerScreenLinkEl) footerScreenLinkEl.href = `/screen/${encodeURIComponent(campaign.slug)}`;
    document.title = `Voucher Redemption — ${campaign.name}`;
  }

  async function stopScannerIfRunning() {
    if (html5QrCodeScanner) {
      try {
        if (html5QrCodeScanner.isScanning) {
          await html5QrCodeScanner.stop();
        }
        html5QrCodeScanner.clear();
      } catch (e) {
        console.warn("Scanner stop warning:", e);
      }
      html5QrCodeScanner = null;
    }
  }

  function parseScannedToken(text) {
    if (!text) return "";
    const trimmed = text.trim();
    try {
      if (trimmed.includes("token=")) {
        const parsed = new URL(trimmed);
        return parsed.searchParams.get("token") || trimmed;
      }
    } catch (_) {
      // Non-URL payload
    }
    if (trimmed.startsWith("SANTA_TOTP:")) {
      return trimmed.replace("SANTA_TOTP:", "");
    }
    if (trimmed.startsWith("DEVJAM_TOTP:")) {
      return trimmed.replace("DEVJAM_TOTP:", "");
    }
    return trimmed;
  }

  function formatDateTime(isoString) {
    if (!isoString) return "";
    const dt = new Date(isoString);
    if (Number.isNaN(dt.getTime())) return isoString;
    return dt.toLocaleString("en-US", {
      year: "numeric",
      month: "short",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit"
    });
  }

  // ==========================================
  // State Renderers
  // ==========================================

  function renderLoading(message = "Loading verification session...") {
    stopScannerIfRunning();
    cardBody.innerHTML = `
      <div class="state-view text-center">
        <div class="spinner"></div>
        <p class="loading-text">${escapeHtml(message)}</p>
      </div>
    `;
  }

  function renderAuth(mode = "login", errorMessage = "") {
    stopScannerIfRunning();
    const isRegister = mode === "register";
    const domain = campaign.allowed_email_domain || "";
    const safeDomain = escapeHtml(domain);
    const domainHint = domain
      ? `Use your <strong>@${safeDomain}</strong> account to verify and claim your voucher.`
      : "Sign in or create an account to verify on-site and claim your voucher.";
    const tokenNotice = incomingToken
      ? `<div class="notice-banner notice-info">On-site QR verification token detected. Sign in below to claim automatically.</div>`
      : "";
    const errBanner = errorMessage
      ? `<div class="notice-banner notice-error" id="auth-error">${escapeHtml(errorMessage)}</div>`
      : "";

    cardBody.innerHTML = `
      <div class="state-view text-center">
        <h2>${isRegister ? "Create Attendee Account" : "Sign In to Claim"}</h2>
        <p class="sub-text">${domainHint}</p>
        ${tokenNotice}
        ${errBanner}

        <div class="auth-tabs" role="tablist">
          <button type="button" class="auth-tab ${!isRegister ? "is-active" : ""}" id="tab-signin" role="tab" aria-selected="${!isRegister}">
            Sign In
          </button>
          <button type="button" class="auth-tab ${isRegister ? "is-active" : ""}" id="tab-register" role="tab" aria-selected="${isRegister}">
            Register
          </button>
        </div>

        <form class="form-stack" id="auth-form">
          ${
            isRegister
              ? `
                <div class="form-field">
                  <label class="form-label" for="auth-name">Display Name</label>
                  <input class="form-input" type="text" id="auth-name" placeholder="Alex Rivera" autocomplete="name" maxlength="100">
                </div>
              `
              : ""
          }
          <div class="form-field">
            <label class="form-label" for="auth-email">Email Address</label>
            <input class="form-input" type="email" id="auth-email" required placeholder="${domain ? `you@${safeDomain}` : "you@example.com"}" autocomplete="email">
          </div>
          <div class="form-field">
            <label class="form-label" for="auth-password">Password</label>
            <input class="form-input" type="password" id="auth-password" required ${isRegister ? 'minlength="6"' : ""} placeholder="${isRegister ? "At least 6 characters" : "Enter your password"}" autocomplete="${isRegister ? "new-password" : "current-password"}">
          </div>
          <button type="submit" class="btn btn-primary" id="btn-auth-submit">
            ${isRegister ? "Create Account & Continue" : "Sign In & Continue"}
          </button>
        </form>

        ${
          !isRegister
            ? `
              <div class="demo-hint">
                <strong>Demo Attendee:</strong> <code>alice@gmail.com</code> / <code>attendee-demo-pass</code>
                <button type="button" class="demo-fill-link" id="btn-fill-demo">Fill</button>
              </div>
            `
            : ""
        }
      </div>
    `;

    document.getElementById("tab-signin").addEventListener("click", () => renderAuth("login"));
    document.getElementById("tab-register").addEventListener("click", () => renderAuth("register"));

    const fillBtn = document.getElementById("btn-fill-demo");
    if (fillBtn) {
      fillBtn.addEventListener("click", () => {
        document.getElementById("auth-email").value = "alice@gmail.com";
        document.getElementById("auth-password").value = "attendee-demo-pass";
      });
    }

    document.getElementById("auth-form").addEventListener("submit", async (evt) => {
      evt.preventDefault();
      const email = document.getElementById("auth-email").value.trim();
      const password = document.getElementById("auth-password").value;
      const displayNameEl = document.getElementById("auth-name");
      const displayName = displayNameEl ? displayNameEl.value.trim() : "";

      if (isRegister) {
        await handleRegister(email, password, displayName);
      } else {
        await handleLogin(email, password);
      }
    });
  }

  function renderDomainMismatch(email) {
    stopScannerIfRunning();
    const requiredDomain = campaign.allowed_email_domain || "gmail.com";
    cardBody.innerHTML = `
      <div class="state-view text-center">
        <div class="status-icon error-badge">⚠️</div>
        <h2>Account Domain Not Eligible</h2>
        <div class="user-banner">
          <span>Signed in: ${escapeHtml(email)}</span>
        </div>
        <p class="sub-text">
          This campaign requires an <strong>@${escapeHtml(requiredDomain)}</strong> email address for verification and voucher redemption.
        </p>
        <button type="button" class="btn btn-primary" id="btn-switch-account">Switch Account</button>
      </div>
    `;

    document.getElementById("btn-switch-account").addEventListener("click", handleLogout);
  }

  function renderScanner(email, promptMessage) {
    stopScannerIfRunning();
    const promptText =
      promptMessage ||
      campaign.subtitle ||
      "Point your phone camera at the dynamic QR code on the stage screen to verify and claim.";

    cardBody.innerHTML = `
      <div class="state-view text-center">
        <div class="user-banner">
          <span>${escapeHtml(email)}</span>
        </div>
        <h2>Scan Live Stage QR Code</h2>
        <p class="sub-text">${escapeHtml(promptText)}</p>

        <div class="scanner-container" id="scanner-wrapper" style="display: none;">
          <div id="reader"></div>
        </div>

        <button type="button" class="btn btn-primary" id="btn-start-camera">
          📷 Open Camera to Scan
        </button>
        <button type="button" class="btn btn-secondary" id="btn-stop-camera" style="display: none;">
          Cancel Camera Scan
        </button>

        <div class="manual-input-box" id="manual-box">
          <p class="sub-text" style="margin-bottom: 0.65rem; font-size: 0.85rem;">
            Camera unavailable? Enter the 6-digit backup passcode shown on the stage screen:
          </p>
          <input
            type="text"
            id="manual-passcode"
            class="input-passcode"
            maxlength="7"
            placeholder="000 000"
            inputmode="numeric"
            autocomplete="one-time-code"
          >
          <button type="button" class="btn btn-primary" id="btn-submit-manual">
            Submit Passcode & Claim
          </button>
        </div>

        <button type="button" class="btn btn-secondary" id="btn-logout">Sign Out</button>
      </div>
    `;

    document.getElementById("btn-logout").addEventListener("click", handleLogout);
    document.getElementById("btn-start-camera").addEventListener("click", startCameraScanner);
    document.getElementById("btn-stop-camera").addEventListener("click", async () => {
      await stopScannerIfRunning();
      const wrapper = document.getElementById("scanner-wrapper");
      const btnStart = document.getElementById("btn-start-camera");
      const btnStop = document.getElementById("btn-stop-camera");
      if (wrapper) wrapper.style.display = "none";
      if (btnStart) btnStart.style.display = "inline-flex";
      if (btnStop) btnStop.style.display = "none";
    });

    const submitManual = () => {
      const inputEl = document.getElementById("manual-passcode");
      const rawInput = (inputEl ? inputEl.value : "").replace(/\s+/g, "");
      if (!/^\d{6}$/.test(rawInput)) {
        renderError("Please enter the complete 6-digit numeric passcode shown on screen.", true);
        return;
      }
      handleClaim({ passcode: rawInput });
    };

    document.getElementById("btn-submit-manual").addEventListener("click", submitManual);
    document.getElementById("manual-passcode").addEventListener("keydown", (evt) => {
      if (evt.key === "Enter") {
        evt.preventDefault();
        submitManual();
      }
    });
  }

  async function startCameraScanner() {
    const wrapper = document.getElementById("scanner-wrapper");
    const btnStart = document.getElementById("btn-start-camera");
    const btnStop = document.getElementById("btn-stop-camera");

    if (typeof Html5Qrcode === "undefined") {
      renderError("Camera scanner library failed to load. Please enter the 6-digit passcode manually.", true);
      return;
    }

    wrapper.style.display = "block";
    btnStart.style.display = "none";
    btnStop.style.display = "inline-flex";

    html5QrCodeScanner = new Html5Qrcode("reader");
    const config = { fps: 10, qrbox: { width: 240, height: 240 } };

    try {
      await html5QrCodeScanner.start(
        { facingMode: "environment" },
        config,
        (decodedText) => {
          if (navigator.vibrate) navigator.vibrate(100);
          const scanned = parseScannedToken(decodedText);
          stopScannerIfRunning();
          if (/^\d{6}$/.test(scanned)) {
            handleClaim({ passcode: scanned });
          } else {
            handleClaim({ token: scanned });
          }
        },
        () => {
          // Scanning frames
        }
      );
    } catch (err) {
      console.error("Camera start error:", err);
      await stopScannerIfRunning();
      wrapper.style.display = "none";
      btnStart.style.display = "inline-flex";
      btnStop.style.display = "none";
      renderError(
        "Unable to access your camera (check browser permissions). Please enter the 6-digit backup passcode from the stage screen.",
        true
      );
    }
  }

  function renderAlreadyRedeemed(email, claimedAt, couponUrl, isFreshClaim = false) {
    stopScannerIfRunning();
    const formattedDate = formatDateTime(claimedAt);
    const safeCouponUrl = sanitizeUrl(couponUrl, "");
    const heading = isFreshClaim ? "Voucher Claimed!" : "Already Claimed";
    const copy = isFreshClaim
      ? `Your exclusive voucher was reserved at <strong>${escapeHtml(formattedDate)}</strong>. Tap below to redeem it now.`
      : `You already claimed your voucher on <strong>${escapeHtml(formattedDate)}</strong>. You can revisit your redemption link anytime below.`;
    const linkAction = safeCouponUrl
      ? `<a href="${escapeHtml(safeCouponUrl)}" target="_blank" rel="noopener noreferrer" class="btn btn-primary" id="btn-open-voucher">Open My Voucher Link</a>`
      : `<div class="notice-banner notice-warning">Voucher link format requires manual verification by an organizer.</div>`;

    cardBody.innerHTML = `
      <div class="state-view text-center">
        <div class="status-icon success-badge">🎉</div>
        <h2>${heading}</h2>
        <div class="user-banner">
          <span>${escapeHtml(email)}</span>
        </div>
        <p class="sub-text" style="margin-bottom: 1rem;">${copy}</p>
        <div class="voucher-link-box" id="voucher-url-text">${escapeHtml(safeCouponUrl || couponUrl)}</div>
        ${linkAction}
        <button type="button" class="btn btn-secondary" id="btn-copy-voucher">Copy Voucher Link</button>
        <button type="button" class="btn btn-secondary" id="btn-logout">Sign Out</button>
      </div>
    `;

    document.getElementById("btn-copy-voucher").addEventListener("click", async () => {
      const btn = document.getElementById("btn-copy-voucher");
      try {
        await navigator.clipboard.writeText(safeCouponUrl || String(couponUrl || ""));
        btn.textContent = "Copied!";
        setTimeout(() => {
          btn.textContent = "Copy Voucher Link";
        }, 1800);
      } catch (_) {
        btn.textContent = "Select link above to copy";
      }
    });
    document.getElementById("btn-logout").addEventListener("click", handleLogout);
  }

  function renderExhausted(email) {
    stopScannerIfRunning();
    const safeOfficialUrl = sanitizeUrl(campaign.official_url, "https://cloud.google.com");
    cardBody.innerHTML = `
      <div class="state-view text-center">
        <div class="status-icon warning-badge">🎉</div>
        <h2>All Vouchers Claimed</h2>
        <div class="user-banner">
          <span>${escapeHtml(email)}</span>
        </div>
        <p class="sub-text">
          Thank you for joining the session! All currently released vouchers for this campaign have been claimed. Stay tuned for announcements from the stage.
        </p>
        <a href="${escapeHtml(safeOfficialUrl)}" class="btn btn-primary" target="_blank" rel="noopener noreferrer">
          Visit Event Page
        </a>
        <button type="button" class="btn btn-secondary" id="btn-logout">Sign Out</button>
      </div>
    `;

    document.getElementById("btn-logout").addEventListener("click", handleLogout);
  }

  function renderError(message, canRetryScan = true) {
    stopScannerIfRunning();
    cardBody.innerHTML = `
      <div class="state-view text-center">
        <div class="status-icon error-badge">⚠️</div>
        <h2>Verification Failed</h2>
        <p class="sub-text">${escapeHtml(message)}</p>
        ${
          canRetryScan && currentUser
            ? `<button type="button" class="btn btn-primary" id="btn-retry-scan">Scan Again</button>`
            : `<button type="button" class="btn btn-primary" id="btn-reload">Reload Page</button>`
        }
        ${currentUser ? `<button type="button" class="btn btn-secondary" id="btn-logout">Sign Out</button>` : ""}
      </div>
    `;

    if (canRetryScan && currentUser) {
      document.getElementById("btn-retry-scan").addEventListener("click", () => {
        renderScanner(currentUser.email);
      });
    } else {
      document.getElementById("btn-reload").addEventListener("click", () => {
        window.location.reload();
      });
    }

    const logoutBtn = document.getElementById("btn-logout");
    if (logoutBtn) {
      logoutBtn.addEventListener("click", handleLogout);
    }
  }

  // ==========================================
  // Auth & Claim Flows
  // ==========================================

  async function handleLogin(email, password) {
    renderLoading("Signing you in...");
    try {
      const data = await apiRequest("/api/v1/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password })
      });
      setAuthToken(data.access_token);
      currentUser = data.user;
      await proceedAfterAuth();
    } catch (err) {
      renderAuth("login", err.message || "Invalid email or password.");
    }
  }

  async function handleRegister(email, password, displayName) {
    renderLoading("Creating your attendee account...");
    try {
      const data = await apiRequest("/api/v1/auth/register", {
        method: "POST",
        body: JSON.stringify({
          email,
          password,
          display_name: displayName
        })
      });
      setAuthToken(data.access_token);
      currentUser = data.user;
      await proceedAfterAuth();
    } catch (err) {
      renderAuth("register", err.message || "Unable to create account.");
    }
  }

  function handleLogout() {
    stopScannerIfRunning();
    setAuthToken("");
    currentUser = null;
    renderAuth("login");
  }

  async function handleClaim(verificationPayload) {
    renderLoading("Verifying on-site code and locking your voucher...");
    try {
      const body = Object.assign({ campaign_slug: campaign.slug }, verificationPayload);
      const data = await apiRequest("/api/v1/claims", {
        method: "POST",
        body: JSON.stringify(body)
      });

      if (data && data.coupon_url) {
        renderAlreadyRedeemed(
          data.email || currentUser.email,
          data.claimed_at || new Date().toISOString(),
          data.coupon_url,
          !data.already_redeemed
        );
      } else {
        throw new Error("Unexpected response from claim service.");
      }
    } catch (err) {
      console.error("Claim error:", err);
      if (err.status === 410 || err.code === "pool_exhausted") {
        renderExhausted(currentUser ? currentUser.email : "");
      } else if (err.status === 401) {
        setAuthToken("");
        currentUser = null;
        renderAuth("login", "Your session expired. Please sign in again.");
      } else {
        renderError(
          err.message || "The on-site QR code or passcode is invalid or expired. Please scan the stage screen again.",
          true
        );
      }
    }
  }

  function clearTokenFromUrl() {
    if (window.history && window.history.replaceState && window.location.search.includes("token=")) {
      const cleanUrl = new URL(window.location.href);
      cleanUrl.searchParams.delete("token");
      window.history.replaceState({}, document.title, cleanUrl.pathname + cleanUrl.search);
    }
  }

  async function proceedAfterAuth() {
    if (!currentUser) {
      renderAuth("login");
      return;
    }

    const emailLower = (currentUser.email || "").toLowerCase();
    const requiredDomain = (campaign.allowed_email_domain || "").trim().toLowerCase();
    if (requiredDomain && !emailLower.endsWith(`@${requiredDomain}`)) {
      renderDomainMismatch(currentUser.email);
      return;
    }

    renderLoading("Checking your claim status...");
    try {
      const existingClaim = await apiRequest(
        `/api/v1/claims/me?campaign_slug=${encodeURIComponent(campaign.slug)}`
      );
      if (existingClaim && existingClaim.coupon_url) {
        clearTokenFromUrl();
        renderAlreadyRedeemed(currentUser.email, existingClaim.claimed_at, existingClaim.coupon_url, false);
        return;
      }
    } catch (err) {
      if (err.status === 401) {
        setAuthToken("");
        currentUser = null;
        renderAuth("login", "Please sign in to continue.");
        return;
      }
      console.warn("Existing claim check warning:", err);
    }

    if (incomingToken) {
      const tokenToSubmit = incomingToken;
      incomingToken = null;
      clearTokenFromUrl();
      await handleClaim({ token: tokenToSubmit });
      return;
    }

    renderScanner(currentUser.email);
  }

  // ==========================================
  // Bootstrap
  // ==========================================

  async function init() {
    renderLoading("Loading campaign configuration...");
    try {
      const data = await apiRequest(`/api/v1/campaigns/${encodeURIComponent(campaignSlug)}`);
      campaign = Object.assign(campaign, data);
      applyCampaignBranding();
    } catch (err) {
      if (err.status === 404) {
        renderError(`Campaign "${campaignSlug}" was not found.`, false);
        return;
      }
      console.warn("Campaign fetch warning:", err);
      applyCampaignBranding();
    }

    const savedToken = getAuthToken();
    if (!savedToken) {
      renderAuth("login");
      return;
    }

    renderLoading("Restoring your session...");
    try {
      currentUser = await apiRequest("/api/v1/auth/me");
      await proceedAfterAuth();
    } catch (_) {
      setAuthToken("");
      currentUser = null;
      renderAuth("login");
    }
  }

  init();
})();
