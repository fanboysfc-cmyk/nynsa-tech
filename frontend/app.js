import {sessionFailureAction, sessionFailureMessage} from "./session-policy.mjs";

const state = {
  accessToken: sessionStorage.getItem("nynsa-access-token"),
  refreshToken: sessionStorage.getItem("nynsa-refresh-token"),
  developmentToken: sessionStorage.getItem("nynsa-development-token"),
  businessId: sessionStorage.getItem("nynsa-business-id"),
  branchId: sessionStorage.getItem("nynsa-branch-id"),
  portal: sessionStorage.getItem("nynsa-portal") || "business",
  position: sessionStorage.getItem("nynsa-position") || "",
  destination: sessionStorage.getItem("nynsa-destination") || "/business/overview",
  mustChangePassword: sessionStorage.getItem("nynsa-must-change-password") === "true",
  returnState: "login",
  pendingMfaToken: null,
  pendingMfaFactorId: null,
  pendingMfaContext: null,
  recoveryToken: null,
  usernameRecoveryStarted: false,
};

const $ = (selector) => document.querySelector(selector);

async function syncAdministratorSetupLink() {
  const link = $("#administrator-setup-link");
  try {
    const response = await fetch("/api/v1/admin/bootstrap/status");
    if (!response.ok) {
      console.error("Administrator setup status returned HTTP", response.status);
      return;
    }
    const status = await response.json();
    const complete = status.accounts_created >= 5
      || status.available_positions?.length === 0;
    link.hidden = complete;
  } catch (error) {
    console.error("Could not check administrator setup status.", error);
  }
}

syncAdministratorSetupLink();
const toast = $("#toast");
const IDLE_TIMEOUT = 15 * 60 * 1000;
let idleTimer;

function showToast(message, isError = false) {
  toast.textContent = message;
  toast.classList.toggle("error", isError);
  toast.classList.add("visible");
  window.setTimeout(() => toast.classList.remove("visible"), 4000);
}

function showAuthMessage(message, isSuccess = false) {
  const element = $("#auth-message");
  element.textContent = message;
  element.hidden = !message;
  element.classList.toggle("success", Boolean(message) && isSuccess);
}

function openDialog(id) {
  const dialog = document.getElementById(id);
  if (dialog?.showModal) dialog.showModal();
}

async function api(path, options = {}) {
  const headers = new Headers(options.headers || {});
  if (options.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (state.accessToken) headers.set("Authorization", `Bearer ${state.accessToken}`);
  else if (state.developmentToken) headers.set("Authorization", `Bearer ${state.developmentToken}`);
  if (state.businessId) headers.set("X-Business-ID", state.businessId);
  if (state.branchId) headers.set("X-Branch-ID", state.branchId);

  let response = await fetch(path, {...options, headers});

  if (response.status === 401 && state.refreshToken) {
    const refresh = await fetch("/api/v1/auth/refresh", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({
        refresh_token: state.refreshToken,
        portal: state.portal,
        position: state.position,
        business_id: state.businessId,
        branch_id: state.branchId,
      }),
    });
    if (refresh.ok) {
      const session = await refresh.json();
      state.accessToken = session.access_token;
      state.refreshToken = session.refresh_token || state.refreshToken;
      if (session.business_id !== undefined) state.businessId = session.business_id;
      if (session.branch_id !== undefined) state.branchId = session.branch_id;
      if (session.portal) state.portal = session.portal;
      if (session.position) state.position = session.position;
      if (session.destination) state.destination = session.destination;
      if (session.must_change_password !== undefined) {
        state.mustChangePassword = Boolean(session.must_change_password);
      }
      sessionStorage.setItem("nynsa-access-token", state.accessToken);
      sessionStorage.setItem("nynsa-refresh-token", state.refreshToken);
      sessionStorage.setItem("nynsa-portal", state.portal);
      sessionStorage.setItem("nynsa-position", state.position);
      sessionStorage.setItem("nynsa-destination", state.destination);
      if (state.mustChangePassword) sessionStorage.setItem("nynsa-must-change-password", "true");
      else sessionStorage.removeItem("nynsa-must-change-password");
      if (state.businessId) sessionStorage.setItem("nynsa-business-id", state.businessId);
      else sessionStorage.removeItem("nynsa-business-id");
      if (state.branchId) sessionStorage.setItem("nynsa-branch-id", state.branchId);
      else sessionStorage.removeItem("nynsa-branch-id");
      headers.set("Authorization", `Bearer ${state.accessToken}`);
      if (state.businessId) headers.set("X-Business-ID", state.businessId);
      else headers.delete("X-Business-ID");
      if (state.branchId) headers.set("X-Branch-ID", state.branchId);
      else headers.delete("X-Branch-ID");
      response = await fetch(path, {...options, headers});
    } else {
      response = refresh;
    }
  }

  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new ApiError(
      response.status,
      body.error?.code || "",
      body.error?.message || `Request failed (${response.status})`,
    );
  }
  return response.json();
}

