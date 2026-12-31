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
  $("#admin-engineering-nav").hidden = !(
    isAdministrator && state.position === "CTO"
  );
  $("#admin-operations-nav").hidden = !(
    isAdministrator && state.position === "COO"
  );
  $("#admin-marketing-nav").hidden = !(
    isAdministrator && state.position === "Head of Marketing & Communications"
  );
  $("#admin-finance-nav").hidden = !(
    isAdministrator && ["CEO", "CFO"].includes(state.position)
  );
  $("#admin-notifications-nav").hidden = !(
    isAdministrator && state.position === "CEO"
  );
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
    engineering: "Engineering",
    operations: "Operations",
    marketing: "Marketing",
    finance: "Finance",
    "admin-notifications": "Company notices",
  };
  const content = $("#workspace-content");
  if (state.portal === "administrator") {
    const adminView = view === "account"
      ? "account"
      : view === "communications" && state.position === "Head of Marketing & Communications"
        ? "communications"
        : view === "engineering" && state.position === "CTO"
          ? "engineering"
          : view === "operations" && state.position === "COO"
            ? "operations"
            : view === "marketing" && state.position === "Head of Marketing & Communications"
              ? "marketing"
              : view === "finance" && ["CEO", "CFO"].includes(state.position)
                ? "finance"
                : view === "admin-notifications" && state.position === "CEO"
                  ? "admin-notifications"
                  : "overview";
    $("#workspace-title").textContent = adminView === "account"
      ? "Account settings"
      : adminView === "overview"
        ? `${state.position} dashboard`
        : titles[adminView] || `${state.position} dashboard`;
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
    department: "engineering",
    description: "Engineering delivery, platform security, and technical work.",
    heading: "Authentication activity · last 24 hours",
    metrics: [
      ["Successful sign-ins", "sign_in_successes_24h"],
      ["Failed sign-ins", "sign_in_failures_24h"],
    ],
  },
  COO: {
    department: "operations",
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
    department: "finance",
    description: "Subscription activity and recorded invoice collections.",
    heading: "Billing activity",
    metrics: [
      ["Active subscriptions", "subscriptions_active"],
      ["Successful invoices", "invoices_successful"],
      ["Pending invoices", "invoices_pending"],
    ],
  },
  "Head of Marketing & Communications": {
    department: "marketing",
    description: "Communications planning and your revenue allocation.",
    heading: "Communications planning",
    metrics: [["Draft announcements", "announcements_drafts"]],
  },
};

