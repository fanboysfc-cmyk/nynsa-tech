const state = {
  accessToken: sessionStorage.getItem("nynsa-access-token"),
  refreshToken: sessionStorage.getItem("nynsa-refresh-token"),
  developmentToken: sessionStorage.getItem("nynsa-development-token"),
};

const $ = (selector) => document.querySelector(selector);
const toast = $("#toast");

function showToast(message, isError = false) {
  toast.textContent = message;
  toast.classList.toggle("error", isError);
  toast.classList.add("visible");
  window.setTimeout(() => toast.classList.remove("visible"), 4000);
}

function openDialog(id) {
  const dialog = document.getElementById(id);
  if (dialog?.showModal) dialog.showModal();
}

async function api(path, options = {}) {
  const headers = new Headers(options.headers || {});
  headers.set("Content-Type", "application/json");
  if (state.accessToken) headers.set("Authorization", `Bearer ${state.accessToken}`);
  else if (state.developmentToken) headers.set("Authorization", `Bearer ${state.developmentToken}`);

  let response = await fetch(path, {...options, headers});

  if (response.status === 401 && state.refreshToken) {
    const refresh = await fetch("/api/v1/auth/refresh", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({refresh_token: state.refreshToken}),
    });
    if (refresh.ok) {
      const session = await refresh.json();
      state.accessToken = session.access_token;
      state.refreshToken = session.refresh_token || state.refreshToken;
      sessionStorage.setItem("nynsa-access-token", state.accessToken);
      sessionStorage.setItem("nynsa-refresh-token", state.refreshToken);
      headers.set("Authorization", `Bearer ${state.accessToken}`);
      response = await fetch(path, {...options, headers});
    }
  }

  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(body.error?.message || `Request failed (${response.status})`);
  }
  return body;
}

function selectPortal(portal) {
  const administrator = portal === "administrator";
  $("#choose-administrator").classList.toggle("active", administrator);
  $("#choose-business").classList.toggle("active", !administrator);
  $("#choose-administrator").setAttribute("aria-checked", String(administrator));
  $("#choose-business").setAttribute("aria-checked", String(!administrator));
  $("#administrator-form").hidden = !administrator;
  $("#business-form").hidden = administrator;
}

$("#choose-administrator").addEventListener("click", () => selectPortal("administrator"));
$("#choose-business").addEventListener("click", () => selectPortal("business"));

function showWorkspace(destination = "/business/overview") {
  $("#auth-layout").hidden = true;
  $("#workspace-layout").hidden = false;
  const view = destination.includes("/admin/")
    ? "overview"
    : destination.endsWith("/finance")
      ? "overview"
      : "overview";
  renderWorkspaceView(view);
}

async function renderWorkspaceView(view) {
  document.querySelectorAll(".nav-button").forEach((button) => {
    button.classList.toggle("active", button.dataset.view === view);
  });

  const titles = {
    overview: "Overview",
    workspaces: "Workspaces",
    products: "Products",
    notifications: "Notifications",
    account: "Account",
  };
  $("#workspace-title").textContent = titles[view];
  const content = $("#workspace-content");
  content.innerHTML = '<div class="panel"><p>Loading…</p></div>';

  try {
    if (view === "overview") {
      content.innerHTML = `
        <section class="panel">
          <h2>Access established</h2>
          <p>Your authenticated session is active. Product operations and tenant-sensitive actions are loaded only through authorised API routes.</p>
        </section>
        <section class="panel">
          <h2>Next workspace action</h2>
          <p>Open Workspaces to verify your memberships or Products to inspect available entitlements.</p>
        </section>
      `;
    }

    if (view === "workspaces") {
      const data = await api("/api/v1/workspaces");
      if (!data.workspaces?.length) {
        content.innerHTML = '<div class="panel"><h2>No authorised workspaces</h2><p>This account has no active business membership.</p></div>';
      } else {
        content.innerHTML = data.workspaces.map(({business, membership}) => `
          <section class="panel">
            <h2>${escapeHtml(business?.name || business?.display_name || "Business")}</h2>
            <p>${escapeHtml(membership.role || membership.role_key || "Member")} · ${membership.is_active === false ? "Inactive" : "Active"}</p>
          </section>
        `).join("");
      }
    }

    if (view === "products") {
      const data = await api("/api/v1/products");
      content.innerHTML = data.products.map((product) => `
        <section class="panel">
          <h2>${escapeHtml(product.name)}</h2>
          <p>${escapeHtml(product.availability.replace("_", " "))}${product.availability === "AVAILABLE" ? "" : " — no live operations are advertised."}</p>
        </section>
      `).join("");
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
    content.innerHTML = `<div class="panel"><h2>Unable to load</h2><p>${escapeHtml(error.message)}</p></div>`;
  }
}

function escapeHtml(value) {
  const element = document.createElement("span");
  element.textContent = String(value ?? "");
  return element.innerHTML;
}

document.querySelectorAll(".nav-button").forEach((button) => {
  button.addEventListener("click", () => renderWorkspaceView(button.dataset.view));
});

$("#workspace-signout").addEventListener("click", async () => {
  try {
    await api("/api/v1/auth/logout", {method: "POST"});
  } catch (error) {
    // Local session state is cleared regardless of provider logout availability.
  }
  state.accessToken = null;
  state.refreshToken = null;
  state.developmentToken = null;
  sessionStorage.clear();
  $("#workspace-layout").hidden = true;
  $("#auth-layout").hidden = false;
  showToast("Signed out");
  selectPortal("administrator");
});

$("#administrator-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const submit = event.currentTarget.querySelector('[type="submit"]');
  submit.disabled = true;
  submit.textContent = "Verifying…";
  const payload = Object.fromEntries(new FormData(event.currentTarget));
  try {
    const response = await fetch("/api/v1/auth/admin/login", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(payload),
    });
    const body = await response.json();
    if (!response.ok) throw new Error(body.error?.message || "Sign-in failed");
    state.accessToken = body.access_token;
    state.refreshToken = body.refresh_token || null;
    sessionStorage.setItem("nynsa-access-token", body.access_token);
    if (state.refreshToken) sessionStorage.setItem("nynsa-refresh-token", state.refreshToken);
    showToast(`Verified ${body.position}`);
    showWorkspace(body.destination);
  } catch (error) {
    showToast(error.message, true);
  } finally {
    submit.disabled = false;
    submit.textContent = "Sign in to Administrator Portal";
  }
});