class ApiError extends Error {
  constructor(status, code, message) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

const AUTH_STATES = {
  LOGIN: "login",
  RECOVERY_CHOICE: "recovery-choice",
  FORGOT_PASSWORD: "forgot-password",
  FORGOT_USERNAME: "forgot-username",
  PASSWORD_CHANGE: "password-change",
};

let authState = AUTH_STATES.LOGIN;

function setAuthState(nextState) {
  authState = nextState;
  const loginForm = $("#username-login-form");
  const recoveryChoice = $("#recovery-choice");
  const forgotForm = $("#forgot-password-form");
  const forgotUsernameForm = $("#forgot-username-form");
  const passwordChangeForm = $("#password-change-form");
  const authLinks = $("#auth-links");
  const administratorSetupLink = $("#administrator-setup-link");
  const contactAdminNote = $("#contact-admin-note");

  loginForm.hidden = nextState !== AUTH_STATES.LOGIN;
  recoveryChoice.hidden = nextState !== AUTH_STATES.RECOVERY_CHOICE;
  forgotForm.hidden = nextState !== AUTH_STATES.FORGOT_PASSWORD;
  forgotUsernameForm.hidden = nextState !== AUTH_STATES.FORGOT_USERNAME;
  passwordChangeForm.hidden = nextState !== AUTH_STATES.PASSWORD_CHANGE;
  authLinks.hidden = nextState === AUTH_STATES.PASSWORD_CHANGE;
  administratorSetupLink.hidden = nextState !== AUTH_STATES.LOGIN;
  contactAdminNote.hidden = nextState !== AUTH_STATES.LOGIN;
  showAuthMessage("");

  if (nextState === AUTH_STATES.LOGIN) {
    state.returnState = AUTH_STATES.LOGIN;
    loginForm.reset();
    const contextSelect = $("#login-context");
    contextSelect.replaceChildren(new Option("Select your workspace", ""));
    contextSelect.disabled = true;
    contextSelect.required = false;
    $("#login-context-field").hidden = true;
    loginForm.querySelector(".mfa-field").hidden = true;
    loginForm.querySelector(".mfa-field input").required = false;
    $("#forgot-username-form").reset();
    $("#username-recovery-code-field").hidden = true;
    $("#forgot-username-form").elements.code.disabled = true;
    $("#forgot-username-form").elements.code.required = false;
    $("#forgot-username-form").querySelector('[type="submit"]').textContent = "Send verification email";
    state.usernameRecoveryStarted = false;
    $("#auth-eyebrow").textContent = "ENGINEERING WHAT'S NEXT";
    $("#auth-heading").textContent = "Welcome back";
    $("#auth-description").textContent = "Sign in to your NYNSA TECH account.";
  }

  if (nextState === AUTH_STATES.RECOVERY_CHOICE) {
    $("#auth-eyebrow").textContent = "Account recovery";
    $("#auth-heading").textContent = "Forgot username or password?";
    $("#auth-description").textContent = "Choose a secure recovery option.";
  }

  if (nextState === AUTH_STATES.FORGOT_PASSWORD || nextState === AUTH_STATES.FORGOT_USERNAME) {
    $("#auth-eyebrow").textContent = "Account recovery";
    $("#auth-heading").textContent = nextState === AUTH_STATES.FORGOT_PASSWORD
      ? "Reset password"
      : "Find your username";
    $("#auth-description").textContent = nextState === AUTH_STATES.FORGOT_PASSWORD
      ? "Enter your registered email to receive a secure password-reset link."
      : "Verify your registered email address to view your username.";
  }

  if (nextState === AUTH_STATES.PASSWORD_CHANGE) {
    $("#auth-eyebrow").textContent = state.recoveryToken
      ? "Account recovery"
      : "Secure your account";
    $("#auth-heading").textContent = state.recoveryToken
      ? "Choose a new password"
      : "Change your temporary password";
    $("#auth-description").textContent = state.recoveryToken
      ? "Your recovery link is verified. Set a new password to finish resetting your account."
      : "Choose a new password before continuing to your workspace.";
  }
}

$("#account-recovery-link").addEventListener("click", () => setAuthState(AUTH_STATES.RECOVERY_CHOICE));
$("#forgot-username-button").addEventListener("click", () => setAuthState(AUTH_STATES.FORGOT_USERNAME));
$("#forgot-password-button").addEventListener("click", () => setAuthState(AUTH_STATES.FORGOT_PASSWORD));

async function showWorkspace(destination = "/business/overview") {
  $("#auth-layout").hidden = true;
  $("#workspace-layout").hidden = false;
  const isAdministrator = state.portal === "administrator";
  $("#workspace-status").textContent = isAdministrator
    ? `${state.position} workspace`
    : "Business workspace";
  document.querySelectorAll("[data-business-only]").forEach((button) => {
    button.hidden = isAdministrator;
  });
  document.querySelector('[data-view="account"]').hidden = false;
  $("#admin-communications-nav").hidden = !(
    isAdministrator && state.position === "Head of Marketing & Communications"
  );
  if (isAdministrator) {
    $("#business-selector").hidden = true;
    $("#branch-selector").hidden = true;
  } else {
    await loadWorkspaceSelectors();
  }
  const billingButton = document.querySelector('[data-view="billing"]');
  billingButton.hidden = isAdministrator || state.position !== "owner";
  await renderWorkspaceView(destination.includes("/billing") ? "billing" : "overview");
}

async function renderWorkspaceView(view) {
  document.querySelectorAll(".nav-button").forEach((button) => {
    button.classList.toggle("active", button.dataset.view === view);
  });

  const titles = {
    overview: "Overview",
    workspaces: "Workspaces",
    products: "Products",
    billing: "Billing",
    notifications: "Notifications",
    account: "Account",
    communications: "Communications",
  };
  const content = $("#workspace-content");
  if (state.portal === "administrator") {
    const adminView = view === "account"
      ? "account"
      : view === "communications"
      && state.position === "Head of Marketing & Communications"
      ? "communications"
      : "overview";
    $("#workspace-title").textContent = adminView === "account"
      ? "Account settings"
      : adminView === "communications"
        ? "Communications"
        : `${state.position} dashboard`;
    content.innerHTML = '<section class="panel"><p>Loading administrator data…</p></section>';
    try {
      await renderAdminWorkspaceView(adminView);
    } catch (error) {
      if (sessionFailureAction(error.status) === "sign-out") {
        await signOut("Please sign in again.");
        return;
      }
      content.innerHTML = `<section class="panel"><h2>Unable to load</h2><p>${escapeHtml(error.message)}</p></section>`;
    }
    return;
  }
  $("#workspace-title").textContent = titles[view] || "Overview";
  content.innerHTML = '<div class="panel"><p>Loading…</p></div>';

  try {
    if (view === "overview" || view === "workspaces") {
      const data = await api("/api/v1/workspaces");
      const workspaces = data.workspaces || [];
      if (!workspaces.length) {
        content.innerHTML = '<section class="panel"><h2>No business workspaces</h2><p>This account has no active business memberships.</p></section>';
      } else {
        content.innerHTML = workspaces.map(({business, membership}) => {
          const name = business?.display_name || business?.name || "Business";
          const role = membership.role_key || membership.role || "Member";
          const uid = business?.business_uid || business?.public_id || "";
          const branches = membership.branches || [];
          return `<section class="panel">
            <h2>${escapeHtml(name)}</h2>
            <p>Role: ${escapeHtml(role)}</p>
            ${uid ? `<p>Business UID: ${escapeHtml(uid)}</p>` : ""}
            ${branches.length ? `<p>Assigned branches: ${branches.map((branch) => escapeHtml(branch.name)).join(", ")}</p>` : ""}
          </section>`;
        }).join("");
      }
    }

    if (view === "products") {
      const data = await api("/api/v1/products");
      content.innerHTML = data.products?.length
        ? data.products.map((product) => `
          <section class="panel">
            <h2>${escapeHtml(product.name)}</h2>
            <p>${escapeHtml(product.availability.replaceAll("_", " "))}</p>
          </section>
        `).join("")
        : '<section class="panel"><h2>No products</h2><p>No products are available for this account.</p></section>';
    }

    if (view === "billing") {
      if (state.position !== "owner") {
        throw new Error("Only the business owner can view billing.");
      }
      const data = await api(`/api/v1/business/${encodeURIComponent(state.businessId)}/billing`);
      const subscription = data.subscription;
      const invoices = data.invoices || [];
      content.innerHTML = `
        <section class="panel">
          <h2>Subscription</h2>
          <p>Status: ${escapeHtml(subscription?.state || "Not configured")}</p>
          ${subscription?.plan?.name ? `<p>Plan: ${escapeHtml(subscription.plan.name)}</p>` : ""}
          ${subscription?.current_period_end ? `<p>Current period ends: ${escapeHtml(subscription.current_period_end)}</p>` : ""}
        </section>
        <section class="panel">
          <h2>Invoices</h2>
          ${invoices.length
            ? invoices.map((invoice) => `<p>${escapeHtml(invoice.invoice_number)} · ${escapeHtml(invoice.status)} · ${escapeHtml(invoice.currency)} ${escapeHtml(invoice.amount)}</p>`).join("")
            : "<p>No invoices are available.</p>"}
        </section>
      `;
    }

    if (view === "notifications") {
      const data = await api("/api/v1/notifications");
      content.innerHTML = data.empty
        ? '<div class="panel"><h2>No notifications</h2><p>There are no in-app notifications.</p></div>'
        : data.notifications.map((item) => `<div class="panel"><p>${escapeHtml(item.message || item.event_type)}</p></div>`).join("");
    }

    if (view === "account") {
      const data = await api("/api/v1/account");
      content.innerHTML = `
        <section class="panel">
          <h2>${escapeHtml(data.display_name || "Account")}</h2>
          <p>${escapeHtml(data.email || "")}</p>
          <p>Email verification: ${data.email_verified ? "Verified" : "Not verified"}</p>
        </section>
      `;
    }
  } catch (error) {
    if (sessionFailureAction(error.status) === "sign-out") {
      await signOut("Please sign in again.");
      return;
    }
    content.innerHTML = `<div class="panel"><h2>Unable to load</h2><p>${escapeHtml(error.message)}</p></div>`;
  }
}

const ADMIN_DASHBOARD_DETAILS = {
  CEO: {
    description: "Platform direction and aggregate business portfolio health.",
    heading: "Business portfolio",
    metrics: [
      ["Businesses", "businesses_total"],
      ["Active", "businesses_active"],
      ["Suspended", "businesses_suspended"],
    ],
  },
  CTO: {
    description: "Technical security activity for the platform.",
    heading: "Authentication activity · last 24 hours",
    metrics: [
      ["Successful sign-ins", "sign_in_successes_24h"],
      ["Failed sign-ins", "sign_in_failures_24h"],
    ],
  },
  COO: {
    description: "Business onboarding and operational throughput.",
    heading: "Business applications",
    metrics: [
      ["Submitted", "applications_submitted"],
      ["Under review", "applications_under_review"],
      ["Information requested", "applications_information_requested"],
      ["Approved", "applications_approved"],
      ["Rejected", "applications_rejected"],
    ],
  },
  CFO: {
    description: "Subscription activity and recorded invoice collections.",
    heading: "Billing activity",
    metrics: [
      ["Active subscriptions", "subscriptions_active"],
      ["Successful invoices", "invoices_successful"],
      ["Pending invoices", "invoices_pending"],
    ],
  },
  "Head of Marketing & Communications": {
    description: "Communications planning and your revenue allocation.",
    heading: "Communications planning",
    metrics: [["Draft announcements", "announcements_drafts"]],
  },
};

const ADMIN_DASHBOARD_PREVIEWS = {
  CEO: {
    heading: "Executive snapshot",
    metrics: [
      ["Businesses in portfolio", "128"],
      ["Active businesses", "116"],
      ["Quarterly growth", "12.8%"],
      ["Open strategic decisions", "7"],
    ],
  },
  CTO: {
    heading: "Technology operations",
    metrics: [
      ["Successful sign-ins · 24h", "4,820"],
      ["Failed sign-ins · 24h", "67"],
      ["MFA coverage", "98.6%"],
      ["Open security alerts", "2"],
    ],
  },
  COO: {
    heading: "Operations snapshot",
    metrics: [
      ["Applications submitted", "38"],
      ["Under review", "12"],
      ["Approved this month", "21"],
      ["Average review time", "1.8 days"],
    ],
  },
  CFO: {
    heading: "Finance snapshot",
    metrics: [
      ["Active subscriptions", "1,248"],
      ["Successful invoices", "1,190"],
      ["Pending invoices", "58"],
      ["Sample monthly collections", "GHS 186,400"],
    ],
  },
  "Head of Marketing & Communications": {
    heading: "Communications snapshot",
    metrics: [
      ["Campaigns scheduled", "4"],
      ["Announcement drafts", "7"],
      ["Sample audience reach", "38,400"],
      ["Sample engagement rate", "6.8%"],
    ],
  },
};

function formatAdminCount(value) {
  const count = Number(value);
  return Number.isFinite(count) && count >= 0
    ? new Intl.NumberFormat().format(count)
    : "—";
}

function formatAdminAmount(value, currency) {
  const amount = Number(value);
  if (!Number.isFinite(amount)) return "—";
  return `${escapeHtml(currency)} ${new Intl.NumberFormat(undefined, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(amount)}`;
}

function formatAdminDate(value) {
  const date = new Date(value);
  return Number.isNaN(date.valueOf())
    ? "Date unavailable"
    : new Intl.DateTimeFormat(undefined, {
      dateStyle: "medium",
      timeStyle: "short",
    }).format(date);
}

async function renderAdminWorkspaceView(view) {
  const dashboard = await api("/api/v1/admin/dashboard");
  if (dashboard.position !== state.position) {
    throw new Error("The administrator position does not match this session.");
  }
  if (view === "account") {
    renderAdminAccount(dashboard);
    return;
  }
  if (view === "communications") {
    await renderAdminCommunications(dashboard);
    return;
  }

  const details = ADMIN_DASHBOARD_DETAILS[dashboard.position];
  const preview = ADMIN_DASHBOARD_PREVIEWS[dashboard.position];
  if (!details) throw new Error("This administrator dashboard is not configured.");
  const share = Number(dashboard.revenue_share_bps);
  const revenueRows = (dashboard.revenue || []).map((item) => `
    <tr>
      <th scope="row">${escapeHtml(item.currency)}</th>
      <td>${formatAdminAmount(item.total_collected, item.currency)}</td>
      <td>${formatAdminAmount(item.my_allocation, item.currency)}</td>
      <td>${formatAdminAmount(item.company_reserve, item.currency)}</td>
    </tr>
  `).join("");
  const metrics = details.metrics.map(([label, key]) => `
    <div><dt>${escapeHtml(label)}</dt><dd>${formatAdminCount(dashboard.metrics?.[key])}</dd></div>
  `).join("");
  const previewMetrics = (preview?.metrics || []).map(([label, value]) => `
    <div><dt>${escapeHtml(label)}</dt><dd>${escapeHtml(value)}</dd></div>
  `).join("");

  $("#workspace-content").innerHTML = `
    <section class="panel admin-intro">
      <h2>${escapeHtml(dashboard.display_name || dashboard.position)}</h2>
      <p>${escapeHtml(details.description)}</p>
      <p class="admin-id-line">Your NYNSA ID: <strong>${escapeHtml(dashboard.nynsa_id || "Unavailable")}</strong></p>
      <dl class="admin-highlight">
        <div><dt>Your allocation</dt><dd>${Number.isFinite(share) ? (share / 100).toFixed(2) : "—"}%</dd></div>
        <div><dt>Unallocated company share</dt><dd>${formatAdminCount(dashboard.company_retained_bps / 100)}%</dd></div>
      </dl>
    </section>
    <section class="panel">
      <h2>Revenue allocation</h2>
      <p>${escapeHtml(dashboard.revenue_basis)}</p>
      ${revenueRows
        ? `<div class="admin-table-wrap"><table class="admin-revenue-table">
            <thead><tr><th>Currency</th><th>Collected</th><th>Your allocation</th><th>Company reserve</th></tr></thead>
            <tbody>${revenueRows}</tbody>
          </table></div>`
        : "<p>No successful subscription invoices have been recorded. Revenue allocations will appear here when real invoice payments are recorded.</p>"}
      <p class="form-help">Amounts are grouped by currency without conversion. Allocations are indicative shares of recorded invoice revenue, not legal equity or guaranteed payouts.</p>
    </section>
    <section class="panel">
      <h2>${escapeHtml(details.heading)}</h2>
      <dl class="admin-metrics">${metrics}</dl>
    </section>
    <section class="panel admin-sample-panel">
      <div class="admin-sample-heading">
        <h2>${escapeHtml(preview?.heading || "Role dashboard preview")}</h2>
        <span class="sample-data-badge">Sample data</span>
      </div>
      <p>Illustrative mockup only. These figures are not live company, security, or financial records.</p>
      <dl class="admin-metrics">${previewMetrics}</dl>
    </section>
  `;
}

function renderAdminAccount(dashboard) {
  $("#workspace-content").innerHTML = `
    <section class="panel admin-account-summary">
      <p class="form-help">${escapeHtml(dashboard.position)} administrator</p>
      <h2>${escapeHtml(dashboard.display_name || "Account")}</h2>
      <dl>
        <div><dt>NYNSA ID</dt><dd><strong>${escapeHtml(dashboard.nynsa_id || "Unavailable")}</strong></dd></div>
        <div><dt>Recovery email</dt><dd>${escapeHtml(dashboard.email || "Unavailable")}</dd></div>
      </dl>
      <p class="form-help">Your NYNSA ID is permanent. Your username, display name, recovery email, and password can be updated below.</p>
    </section>
    <section class="panel">
      <h2>Profile details</h2>
      <form class="admin-account-form" id="admin-profile-form" method="post">
        <label>Full name
          <input name="display_name" autocomplete="name" required minlength="2" maxlength="120" value="${escapeHtml(dashboard.display_name || "")}">
        </label>
        <label>Username
          <input name="username" autocomplete="username" required minlength="3" maxlength="32" pattern="[A-Za-z][A-Za-z0-9._-]{2,31}" value="${escapeHtml(dashboard.username || "")}">
        </label>
        <button class="submit-button" type="submit">Save profile details</button>
      </form>
    </section>
    <section class="panel">
      <h2>Recovery email</h2>
      <p>Changing this address requires verification. Your current recovery email stays active until Supabase confirms the new one.</p>
      <form class="admin-account-form" id="admin-recovery-email-form" method="post">
        <label>New recovery email
          <input name="email" type="email" autocomplete="email" required maxlength="254">
        </label>
        <button class="submit-button" type="submit">Request email change</button>
      </form>
    </section>
    <section class="panel">
      <h2>Change password</h2>
      <p>Use at least 8 characters. Your new password will be used for future NYNSA ID sign-ins.</p>
      <form class="admin-account-form" id="admin-password-form" method="post">
        <label>New password
          <span class="password-field">
            <input id="admin-account-new-password" name="password" type="password" autocomplete="new-password" required minlength="8" maxlength="128">
            <button class="password-toggle" type="button" data-password-input="admin-account-new-password" aria-label="Show new password">Show</button>
          </span>
        </label>
        <label>Confirm new password
          <span class="password-field">
            <input id="admin-account-confirm-password" name="confirm_password" type="password" autocomplete="new-password" required minlength="8" maxlength="128">
            <button class="password-toggle" type="button" data-password-input="admin-account-confirm-password" aria-label="Show password confirmation">Show</button>
          </span>
        </label>
        <button class="submit-button" type="submit">Change password</button>
      </form>
    </section>
  `;
}

$("#workspace-content").addEventListener("submit", async (event) => {
  const form = event.target.closest(
    "#admin-profile-form, #admin-recovery-email-form, #admin-password-form",
  );
  if (!form) return;
  event.preventDefault();
  const submit = form.querySelector('[type="submit"]');
  const values = Object.fromEntries(new FormData(form));
  submit.disabled = true;

  try {
    if (form.id === "admin-profile-form") {
      submit.textContent = "Saving profile…";
      await api("/api/v1/admin/profile", {
        method: "PATCH",
        body: JSON.stringify({
          display_name: values.display_name,
          username: values.username,
        }),
      });
      showToast("Profile details updated.");
      await renderWorkspaceView("account");
      return;
    }

    if (form.id === "admin-recovery-email-form") {
      submit.textContent = "Requesting verification…";
      await api("/api/v1/admin/recovery-email", {
        method: "POST",
        body: JSON.stringify({email: values.email}),
      });
      form.reset();
      showToast("Supabase accepted the change request. Confirm the new address using its verification instructions.");
      return;
    }

    if (values.password !== values.confirm_password) {
      throw new Error("The new passwords do not match.");
    }
    submit.textContent = "Changing password…";
    await api("/api/v1/auth/reset-password", {
      method: "POST",
      body: JSON.stringify({password: values.password}),
    });
    form.reset();
    showToast("Password changed. Use the new password for your next sign-in.");
  } catch (error) {
    showToast(error.message, true);
  } finally {
    if (submit.isConnected) {
      submit.disabled = false;
      submit.textContent = form.id === "admin-profile-form"
        ? "Save profile details"
        : form.id === "admin-recovery-email-form"
          ? "Request email change"
          : "Change password";
    }
  }
});

$("#workspace-content").addEventListener("click", (event) => {
  const button = event.target.closest(".password-toggle[data-password-input]");
  if (!button) return;
  const input = document.getElementById(button.dataset.passwordInput);
  if (!input) return;
  const show = input.type === "password";
  input.type = show ? "text" : "password";
  button.textContent = show ? "Hide" : "Show";
  button.setAttribute("aria-label", show ? "Hide password" : "Show password");
});

async function renderAdminCommunications(dashboard) {
  if (dashboard.position !== "Head of Marketing & Communications") {
    throw new Error("Communications access is not available for this position.");
  }
  const data = await api("/api/v1/admin/announcements");
  const items = data.announcements || [];
  const announcementList = items.length
    ? items.map((item) => `
      <article class="admin-announcement">
        <h3>${escapeHtml(item.title)}</h3>
        <p class="form-help">Draft saved ${escapeHtml(formatAdminDate(item.created_at))}</p>
        <p>${escapeHtml(item.body)}</p>
      </article>
    `).join("")
    : "<p>No draft announcements have been saved.</p>";

  $("#workspace-content").innerHTML = `
    <section class="panel admin-intro">
      <h2>Communications planning</h2>
      <p>Save private announcement drafts. Drafts are not published or sent to businesses.</p>
      <p class="admin-id-line">Your NYNSA ID: <strong>${escapeHtml(dashboard.nynsa_id || "Unavailable")}</strong></p>
    </section>
    <section class="panel">
      <h2>New draft</h2>
      <form class="admin-announcement-form" id="admin-announcement-form" method="post">
        <label>Title<input name="title" required minlength="3" maxlength="160"></label>
        <label>Message<textarea name="body" required minlength="10" maxlength="10000"></textarea></label>
        <button class="submit-button" type="submit">Save draft</button>
      </form>
    </section>
    <section class="panel">
      <h2>Saved drafts</h2>
      <div class="admin-announcement-list">${announcementList}</div>
    </section>
  `;

  $("#admin-announcement-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const submit = form.querySelector('[type="submit"]');
    const values = Object.fromEntries(new FormData(form));
    submit.disabled = true;
    submit.textContent = "Saving draft…";
    try {
      await api("/api/v1/admin/announcements", {
        method: "POST",
        body: JSON.stringify(values),
      });
      showToast("Draft saved.");
      await renderAdminWorkspaceView("communications");
    } catch (error) {
      showToast(error.message, true);
      submit.disabled = false;
      submit.textContent = "Save draft";
    }
  });
}

