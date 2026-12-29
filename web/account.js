(() => {
  "use strict";

  const TOKEN_KEY = "parkwise_customer_token_v1";
  let token = sessionStorage.getItem(TOKEN_KEY) || "";

  const byId = (id) => document.getElementById(id);
  const authView = byId("account-auth");
  const portalView = byId("account-portal");
  const logoutButton = byId("portal-logout");

  async function api(path, options = {}) {
    const headers = { Accept: "application/json" };
    if (options.body !== undefined) headers["Content-Type"] = "application/json";
    if (token) headers.Authorization = `Bearer ${token}`;

    let response;
    try {
      response = await fetch(`api${path}`, {
        method: options.method || "GET",
        headers,
        body: options.body === undefined ? undefined : JSON.stringify(options.body),
      });
    } catch {
      throw new Error("The local database service is not reachable. Start it with ‘python backend/server.py’, then open this portal at http://127.0.0.1:8000/account.html.");
    }

    let payload;
    try {
      payload = await response.json();
    } catch {
      throw new Error("The portal API is unavailable here. Run the Python backend locally before signing in.");
    }
    if (!response.ok) {
      throw new Error(payload?.error?.message || "The request could not be completed.");
    }
    return payload;
  }

  function setAuthMessage(id, message, success = false) {
    const node = byId(id);
    node.textContent = message;
    node.classList.toggle("hidden", !message);
    node.classList.toggle("success", Boolean(message) && success);
  }

  function setInlineMessage(id, message, isError = false) {
    const node = byId(id);
    node.textContent = message;
    node.classList.toggle("error", isError);
  }

  function showAuth() {
    authView.classList.remove("hidden");
    portalView.classList.add("hidden");
    logoutButton.classList.add("hidden");
  }

  function showPortal() {
    authView.classList.add("hidden");
    portalView.classList.remove("hidden");
    logoutButton.classList.remove("hidden");
  }

  function selectAuthMode(mode) {
    const loginActive = mode === "login";
    byId("auth-tab-login").classList.toggle("active", loginActive);
    byId("auth-tab-register").classList.toggle("active", !loginActive);
    byId("auth-tab-login").setAttribute("aria-selected", String(loginActive));
    byId("auth-tab-register").setAttribute("aria-selected", String(!loginActive));
    byId("auth-title").textContent = loginActive ? "Welcome back" : "Create an account";
    byId("portal-login").classList.toggle("hidden", !loginActive);
    byId("portal-register").classList.toggle("hidden", loginActive);
    setAuthMessage("login-message", "");
    setAuthMessage("register-message", "");
  }

  function selectPortalView(viewName) {
    document.querySelectorAll("[data-portal-view]").forEach((button) => {
      const active = button.dataset.portalView === viewName;
      button.classList.toggle("active", active);
      button.setAttribute("aria-current", active ? "page" : "false");
    });
    document.querySelectorAll(".portal-view").forEach((panel) => {
      panel.classList.toggle("active", panel.id === `portal-view-${viewName}`);
    });
  }

  function setProfile(profile) {
    byId("portal-welcome-name").textContent = profile.full_name.split(" ")[0] || profile.username;
    byId("portal-username").textContent = `@${profile.username}`;
    byId("portal-avatar").textContent = (profile.full_name.trim()[0] || profile.username[0] || "C").toUpperCase();
    byId("profile-username").value = profile.username;
    byId("profile-name").value = profile.full_name;
    byId("profile-email").value = profile.email;
    byId("profile-phone").value = profile.phone || "";
  }

  function setEmptyState(container, message) {
    const empty = document.createElement("div");
    empty.className = "portal-empty-state";
    empty.textContent = message;
    container.replaceChildren(empty);
  }

  function makeRecord(title, meta, amount, status, expired = false) {
    const row = document.createElement("article");
    row.className = "portal-record";

    const details = document.createElement("div");
    details.className = "portal-record-main";
    const titleNode = document.createElement("strong");
    titleNode.className = "portal-record-title";
    titleNode.textContent = title;
    const metaNode = document.createElement("span");
    metaNode.className = "portal-record-meta";
    metaNode.textContent = meta;
    details.append(titleNode, metaNode);

    const side = document.createElement("div");
    side.className = "portal-record-side";
    const amountNode = document.createElement("strong");
    amountNode.className = "portal-record-amount";
    amountNode.textContent = amount;
    const statusNode = document.createElement("span");
    statusNode.className = `record-status${expired ? " expired" : ""}`;
    statusNode.textContent = status;
    side.append(amountNode, statusNode);
    row.append(details, side);
    return row;
  }

  function renderPayments(data) {
    const list = byId("payment-list");
    const payments = data.payments || [];
    byId("metric-payments").textContent = payments.length;
    byId("metric-total").textContent = `Rs. ${data.total_rupees || 0}`;
    byId("metric-payments-note").textContent = payments.length === 1 ? "1 simulated receipt" : `${payments.length} simulated receipts`;
    if (payments.length === 0) {
      setEmptyState(list, "No payment records yet. Add a demo entry above to see it here.");
      return;
    }
    list.replaceChildren(...payments.map((payment) => {
      const meta = `${payment.reference_code} · ${payment.method.replace("_DEMO", " · demo")} · ${payment.created_at_formatted}`;
      return makeRecord(payment.description, meta, `Rs. ${payment.amount_rupees}`, "SIMULATED");
    }));
  }

  function renderInsurance(data) {
    const list = byId("insurance-list");
    const policies = data.policies || [];
    const activeCount = policies.filter((policy) => policy.status === "ACTIVE").length;
    byId("metric-policies").textContent = policies.length;
    byId("metric-policies-note").textContent = activeCount === 1 ? "1 sample policy active" : `${activeCount} sample policies active`;
    if (policies.length === 0) {
      setEmptyState(list, "No insurance records yet. Add a fictional demo policy above to see it here.");
      return;
    }
    list.replaceChildren(...policies.map((policy) => {
      const meta = `${policy.policy_number} · ${policy.reg_no} · Renews ${policy.renewal_date}`;
      return makeRecord(`${policy.provider} — ${policy.plan_name}`, meta, `Rs. ${policy.premium_rupees} / yr`, policy.status, policy.status === "EXPIRED");
    }));
  }

  async function refreshPortal() {
    const [profile, payments, insurance] = await Promise.all([
      api("/portal/profile"),
      api("/portal/payments"),
      api("/portal/insurance"),
    ]);
    setProfile(profile);
    renderPayments(payments);
    renderInsurance(insurance);
  }

  async function finishLogin(loginResult) {
    if (loginResult.role !== "customer") {
      throw new Error("This is the customer portal. Use a customer account or create one here.");
    }
    if (loginResult.token) token = loginResult.token;
    if (!token) throw new Error("Your session has expired. Please sign in again.");
    sessionStorage.setItem(TOKEN_KEY, token);
    showPortal();
    try {
      await refreshPortal();
    } catch (error) {
      token = "";
      sessionStorage.removeItem(TOKEN_KEY);
      showAuth();
      throw error;
    }
    selectPortalView("profile");
  }

  byId("auth-tab-login").addEventListener("click", () => selectAuthMode("login"));
  byId("auth-tab-register").addEventListener("click", () => selectAuthMode("register"));

  byId("fill-demo-login").addEventListener("click", () => {
    byId("login-username").value = "demo";
    byId("login-password").value = "demo12345";
    setAuthMessage("login-message", "Sample account filled. Select Sign in to continue.", true);
  });

  byId("portal-login").addEventListener("submit", async (event) => {
    event.preventDefault();
    const button = event.currentTarget.querySelector("button[type=submit]");
    button.disabled = true;
    setAuthMessage("login-message", "");
    try {
      const result = await api("/auth/login", {
        method: "POST",
        body: { username: byId("login-username").value.trim(), password: byId("login-password").value },
      });
      await finishLogin(result);
    } catch (error) {
      setAuthMessage("login-message", error.message);
    } finally {
      button.disabled = false;
    }
  });

  byId("portal-register").addEventListener("submit", async (event) => {
    event.preventDefault();
    const button = event.currentTarget.querySelector("button[type=submit]");
    button.disabled = true;
    setAuthMessage("register-message", "");
    try {
      const result = await api("/auth/register", {
        method: "POST",
        body: {
          username: byId("register-username").value.trim(),
          password: byId("register-password").value,
          full_name: byId("register-name").value.trim(),
          email: byId("register-email").value.trim(),
          phone: byId("register-phone").value.trim(),
        },
      });
      await finishLogin(result);
    } catch (error) {
      setAuthMessage("register-message", error.message);
    } finally {
      button.disabled = false;
    }
  });

  byId("profile-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    try {
      const profile = await api("/portal/profile", {
        method: "POST",
        body: {
          full_name: byId("profile-name").value.trim(),
          email: byId("profile-email").value.trim(),
          phone: byId("profile-phone").value.trim(),
        },
      });
      setProfile(profile);
      setInlineMessage("profile-message", "Profile saved to your account.");
    } catch (error) {
      setInlineMessage("profile-message", error.message, true);
    }
  });

  byId("payment-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    try {
      await api("/portal/payments", {
        method: "POST",
        body: {
          amount_rupees: Number(byId("payment-amount").value),
          method: byId("payment-method").value,
          description: byId("payment-description").value.trim(),
        },
      });
      byId("payment-form").reset();
      setInlineMessage("payment-message", "Demo payment record saved to your account. No money was moved.");
      renderPayments(await api("/portal/payments"));
    } catch (error) {
      setInlineMessage("payment-message", error.message, true);
    }
  });

  byId("insurance-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    try {
      await api("/portal/insurance", {
        method: "POST",
        body: {
          provider: byId("insurance-provider").value.trim(),
          plan_name: byId("insurance-plan").value.trim(),
          reg_no: byId("insurance-reg").value.trim().toUpperCase(),
          renewal_date: byId("insurance-renewal").value,
          premium_rupees: Number(byId("insurance-premium").value),
        },
      });
      byId("insurance-form").reset();
      setInlineMessage("insurance-message", "Demo policy saved to your account. It does not represent real cover.");
      renderInsurance(await api("/portal/insurance"));
    } catch (error) {
      setInlineMessage("insurance-message", error.message, true);
    }
  });

  document.querySelectorAll("[data-portal-view]").forEach((button) => {
    button.addEventListener("click", () => selectPortalView(button.dataset.portalView));
  });

  logoutButton.addEventListener("click", async () => {
    try {
      await api("/auth/logout", { method: "POST", body: {} });
    } catch {
      // Clear the browser session even if the backend is unavailable.
    }
    token = "";
    sessionStorage.removeItem(TOKEN_KEY);
    showAuth();
    byId("login-password").value = "";
    setAuthMessage("login-message", "You have signed out.", true);
    selectAuthMode("login");
  });

  async function restoreSession() {
    if (!token) {
      showAuth();
      return;
    }
    try {
      const identity = await api("/auth/me");
      await finishLogin(identity);
    } catch (error) {
      token = "";
      sessionStorage.removeItem(TOKEN_KEY);
      showAuth();
      if (error.message.includes("local database") || error.message.includes("API is unavailable")) {
        setAuthMessage("login-message", error.message);
      }
    }
  }

  restoreSession();
})();