const ADMIN_WORK_ITEM_TYPES = {
  engineering: [
    ["project", "Project"],
    ["task", "Task"],
    ["milestone", "Milestone"],
    ["issue", "Technical issue"],
    ["resource", "Documentation or resource"],
  ],
  operations: [
    ["project", "Project"],
    ["task", "Task"],
    ["process", "Business process"],
    ["issue", "Operational issue"],
  ],
  marketing: [
    ["campaign", "Campaign"],
    ["task", "Task"],
    ["calendar_event", "Communications calendar item"],
    ["content_plan", "Content plan"],
    ["resource", "Brand resource"],
  ],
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

function formatAdminCalendarDate(value) {
  if (!value) return "Not set";
  const date = new Date(`${value}T00:00:00`);
  return Number.isNaN(date.valueOf())
    ? "Date unavailable"
    : new Intl.DateTimeFormat(undefined, {dateStyle: "medium"}).format(date);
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
  if (view === "engineering" || view === "operations" || view === "marketing") {
    const items = await renderAdminWorkItems(dashboard, view);
    if (view === "marketing") {
      await renderAdminCampaignMetrics(dashboard, items);
    }
    return;
  }
  if (view === "finance") {
    await renderAdminFinancialRecords(dashboard);
    return;
  }
  if (view === "admin-notifications") {
    await renderAdminNotifications(dashboard);
    return;
  }

  const details = ADMIN_DASHBOARD_DETAILS[dashboard.position];
  if (!details) throw new Error("This administrator dashboard is not configured.");
  await renderAdminOverview(dashboard, details);
}

async function renderAdminOverview(dashboard, details) {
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
  const [workItems, notifications, audit] = await Promise.all([
    api("/api/v1/admin/work-items"),
    api("/api/v1/admin/notifications"),
    api("/api/v1/admin/audit"),
  ]);
  const departmentSummary = ["engineering", "operations", "marketing"].map((department) => {
    const items = (workItems.items || []).filter((item) => item.department === department);
    const active = items.filter((item) => !["completed", "cancelled"].includes(item.status)).length;
    const completed = items.filter((item) => item.status === "completed").length;
    const label = department[0].toUpperCase() + department.slice(1);
    return `
      <div><dt>${escapeHtml(label)} active work</dt><dd>${formatAdminCount(active)}</dd></div>
      <div><dt>${escapeHtml(label)} completed / total</dt><dd>${formatAdminCount(completed)} / ${formatAdminCount(items.length)}</dd></div>
    `;
  }).join("");
  const visibleNotifications = (notifications.notifications || [])
    .filter((item) => item.status === "published")
    .slice(0, 5);
  const notificationContent = visibleNotifications.length
    ? visibleNotifications.map((item) => `
      <article class="admin-notification">
        <h3>${escapeHtml(item.title)}</h3>
        <p>${escapeHtml(item.body)}</p>
        <p class="form-help">Published ${escapeHtml(formatAdminDate(item.published_at))}</p>
      </article>
    `).join("")
    : "<p>No published company notices are available for this account.</p>";
  const auditContent = (audit.events || []).slice(0, 8);
  const activityContent = auditContent.length
    ? `<ul class="admin-activity-list">${auditContent.map((event) => `
        <li>
          <strong>${escapeHtml(event.actor_display_name)} · ${escapeHtml(event.actor_position)}</strong>
          <span>${escapeHtml(event.operation)} ${escapeHtml(event.resource_type.replaceAll("_", " "))}</span>
          <span>${escapeHtml(formatAdminDate(event.created_at))}</span>
        </li>
      `).join("")}</ul>`
    : "<p>No administrator activity has been recorded yet.</p>";
  const currentProjects = (workItems.items || [])
    .filter((item) =>
      ["project", "campaign"].includes(item.item_type)
      && !["completed", "cancelled"].includes(item.status)
    )
    .slice(0, 10);
  const projectContent = currentProjects.length
    ? `<ul class="admin-activity-list">${currentProjects.map((item) => `
        <li>
          <strong>${escapeHtml(item.title)}</strong>
          <span>${escapeHtml(item.department)} · ${escapeHtml(item.status.replaceAll("_", " "))}</span>
          <span>Due ${escapeHtml(formatAdminCalendarDate(item.due_at))}</span>
        </li>
      `).join("")}</ul>`
    : "<p>No current projects or campaigns have been recorded.</p>";

  $("#workspace-content").innerHTML = `
    <section class="panel admin-intro">
      <h2>${escapeHtml(dashboard.display_name || dashboard.position)}</h2>
      <p>${escapeHtml(details.description)}</p>
      <p class="admin-id-line">Your NYNSA ID: <strong>${escapeHtml(dashboard.nynsa_id || "Unavailable")}</strong></p>
      <dl class="admin-highlight">
        <div><dt>Revenue-sharing entitlement · not equity</dt><dd>${Number.isFinite(share) ? (share / 100).toFixed(2) : "—"}%</dd></div>
        <div><dt>Unallocated revenue share</dt><dd>${formatAdminCount(dashboard.company_retained_bps / 100)}%</dd></div>
      </dl>
    </section>
    <section class="panel">
      <h2>Recorded subscription revenue allocation</h2>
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
    ${dashboard.position === "CEO" ? `
      <section class="panel">
        <h2>Department work overview</h2>
        <dl class="admin-metrics">${departmentSummary}</dl>
      </section>
      <section class="panel">
        <h2>Current projects and campaigns</h2>
        ${projectContent}
      </section>
      <section class="panel">
        <h2>Company ownership</h2>
        <p>No verified equity or shareholder ledger exists in the current database. The revenue-sharing percentages above are separate from legal ownership and must not be treated as equity.</p>
      </section>
    ` : ""}
    <section class="panel">
      <h2>Company notices</h2>
      <div class="admin-notification-list">${notificationContent}</div>
    </section>
    <section class="panel">
      <h2>Recent administrator activity</h2>
      ${activityContent}
    </section>
  `;
}

async function renderAdminWorkItems(dashboard, department) {
  const canManage = state.position === ({
    engineering: "CTO",
    operations: "COO",
    marketing: "Head of Marketing & Communications",
  })[department];
  const data = await api(`/api/v1/admin/work-items?department=${encodeURIComponent(department)}`);
  const items = data.items || [];
  const readiness = department === "engineering"
    ? await api("/api/v1/ready")
    : null;
  const itemMap = new Map(items.map((item) => [item.id, item]));
  const parentTypes = {
    engineering: new Set(["project"]),
    operations: new Set(["project", "process"]),
    marketing: new Set(["campaign"]),
  }[department];
  const parentOptions = items
    .filter((item) => parentTypes.has(item.item_type))
    .map((item) => `<option value="${escapeHtml(item.id)}">${escapeHtml(item.title)}</option>`)
    .join("");
  const itemRows = items.length
    ? items.map((item) => `
      <tr>
        <th scope="row">${escapeHtml(item.title)}</th>
        <td>${escapeHtml(item.item_type.replaceAll("_", " "))}</td>
        <td>${escapeHtml(item.status.replaceAll("_", " "))}</td>
        <td>${escapeHtml(item.priority)}</td>
        <td>${escapeHtml(item.assignee || "Unassigned")}</td>
        <td>${escapeHtml(formatAdminCalendarDate(item.due_at))}</td>
        ${canManage ? `<td><button class="table-action" type="button" data-edit-work-item="${escapeHtml(item.id)}">Edit</button></td>` : ""}
      </tr>
    `).join("")
    : `<tr><td colspan="${canManage ? 7 : 6}">No ${escapeHtml(department)} records have been added.</td></tr>`;
  const typeOptions = ADMIN_WORK_ITEM_TYPES[department].map(([value, label]) =>
    `<option value="${value}">${escapeHtml(label)}</option>`
  ).join("");

  $("#workspace-content").innerHTML = `
    <section class="panel admin-intro">
      <h2>${escapeHtml(dashboard.display_name || dashboard.position)}</h2>
      <p>${escapeHtml(ADMIN_DASHBOARD_DETAILS[dashboard.position].description)}</p>
      <p class="admin-id-line">Your NYNSA ID: <strong>${escapeHtml(dashboard.nynsa_id || "Unavailable")}</strong></p>
    </section>
    ${canManage ? `
      <section class="panel">
        <h2>Record ${escapeHtml(department)} work</h2>
        <form class="admin-record-form" id="admin-work-item-form">
          <input type="hidden" name="record_id">
          <label>Type<select name="item_type" required>${typeOptions}</select></label>
          <label>Title<input name="title" required minlength="3" maxlength="160"></label>
          <label>Description<textarea name="description" maxlength="10000"></textarea></label>
          <div class="admin-form-grid">
            <label>Parent project/process/campaign<select name="parent_id">
              <option value="">None</option>${parentOptions}
            </select></label>
            <label>Status<select name="status" required>
              <option value="planned">Planned</option>
              <option value="in_progress">In progress</option>
              <option value="blocked">Blocked</option>
              <option value="completed">Completed</option>
              <option value="cancelled">Cancelled</option>
            </select></label>
            <label>Priority<select name="priority" required>
              <option value="low">Low</option><option value="normal" selected>Normal</option>
              <option value="high">High</option><option value="urgent">Urgent</option>
            </select></label>
            <label>Assignee<input name="assignee" maxlength="120"></label>
            <label>Start date<input name="starts_at" type="date"></label>
            <label>Due date<input name="due_at" type="date"></label>
          </div>
          <div class="admin-form-actions">
            <button class="submit-button" type="submit">Save record</button>
            <button class="back-button" type="button" data-cancel-record-edit hidden>Cancel edit</button>
          </div>
        </form>
      </section>
    ` : ""}
    <section class="panel">
      <h2>${escapeHtml(department[0].toUpperCase() + department.slice(1))} records</h2>
      ${readiness ? `
        <p class="admin-service-status">
          API: <strong>${escapeHtml(readiness.status || "unknown")}</strong>
          · Database: <strong>${escapeHtml(readiness.database || "unknown")}</strong>
        </p>
      ` : ""}
      <div class="admin-table-wrap">
        <table class="admin-record-table">
          <thead><tr><th>Title</th><th>Type</th><th>Status</th><th>Priority</th><th>Assignee</th><th>Due</th>${canManage ? "<th>Action</th>" : ""}</tr></thead>
          <tbody>${itemRows}</tbody>
        </table>
      </div>
      <p class="form-help">Records are stored persistently. Assignees are entered as names because this platform does not yet have an internal employee directory.</p>
    </section>
  `;

  if (!canManage) return items;
  const form = $("#admin-work-item-form");
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const submit = form.querySelector('[type="submit"]');
    const values = Object.fromEntries(new FormData(form));
    const itemId = values.record_id;
    delete values.record_id;
    values.department = department;
    if (!values.assignee) values.assignee = null;
    if (!values.parent_id) values.parent_id = null;
    if (!values.starts_at) values.starts_at = null;
    if (!values.due_at) values.due_at = null;
    submit.disabled = true;
    try {
      await api(itemId
        ? `/api/v1/admin/work-items/${encodeURIComponent(itemId)}`
        : "/api/v1/admin/work-items", {
        method: itemId ? "PATCH" : "POST",
        body: JSON.stringify(values),
      });
      showToast(itemId ? "Work record updated." : "Work record saved.");
      await renderWorkspaceView(department);
    } catch (error) {
      showToast(error.message, true);
      submit.disabled = false;
    }
  });
  for (const editButton of $("#workspace-content").querySelectorAll("[data-edit-work-item]")) {
    editButton.addEventListener("click", () => {
      const item = itemMap.get(editButton.dataset.editWorkItem);
      if (!item) return;
      form.elements.record_id.value = item.id;
      form.elements.item_type.value = item.item_type;
      form.elements.title.value = item.title;
      form.elements.description.value = item.description;
      form.elements.parent_id.value = item.parent_id || "";
      form.elements.status.value = item.status;
      form.elements.priority.value = item.priority;
      form.elements.assignee.value = item.assignee || "";
      form.elements.starts_at.value = item.starts_at || "";
      form.elements.due_at.value = item.due_at || "";
      form.querySelector('[type="submit"]').textContent = "Update record";
      form.querySelector("[data-cancel-record-edit]").hidden = false;
      form.scrollIntoView({behavior: "smooth", block: "start"});
    });
  }
  form.querySelector("[data-cancel-record-edit]").addEventListener("click", () => {
    form.reset();
    form.elements.record_id.value = "";
    form.querySelector('[type="submit"]').textContent = "Save record";
    form.querySelector("[data-cancel-record-edit]").hidden = true;
  });
  return items;
}