async function loadWorkspaceSelectors() {
  const businessSelect = $("#business-selector");
  const branchSelect = $("#branch-selector");
  const data = await api("/api/v1/workspaces");
  const workspaces = data.workspaces || [];
  businessSelect.replaceChildren();
  branchSelect.replaceChildren();

  for (const workspace of workspaces) {
    const business = workspace.business || {};
    const membership = workspace.membership || {};
    const option = document.createElement("option");
    option.value = business.id || membership.business_id;
    option.textContent = business.display_name || business.name || "Business";
    businessSelect.append(option);
  }
  businessSelect.hidden = workspaces.length < 2;

  const selected = workspaces.find(({business, membership}) =>
    (business?.id || membership?.business_id) === state.businessId
  ) || workspaces[0];
  if (!selected) {
    branchSelect.hidden = true;
    return;
  }

  state.businessId = selected.business?.id || selected.membership?.business_id || null;
  businessSelect.value = state.businessId;
  const branches = selected.membership?.branches || [];
  if (!branches.length) {
    branchSelect.hidden = true;
    state.branchId = null;
    return;
  }

  const membershipRole = selected.membership?.role_key || selected.membership?.role;
  if (membershipRole === "owner") {
    const allBranches = document.createElement("option");
    allBranches.value = "";
    allBranches.textContent = "All branches";
    branchSelect.append(allBranches);
  }
  for (const branch of branches) {
    const option = document.createElement("option");
    option.value = branch.id;
    option.textContent = branch.name;
    branchSelect.append(option);
  }
  branchSelect.hidden = branches.length < 2 && membershipRole !== "owner";
  if (state.branchId && branches.some((branch) => branch.id === state.branchId)) {
    branchSelect.value = state.branchId;
  } else if (membershipRole !== "owner" && branches.length) {
    state.branchId = branches[0].id;
    branchSelect.value = state.branchId;
  } else {
    state.branchId = null;
  }
  if (state.businessId) sessionStorage.setItem("nynsa-business-id", state.businessId);
  if (state.branchId) sessionStorage.setItem("nynsa-branch-id", state.branchId);
  else sessionStorage.removeItem("nynsa-branch-id");
}