$("#business-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const submit = event.currentTarget.querySelector('[type="submit"]');
  submit.disabled = true;
  submit.textContent = "Verifying…";
  const payload = Object.fromEntries(new FormData(event.currentTarget));
  try {
    const response = await fetch("/api/v1/auth/business/login", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(payload),
    });
    const body = await response.json();
    if (!response.ok) throw new Error(body.error?.message || "Sign-in failed");
    state.accessToken = body.access_token;
    state.refreshToken = body.refresh_token || null;
    sessionStorage.setItem("nynsa-access-token", body.access_token);
    if (state.refreshToken) sessionStorage.setItem("nynsa-refresh-token", state.refreshToken);
    showToast(`Verified ${body.role}`);
    showWorkspace(body.destination);
  } catch (error) {
    showToast(error.message, true);
  } finally {
    submit.disabled = false;
    submit.textContent = "Sign in to Business Portal";
  }
});

function openRecovery() {
  openDialog("recovery-dialog");
  if (state.accessToken) $("#recovery-form").reset();
}

$("#admin-recovery").addEventListener("click", openRecovery);
$("#business-recovery").addEventListener("click", openRecovery);

$("#recovery-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const submit = event.currentTarget.querySelector('[type="submit"]');
  submit.disabled = true;
  const payload = Object.fromEntries(new FormData(event.currentTarget));
  try {
    const response = await fetch("/api/v1/auth/recover", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(payload),
    });
    const body = await response.json();
    if (!response.ok) throw new Error(body.error?.message || "Recovery request failed");
    event.currentTarget.closest("dialog").close();
    showToast(body.message);
  } catch (error) {
    showToast(error.message, true);
  } finally {
    submit.disabled = false;
  }
});

$("#privacy-security").addEventListener("click", () => openDialog("privacy-dialog"));
$("#need-assistance").addEventListener("click", () => openDialog("support-dialog"));

$("#support-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const payload = Object.fromEntries(new FormData(event.currentTarget));
  const subject = encodeURIComponent("NYNSA TECH support request");
  const body = encodeURIComponent(`Email: ${payload.email}\n\n${payload.message}`);
  window.location.href = `mailto:support@nynsa.tech?subject=${subject}&body=${body}`;
  event.currentTarget.closest("dialog").close();
  showToast("Support request prepared in your email app");
});

document.querySelectorAll("[data-close-dialog]").forEach((button) => {
  button.addEventListener("click", () => button.closest("dialog")?.close());
});

selectPortal("administrator");

if (state.accessToken || state.developmentToken) {
  api("/api/v1/me")
    .then(() => showWorkspace("/business/overview"))
    .catch(() => {
      state.accessToken = null;
      state.refreshToken = null;
      state.developmentToken = null;
      sessionStorage.clear();
    });
}