async function renderAdminCampaignMetrics(dashboard, workItems) {
  const campaigns = workItems.filter((item) => item.item_type === "campaign");
  const campaignMap = new Map(campaigns.map((campaign) => [campaign.id, campaign.title]));
  const data = await api("/api/v1/admin/campaign-metrics");
  const metrics = data.metrics || [];
  const metricMap = new Map(metrics.map((metric) => [metric.id, metric]));
  const rows = metrics.length
    ? metrics.map((metric) => `
      <tr>
        <th scope="row">${escapeHtml(campaignMap.get(metric.campaign_id) || "Campaign")}</th>
        <td>${escapeHtml(metric.metric_name)}</td>
        <td>${escapeHtml(metric.metric_value)} ${escapeHtml(metric.unit)}</td>
        <td>${escapeHtml(formatAdminCalendarDate(metric.measured_at))}</td>
        <td>${escapeHtml(metric.source)}</td>
        <td><button class="table-action" type="button" data-edit-campaign-metric="${escapeHtml(metric.id)}">Edit</button></td>
      </tr>
    `).join("")
    : `<tr><td colspan="6">No campaign performance metrics have been entered.</td></tr>`;
  const campaignOptions = campaigns.map((campaign) =>
    `<option value="${escapeHtml(campaign.id)}">${escapeHtml(campaign.title)}</option>`
  ).join("");

  $("#workspace-content").insertAdjacentHTML("beforeend", `
    <section class="panel">
      <h2>Campaign performance</h2>
      <p>Record verified campaign results with their measurement date and source. No analytics provider is connected, so this dashboard does not invent reach or engagement figures.</p>
      <form class="admin-record-form" id="admin-campaign-metric-form">
        <input type="hidden" name="record_id">
        <div class="admin-form-grid">
          <label>Campaign<select name="campaign_id" required ${campaigns.length ? "" : "disabled"}>
            ${campaigns.length ? campaignOptions : '<option value="">Create a campaign first</option>'}
          </select></label>
          <label>Metric<input name="metric_name" required minlength="2" maxlength="100" placeholder="Reach, clicks, conversions"></label>
          <label>Value<input name="metric_value" type="number" min="0" step="0.0001" required></label>
          <label>Unit<input name="unit" required maxlength="24" placeholder="people, clicks, percent"></label>
          <label>Measured on<input name="measured_at" type="date" required></label>
          <label>Source<input name="source" required minlength="3" maxlength="200" placeholder="Analytics report or source reference"></label>
        </div>
        <div class="admin-form-actions">
          <button class="submit-button" type="submit" ${campaigns.length ? "" : "disabled"}>Save metric</button>
          <button class="back-button" type="button" data-cancel-record-edit hidden>Cancel edit</button>
        </div>
      </form>
      <div class="admin-table-wrap">
        <table class="admin-record-table">
          <thead><tr><th>Campaign</th><th>Metric</th><th>Value</th><th>Date</th><th>Source</th><th>Action</th></tr></thead>
          <tbody>${rows}</tbody>
        </table>
      </div>
    </section>
  `);

  const form = $("#admin-campaign-metric-form");
  if (!campaigns.length) return;
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const submit = form.querySelector('[type="submit"]');
    const values = Object.fromEntries(new FormData(form));
    const metricId = values.record_id;
    delete values.record_id;
    submit.disabled = true;
    try {
      await api(metricId
        ? `/api/v1/admin/campaign-metrics/${encodeURIComponent(metricId)}`
        : "/api/v1/admin/campaign-metrics", {
        method: metricId ? "PATCH" : "POST",
        body: JSON.stringify(values),
      });
      showToast(metricId ? "Campaign metric updated." : "Campaign metric saved.");
      await renderWorkspaceView("marketing");
    } catch (error) {
      showToast(error.message, true);
      submit.disabled = false;
    }
  });
  for (const editButton of $("#workspace-content").querySelectorAll("[data-edit-campaign-metric]")) {
    editButton.addEventListener("click", () => {
      const metric = metricMap.get(editButton.dataset.editCampaignMetric);
      if (!metric) return;
      form.elements.record_id.value = metric.id;
      form.elements.campaign_id.value = metric.campaign_id;
      form.elements.metric_name.value = metric.metric_name;
      form.elements.metric_value.value = metric.metric_value;
      form.elements.unit.value = metric.unit;
      form.elements.measured_at.value = metric.measured_at;
      form.elements.source.value = metric.source;
      form.querySelector('[type="submit"]').textContent = "Update metric";
      form.querySelector("[data-cancel-record-edit]").hidden = false;
      form.scrollIntoView({behavior: "smooth", block: "start"});
    });
  }
  form.querySelector("[data-cancel-record-edit]").addEventListener("click", () => {
    form.reset();
    form.elements.record_id.value = "";
    form.querySelector('[type="submit"]').textContent = "Save metric";
    form.querySelector("[data-cancel-record-edit]").hidden = true;
  });
}