async function changeWorkspace() {
  state.businessId = $("#business-selector").value || null;
  state.branchId = null;
  clearBusinessCache();
  $("#workspace-content").replaceChildren();
  await loadWorkspaceSelectors();
  sessionStorage.setItem("nynsa-business-id", state.businessId || "");
  await renderWorkspaceView("overview");
}

function clearBusinessCache() {
  state.businessData = null;
}

function escapeHtml(value) {
  const element = document.createElement("span");
  element.textContent = String(value ?? "");
  return element.innerHTML;
}

document.querySelectorAll(".nav-button").forEach((button) => {
  button.addEventListener("click", () => renderWorkspaceView(button.dataset.view));
});

async function signOut(reason = "Signed out") {
  let signOutFailed = false;
  try {
    if (state.accessToken || state.developmentToken) {
      await api("/api/v1/auth/logout", {method: "POST"});
    }
  } catch {
    signOutFailed = true;
  }
  state.accessToken = null;
  state.refreshToken = null;
  state.developmentToken = null;
  state.businessId = null;
  state.branchId = null;
  state.portal = "business";
  state.position = "";
  state.destination = "/business/overview";
  state.mustChangePassword = false;
  window.clearTimeout(idleTimer);
  clearBusinessCache();
  $("#workspace-layout").hidden = true;
  $("#auth-layout").hidden = false;
  for (const key of ["nynsa-access-token", "nynsa-refresh-token", "nynsa-development-token",
    "nynsa-business-id", "nynsa-branch-id", "nynsa-portal", "nynsa-position", "nynsa-destination"]) {
    sessionStorage.removeItem(key);
  }
  sessionStorage.removeItem("nynsa-must-change-password");
  setAuthState(AUTH_STATES.LOGIN);
  showToast(signOutFailed ? `${reason} Local data was cleared, but the server could not confirm sign-out.` : reason, signOutFailed);
}

async function handleSessionCheckFailure(error, destination) {
  if (sessionFailureAction(error.status) === "sign-out") {
    await signOut("Please sign in again.");
    return;
  }
  scheduleIdleSignOut();
  try {
    await showWorkspace(destination);
  } catch (workspaceError) {
    showToast(workspaceError.message, true);
  }
  showToast(sessionFailureMessage(error.status), true);
}

$("#workspace-signout").addEventListener("click", () => signOut());

function scheduleIdleSignOut() {
  window.clearTimeout(idleTimer);
  if (!state.accessToken && !state.developmentToken) return;
  idleTimer = window.setTimeout(
    () => signOut("Signed out after 15 minutes of inactivity"),
    IDLE_TIMEOUT
  );
}

for (const eventName of ["pointerdown", "keydown", "input", "click"]) {
  document.addEventListener(eventName, scheduleIdleSignOut, {passive: true});
}

async function handleUsernameSignIn(event) {
  event.preventDefault();
  const form = event.currentTarget;
  const submit = form.querySelector('[type="submit"]');
  submit.disabled = true;
  submit.textContent = "Verifying access…";
  showAuthMessage("");

  try {
    const formPayload = Object.fromEntries(new FormData(form));
    const payload = {
      username: formPayload.username,
      password: formPayload.password,
    };
    if (formPayload.context) {
      const [business_uid, position] = formPayload.context.split("|");
      payload.business_uid = business_uid;
      payload.position = position;
    }
    if (formPayload.mfa_code) payload.mfa_code = formPayload.mfa_code;

    const response = await fetch("/api/v1/auth/username/login", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(payload),
    });
    const body = await response.json();
    if (!response.ok) {
      throw new Error(body.error?.message || "Those details don’t match");
    }
    if (body.context_required && Array.isArray(body.contexts)) {
      const field = $("#login-context-field");
      const select = $("#login-context");
      select.replaceChildren(new Option("Select your workspace", ""));
      for (const context of body.contexts) {
        select.add(new Option(context.label, `${context.business_uid}|${context.position}`));
      }
      field.hidden = false;
      select.disabled = false;
      select.required = true;
      showAuthMessage("Choose the business and role you want to enter.");
      return;
    }
    if (body.mfa_required) {
      const mfaField = form.querySelector(".mfa-field");
      mfaField.hidden = false;
      mfaField.querySelector("input").required = true;
      showAuthMessage("Enter the current code from your authenticator app, then continue.");
      return;
    }
    if (body.mfa_enrollment_required) {
      await beginMfaEnrollment(body);
      return;
    }
    await establishSession(body);
  } catch (error) {
    showAuthMessage(error.message);
  } finally {
    submit.disabled = false;
    submit.textContent = "Sign in";
  }
}