async function renderAdminFinancialRecords(dashboard) {
  const canManage = dashboard.position === "CFO";
  const data = await api("/api/v1/admin/financial-records");
  const records = data.records || [];
  const recordMap = new Map(records.map((record) => [record.id, record]));
  const recordRows = records.length
    ? records.map((record) => `
      <tr>
        <th scope="row">${escapeHtml(record.title)}</th>
        <td>${escapeHtml(record.record_type)}</td>
        <td>${formatAdminAmount(record.amount, record.currency)}</td>
        <td>${escapeHtml(formatAdminCalendarDate(record.record_date))}</td>
        <td>${escapeHtml(record.status)}</td>
        <td>${escapeHtml(record.reference || "—")}</td>
        ${canManage ? `<td><button class="table-action" type="button" data-edit-financial-record="${escapeHtml(record.id)}">Edit</button></td>` : ""}
      </tr>
    `).join("")
    : `<tr><td colspan="${canManage ? 7 : 6}">No manual financial records have been entered.</td></tr>`;

  $("#workspace-content").innerHTML = `
    <section class="panel admin-intro">
      <h2>Financial management</h2>
      <p>Subscription billing figures come from recorded invoices. This ledger contains only manually entered finance records.</p>
      <p class="admin-id-line">Your NYNSA ID: <strong>${escapeHtml(dashboard.nynsa_id || "Unavailable")}</strong></p>
    </section>
    ${canManage ? `
      <section class="panel">
        <h2>Record a financial item</h2>
        <form class="admin-record-form" id="admin-financial-record-form">
          <input type="hidden" name="record_id">
          <div class="admin-form-grid">
            <label>Record type<select name="record_type" required>
              <option value="revenue">Revenue</option><option value="expenditure">Expenditure</option>
              <option value="budget">Budget</option><option value="commitment">Commitment</option>
            </select></label>
            <label>Title<input name="title" required minlength="3" maxlength="160"></label>
            <label>Amount<input name="amount" type="number" min="0.01" step="0.01" required></label>
            <label>Currency<input name="currency" required minlength="3" maxlength="3" pattern="[A-Za-z]{3}" value="GHS"></label>
            <label>Record date<input name="record_date" type="date" required></label>
            <label>Status<select name="status" required>
              <option value="planned">Planned</option><option value="recorded" selected>Recorded</option>
              <option value="void">Void</option>
            </select></label>
            <label>Period start<input name="period_start" type="date"></label>
            <label>Period end<input name="period_end" type="date"></label>
            <label>Reference<input name="reference" maxlength="200"></label>
          </div>
          <label>Description<textarea name="description" maxlength="10000"></textarea></label>
          <div class="admin-form-actions">
            <button class="submit-button" type="submit">Save financial record</button>
            <button class="back-button" type="button" data-cancel-record-edit hidden>Cancel edit</button>
          </div>
        </form>
      </section>
    ` : ""}
    <section class="panel">
      <h2>Financial records</h2>
      <div class="admin-table-wrap">
        <table class="admin-record-table">
          <thead><tr><th>Title</th><th>Type</th><th>Amount</th><th>Date</th><th>Status</th><th>Reference</th>${canManage ? "<th>Action</th>" : ""}</tr></thead>
          <tbody>${recordRows}</tbody>
        </table>
      </div>
      <p class="form-help">Values are stored as entered and are not reconciled to subscription invoices or treated as equity.</p>
    </section>
  `;

  if (!canManage) return;
  const form = $("#admin-financial-record-form");
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const submit = form.querySelector('[type="submit"]');
    const values = Object.fromEntries(new FormData(form));
    const recordId = values.record_id;
    delete values.record_id;
    for (const field of ["period_start", "period_end", "reference"]) {
      if (!values[field]) values[field] = null;
    }
    submit.disabled = true;
    try {
      await api(recordId
        ? `/api/v1/admin/financial-records/${encodeURIComponent(recordId)}`
        : "/api/v1/admin/financial-records", {
        method: recordId ? "PATCH" : "POST",
        body: JSON.stringify(values),
      });
      showToast(recordId ? "Financial record updated." : "Financial record saved.");
      await renderWorkspaceView("finance");
    } catch (error) {
      showToast(error.message, true);
      submit.disabled = false;
    }
  });
  for (const editButton of $("#workspace-content").querySelectorAll("[data-edit-financial-record]")) {
    editButton.addEventListener("click", () => {
      const record = recordMap.get(editButton.dataset.editFinancialRecord);
      if (!record) return;
      form.elements.record_id.value = record.id;
      form.elements.record_type.value = record.record_type;
      form.elements.title.value = record.title;
      form.elements.description.value = record.description;
      form.elements.amount.value = record.amount;
      form.elements.currency.value = record.currency;
      form.elements.record_date.value = record.record_date;
      form.elements.period_start.value = record.period_start || "";
      form.elements.period_end.value = record.period_end || "";
      form.elements.reference.value = record.reference || "";
      form.elements.status.value = record.status;
      form.querySelector('[type="submit"]').textContent = "Update financial record";
      form.querySelector("[data-cancel-record-edit]").hidden = false;
      form.scrollIntoView({behavior: "smooth", block: "start"});
    });
  }
  form.querySelector("[data-cancel-record-edit]").addEventListener("click", () => {
    form.reset();
    form.elements.record_id.value = "";
    form.querySelector('[type="submit"]').textContent = "Save financial record";
    form.querySelector("[data-cancel-record-edit]").hidden = true;
  });
}