$("#username-login-form").addEventListener("submit", handleUsernameSignIn);
$("#username-login-form [name='username']").addEventListener("input", () => {
  const field = $("#login-context-field");
  const select = $("#login-context");
  field.hidden = true;
  select.disabled = true;
  select.required = false;
  select.replaceChildren(new Option("Select your workspace", ""));
});

async function beginMfaEnrollment(login) {
  if (!login.setup_token || !login.portal || !login.position) {
    throw new Error("Authenticator setup could not be started. Please sign in again.");
  }

  state.pendingMfaToken = login.setup_token;
  state.pendingMfaContext = {
    portal: login.portal,
    position: login.position,
    business_id: login.business_id || null,
    branch_id: login.branch_id || null,
  };
  try {
    const response = await fetch("/api/v1/auth/mfa/enroll", {
      method: "POST",
      headers: {Authorization: `Bearer ${state.pendingMfaToken}`},
    });
    const body = await response.json();
    if (!response.ok) {
      throw new Error(body.error?.message || "Authenticator setup could not be started.");
    }
    if (
      !body.factor_id
      || !body.secret
      || !/^data:image\/(?:svg\+xml|png);/i.test(body.qr_code || "")
    ) {
      throw new Error("The authenticator setup response was incomplete.");
    }

    state.pendingMfaFactorId = body.factor_id;
    $("#mfa-enrollment-qr").src = body.qr_code;
    $("#mfa-enrollment-secret").textContent = body.secret;
    $("#mfa-enrollment-message").hidden = true;
    $("#mfa-enrollment-form").reset();
    $("#mfa-enrollment-dialog").showModal();
  } catch (error) {
    const signedOut = await discardMfaSetup();
    throw new Error(
      signedOut
        ? error.message
        : `${error.message} The pending session could not be ended; sign in again after it expires.`,
    );
  }
}

async function discardMfaSetup() {
  const token = state.pendingMfaToken;
  state.pendingMfaToken = null;
  state.pendingMfaFactorId = null;
  state.pendingMfaContext = null;
  clearMfaEnrollmentMaterial();
  if (!token) return true;

  try {
    const response = await fetch("/api/v1/auth/logout", {
      method: "POST",
      headers: {Authorization: `Bearer ${token}`},
    });
    return response.ok;
  } catch {
    return false;
  }
}

function clearMfaEnrollmentMaterial() {
  $("#mfa-enrollment-qr").removeAttribute("src");
  $("#mfa-enrollment-secret").textContent = "";
}

async function cancelMfaEnrollment() {
  const signedOut = await discardMfaSetup();
  $("#mfa-enrollment-dialog").close();
  $("#mfa-enrollment-form").reset();
  $("#mfa-enrollment-message").hidden = true;
  showAuthMessage("");
  if (!signedOut) {
    showToast("Setup was canceled locally, but the pending session could not be ended.", true);
  }
}

$("#mfa-enrollment-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const submit = form.querySelector('[type="submit"]');
  const message = $("#mfa-enrollment-message");
  const code = new FormData(form).get("code");
  let tokenToRevoke = null;
  submit.disabled = true;
  submit.textContent = "Verifying code…";
  message.hidden = true;

  try {
    if (!state.pendingMfaToken || !state.pendingMfaFactorId || !state.pendingMfaContext) {
      throw new Error("Authenticator setup expired. Please sign in again.");
    }
    const verification = await fetch("/api/v1/auth/mfa/verify-enrollment", {
      method: "POST",
      headers: {
        Authorization: `Bearer ${state.pendingMfaToken}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        factor_id: state.pendingMfaFactorId,
        code,
      }),
    });
    const verified = await verification.json();
    if (!verification.ok) {
      throw new Error(verified.error?.message || "The authenticator code could not be verified.");
    }
    tokenToRevoke = verified.access_token;
    if (!verified.access_token || !verified.refresh_token) {
      throw new Error("The verified session could not be established. Please sign in again.");
    }

    const context = state.pendingMfaContext;
    const refreshResponse = await fetch("/api/v1/auth/refresh", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({
        refresh_token: verified.refresh_token,
        portal: context.portal,
        position: context.position,
        business_id: context.business_id,
        branch_id: context.branch_id,
      }),
    });
    const session = await refreshResponse.json();
    if (!refreshResponse.ok) {
      throw new Error(session.error?.message || "The verified session could not be established.");
    }

    tokenToRevoke = session.access_token || verified.access_token;
    state.pendingMfaToken = null;
    state.pendingMfaFactorId = null;
    state.pendingMfaContext = null;
    $("#mfa-enrollment-dialog").close();
    clearMfaEnrollmentMaterial();
    form.reset();
    await establishSession(session);
    tokenToRevoke = null;
    showToast("Authenticator verified.");
  } catch (error) {
    if (tokenToRevoke) {
      state.pendingMfaToken = tokenToRevoke;
      const signedOut = await discardMfaSetup();
      $("#mfa-enrollment-dialog").close();
      form.reset();
      showAuthMessage(
        signedOut
          ? "Authenticator setup is complete. Sign in again with your authenticator code."
          : "Authenticator setup is complete, but the session could not be ended. Contact support before signing in again.",
      );
    } else {
      message.textContent = error.message;
      message.hidden = false;
    }
  } finally {
    submit.disabled = false;
    submit.textContent = "Verify and continue";
  }
});

$("#mfa-enrollment-cancel").addEventListener("click", () => {
  cancelMfaEnrollment().catch((error) => showToast(error.message, true));
});

$("#mfa-enrollment-dialog").addEventListener("cancel", (event) => {
  event.preventDefault();
  cancelMfaEnrollment().catch((error) => showToast(error.message, true));
});

async function establishSession(session) {
  if (!session.access_token) {
    throw new Error("The server did not return a verified session.");
  }
  state.accessToken = session.access_token;
  state.refreshToken = session.refresh_token || null;
  state.businessId = session.business_id || null;
  state.branchId = session.branch_id || null;
  state.portal = session.portal || "business";
  state.position = session.position || session.role || "";
  state.destination = session.destination || "/business/overview";
  state.mustChangePassword = Boolean(session.must_change_password);
  state.developmentToken = null;
  sessionStorage.setItem("nynsa-access-token", state.accessToken);
  if (state.refreshToken) {
    sessionStorage.setItem("nynsa-refresh-token", state.refreshToken);
  }
  if (state.businessId) sessionStorage.setItem("nynsa-business-id", state.businessId);
  if (state.branchId) sessionStorage.setItem("nynsa-branch-id", state.branchId);
  sessionStorage.setItem("nynsa-portal", state.portal);
  sessionStorage.setItem("nynsa-position", state.position);
  sessionStorage.setItem("nynsa-destination", state.destination);
  if (state.mustChangePassword) {
    sessionStorage.setItem("nynsa-must-change-password", "true");
  } else {
    sessionStorage.removeItem("nynsa-must-change-password");
  }

  if (session.must_change_password) {
    setAuthState(AUTH_STATES.PASSWORD_CHANGE);
    return;
  }
  try {
    await api("/api/v1/me");
  } catch (error) {
    await handleSessionCheckFailure(error, session.destination);
    return;
  }
  scheduleIdleSignOut();
  try {
    await showWorkspace(session.destination);
  } catch (error) {
    if (sessionFailureAction(error.status) === "sign-out") {
      await signOut("Please sign in again.");
    } else {
      showToast(error.message, true);
    }
  }
}

$("#password-change-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const submit = form.querySelector('[type="submit"]');
  const values = Object.fromEntries(new FormData(form));
  if (values.password !== values.confirm_password) {
    showAuthMessage("The new passwords do not match.");
    return;
  }
  submit.disabled = true;
  submit.textContent = "Saving password…";
  showAuthMessage("");
  try {
    if (state.recoveryToken) {
      const response = await fetch("/api/v1/auth/reset-password", {
        method: "POST",
        headers: {
          "Authorization": `Bearer ${state.recoveryToken}`,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({password: values.password}),
      });
      const body = await response.json();
      if (!response.ok) {
        throw new Error(body.error?.message || "Password reset could not be completed.");
      }
      state.recoveryToken = null;
      form.reset();
      setAuthState(AUTH_STATES.LOGIN);
      showToast("Password reset. Sign in with your new password.");
      return;
    }
    await api("/api/v1/auth/reset-password", {
      method: "POST",
      body: JSON.stringify({password: values.password}),
    });
    form.reset();
    const session = {
      access_token: state.accessToken,
      refresh_token: state.refreshToken,
      business_id: state.businessId,
      branch_id: state.branchId,
      portal: state.portal,
      position: state.position,
      destination: state.destination,
    };
    await establishSession(session);
    showToast("Password updated.");
  } catch (error) {
    showAuthMessage(error.message);
  } finally {
    submit.disabled = false;
    submit.textContent = "Save new password";
  }
});

$("#forgot-password-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const submit = form.querySelector('[type="submit"]');
  submit.disabled = true;
  const payload = Object.fromEntries(new FormData(form));
  try {
    const response = await fetch("/api/v1/auth/recover", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(payload),
    });
    const body = await response.json();
    if (!response.ok) throw new Error(body.error?.message || "Recovery request failed");
    form.reset();
    showToast(body.message);
  } catch (error) {
    showToast(error.message, true);
  } finally {
    submit.disabled = false;
  }
});

$("#forgot-username-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const submit = form.querySelector('[type="submit"]');
  const values = Object.fromEntries(new FormData(form));
  submit.disabled = true;
  showAuthMessage("");
  try {
    if (!state.usernameRecoveryStarted) {
      const response = await fetch("/api/v1/auth/username/recover", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({email: values.email}),
      });
      const body = await response.json();
      if (!response.ok) {
        throw new Error(body.error?.message || "Username recovery is unavailable.");
      }
      state.usernameRecoveryStarted = true;
      form.elements.email.readOnly = true;
      $("#username-recovery-code-field").hidden = false;
      form.elements.code.disabled = false;
      form.elements.code.required = true;
      submit.textContent = "Verify and show username";
      showAuthMessage(body.message, true);
      return;
    }

    const response = await fetch("/api/v1/auth/username/recover/verify", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({email: values.email, code: values.code}),
    });
    const body = await response.json();
    if (!response.ok) {
      throw new Error(body.error?.message || "That verification code is invalid or expired.");
    }
    form.reset();
    state.usernameRecoveryStarted = false;
    $("#username-recovery-code-field").hidden = true;
    form.elements.code.disabled = true;
    form.elements.code.required = false;
    submit.textContent = "Send verification code";
    setAuthState(AUTH_STATES.LOGIN);
    showAuthMessage(`Your username is ${body.username}. Sign in with it and your password.`, true);
  } catch (error) {
    showAuthMessage(error.message);
  } finally {
    submit.disabled = false;
  }
});

$("#privacy-security").addEventListener("click", () => openDialog("privacy-dialog"));
$("#need-assistance").addEventListener("click", () => openDialog("support-dialog"));

document.querySelectorAll("[data-close-dialog]").forEach((button) => {
  button.addEventListener("click", () => button.closest("dialog")?.close());
});

document.querySelectorAll("[data-back-selection]").forEach((button) => {
  button.addEventListener("click", () => setAuthState(state.returnState));
});

$("#forgot-back").addEventListener("click", () => setAuthState(AUTH_STATES.LOGIN));

document.querySelectorAll("[data-back-signin]").forEach((button) => {
  button.addEventListener("click", () => {
    setAuthState(state.returnState);
  });
});

$("#business-selector").addEventListener("change", () => {
  changeWorkspace().catch((error) => showToast(error.message, true));
});

$("#branch-selector").addEventListener("change", () => {
  state.branchId = $("#branch-selector").value || null;
  if (state.branchId) sessionStorage.setItem("nynsa-branch-id", state.branchId);
  else sessionStorage.removeItem("nynsa-branch-id");
  clearBusinessCache();
  $("#workspace-content").replaceChildren();
  renderWorkspaceView("overview");
});

document.querySelectorAll(".password-toggle").forEach((button) => {
  button.addEventListener("click", () => {
    const form = document.getElementById(button.dataset.passwordTarget);
    const input = form?.querySelector('input[type="password"], input[type="text"][name="password"]');
    if (!input) return;
    const show = input.type === "password";
    input.type = show ? "text" : "password";
    button.textContent = show ? "Hide" : "Show";
    button.setAttribute("aria-label", show ? "Hide password" : "Show password");
  });
});

setAuthState(AUTH_STATES.LOGIN);

const recoveryParams = new URLSearchParams(window.location.hash.slice(1));
const isUsernameRecoveryLink = recoveryParams.get("type") === "magiclink";
if (isUsernameRecoveryLink) {
  const accessToken = recoveryParams.get("access_token");
  window.history.replaceState(null, document.title, window.location.pathname);
  for (const key of [
    "nynsa-access-token",
    "nynsa-refresh-token",
    "nynsa-development-token",
    "nynsa-business-id",
    "nynsa-branch-id",
    "nynsa-portal",
    "nynsa-position",
    "nynsa-destination",
    "nynsa-must-change-password",
  ]) {
    sessionStorage.removeItem(key);
  }
  state.accessToken = null;
  state.refreshToken = null;
  state.developmentToken = null;
  state.businessId = null;
  state.branchId = null;
  if (accessToken && !recoveryParams.has("error")) {
    fetch("/api/v1/auth/username/recover/verify-link", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({access_token: accessToken}),
    })
      .then(async (response) => {
        const body = await response.json();
        if (!response.ok) {
          throw new Error(body.error?.message || "That verification link is invalid or expired.");
        }
        showAuthMessage(`Your username is ${body.username}. Sign in with it and your password.`, true);
      })
      .catch((error) => showAuthMessage(error.message));
  } else {
    showAuthMessage("This username recovery link is invalid or expired. Request a new one.");
  }
} else if (recoveryParams.get("type") === "recovery") {
  const recoveryToken = recoveryParams.get("access_token");
  window.history.replaceState(
    null,
    document.title,
    `${window.location.pathname}${window.location.search}`,
  );
  for (const key of [
    "nynsa-access-token",
    "nynsa-refresh-token",
    "nynsa-development-token",
    "nynsa-business-id",
    "nynsa-branch-id",
    "nynsa-portal",
    "nynsa-position",
    "nynsa-destination",
    "nynsa-must-change-password",
  ]) {
    sessionStorage.removeItem(key);
  }
  state.accessToken = null;
  state.refreshToken = null;
  state.developmentToken = null;
  state.businessId = null;
  state.branchId = null;
  if (recoveryToken && !recoveryParams.has("error")) {
    state.recoveryToken = recoveryToken;
    setAuthState(AUTH_STATES.PASSWORD_CHANGE);
  } else {
    showAuthMessage("This password reset link is invalid or expired. Request a new one.");
  }
} else if (state.accessToken || state.developmentToken) {
  if (state.mustChangePassword) {
    setAuthState(AUTH_STATES.PASSWORD_CHANGE);
  } else api("/api/v1/me")
    .then(async () => {
      scheduleIdleSignOut();
      try {
        await showWorkspace(state.destination);
      } catch (error) {
        if (sessionFailureAction(error.status) === "sign-out") {
          await signOut("Please sign in again.");
        } else {
          showToast(error.message, true);
        }
      }
    })
    .catch((error) => handleSessionCheckFailure(error, state.destination));
}