async function renderAdminNotifications(dashboard) {
  if (dashboard.position !== "CEO") {
    throw new Error("Company notice management is only available to the CEO.");
  }
  const data = await api("/api/v1/admin/notifications");
  const notifications = data.notifications || [];
  const notificationMap = new Map(notifications.map((item) => [item.id, item]));
  const notificationRows = notifications.length
    ? notifications.map((item) => `
      <article class="admin-notification">
        <div class="admin-notification-heading">
          <h3>${escapeHtml(item.title)}</h3>
          <span class="admin-status">${escapeHtml(item.status)}</span>
        </div>
        <p>${escapeHtml(item.body)}</p>
        <p class="form-help">Audience: ${item.audience_positions.map(escapeHtml).join(", ")}</p>
        <p class="form-help">Updated ${escapeHtml(formatAdminDate(item.updated_at))}</p>
        <div class="admin-form-actions">
          ${item.status !== "withdrawn" ? `<button class="table-action" type="button" data-edit-notification="${escapeHtml(item.id)}">Edit</button>` : ""}
          ${item.status !== "withdrawn" ? `<button class="table-action" type="button" data-withdraw-notification="${escapeHtml(item.id)}">${item.status === "published" ? "Withdraw" : "Discard draft"}</button>` : ""}
        </div>
      </article>
    `).join("")
    : "<p>No company notices have been created.</p>";
  const audienceOptions = [
    ["CEO", "Chief Executive Officer"],
    ["CTO", "Chief Technology Officer"],
    ["COO", "Chief Operating Officer"],
    ["CFO", "Chief Financial Officer"],
    ["Head of Marketing & Communications", "Head of Marketing & Communications"],
  ].map(([value, label]) => `
    <label class="admin-checkbox-label">
      <input type="checkbox" name="audience_positions" value="${escapeHtml(value)}">
      <span>${escapeHtml(label)}</span>
    </label>
  `).join("");

  $("#workspace-content").innerHTML = `
    <section class="panel admin-intro">
      <h2>Company notices</h2>
      <p>Create a persistent notice for selected administrator positions. Drafts are private to the CEO; published notices are visible only to their audience.</p>
      <p class="admin-id-line">Your NYNSA ID: <strong>${escapeHtml(dashboard.nynsa_id || "Unavailable")}</strong></p>
    </section>
    <section class="panel">
      <h2>Compose notice</h2>
      <form class="admin-record-form" id="admin-notification-form">
        <input type="hidden" name="record_id">
        <label>Title<input name="title" required minlength="3" maxlength="160"></label>
        <label>Message<textarea name="body" required minlength="10" maxlength="10000"></textarea></label>
        <fieldset class="admin-audience-fieldset">
          <legend>Audience</legend>
          <div class="admin-audience-options">${audienceOptions}</div>
        </fieldset>
        <label>Status<select name="status" required>
          <option value="draft">Save as draft</option>
          <option value="published">Publish now</option>
        </select></label>
        <div class="admin-form-actions">
          <button class="submit-button" type="submit">Save notice</button>
          <button class="back-button" type="button" data-cancel-notification-edit hidden>Cancel edit</button>
        </div>
      </form>
    </section>
    <section class="panel">
      <h2>Notice history</h2>
      <div class="admin-notification-list">${notificationRows}</div>
    </section>
  `;

  const form = $("#admin-notification-form");
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const submit = form.querySelector('[type="submit"]');
    const values = Object.fromEntries(new FormData(form));
    const notificationId = values.record_id;
    delete values.record_id;
    values.audience_positions = [...form.querySelectorAll('[name="audience_positions"]:checked')]
      .map((input) => input.value);
    submit.disabled = true;
    try {
      await api(notificationId
        ? `/api/v1/admin/notifications/${encodeURIComponent(notificationId)}`
        : "/api/v1/admin/notifications", {
        method: notificationId ? "PATCH" : "POST",
        body: JSON.stringify(values),
      });
      showToast(notificationId ? "Company notice updated." : "Company notice saved.");
      await renderWorkspaceView("admin-notifications");
    } catch (error) {
      showToast(error.message, true);
      submit.disabled = false;
    }
  });
  for (const editButton of $("#workspace-content").querySelectorAll("[data-edit-notification]")) {
    editButton.addEventListener("click", () => {
      const notification = notificationMap.get(editButton.dataset.editNotification);
      if (!notification) return;
      form.elements.record_id.value = notification.id;
      form.elements.title.value = notification.title;
      form.elements.body.value = notification.body;
      for (const input of form.querySelectorAll('[name="audience_positions"]')) {
        input.checked = notification.audience_positions.includes(input.value);
      }
      if (notification.status === "published") {
        form.elements.status.innerHTML = '<option value="published">Published</option>';
      } else {
        form.elements.status.innerHTML = '<option value="draft">Save as draft</option><option value="published">Publish now</option>';
      }
      form.elements.status.value = notification.status;
      form.querySelector('[type="submit"]').textContent = "Update notice";
      form.querySelector("[data-cancel-notification-edit]").hidden = false;
      form.scrollIntoView({behavior: "smooth", block: "start"});
    });
  }
  for (const withdrawButton of $("#workspace-content").querySelectorAll("[data-withdraw-notification]")) {
    withdrawButton.addEventListener("click", async () => {
      if (!window.confirm("Withdraw or discard this notice? It cannot be reopened.")) return;
    withdrawButton.disabled = true;
    try {
      await api(`/api/v1/admin/notifications/${encodeURIComponent(withdrawButton.dataset.withdrawNotification)}`, {
        method: "PATCH",
        body: JSON.stringify({status: "withdrawn"}),
      });
      showToast("Company notice withdrawn.");
      await renderWorkspaceView("admin-notifications");
    } catch (error) {
      showToast(error.message, true);
      withdrawButton.disabled = false;
    }
    });
  }
  form.querySelector("[data-cancel-notification-edit]").addEventListener("click", () => {
    form.reset();
    form.elements.record_id.value = "";
    form.elements.status.innerHTML = '<option value="draft">Save as draft</option><option value="published">Publish now</option>';
    form.querySelector('[type="submit"]').textContent = "Save notice";
    form.querySelector("[data-cancel-notification-edit]").hidden = true;
  });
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
