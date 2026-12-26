const state = {
  userId: sessionStorage.getItem("nynsa-user-id"),
  developmentToken: sessionStorage.getItem("nynsa-development-token"),
  accessToken: sessionStorage.getItem("nynsa-access-token"),
  refreshToken: sessionStorage.getItem("nynsa-refresh-token"),
};

const $ = (selector) => document.querySelector(selector);
const workspaceContent = $("#workspace-content");
const apiStatus = $("#api-status");
const toast = $("#toast");

function showToast(message, isError = false) {
  toast.textContent = message;
  toast.classList.toggle("error", isError);
  toast.classList.add("visible");
  window.setTimeout(() => toast.classList.remove("visible"), 4000);
}

async function api(path, options = {}) {
  const headers = new Headers(options.headers || {});
  headers.set("Content-Type", "application/json");
  if (state.accessToken) {
    headers.set("Authorization", `Bearer ${state.accessToken}`);
  } else if (state.developmentToken) {
    headers.set("Authorization", `Bearer ${state.developmentToken}`);
  } else if (state.userId) {
    headers.set("X-User-ID", state.userId);
  }
  const response = await fetch(path, { ...options, headers });
  if (response.status === 401 && state.refreshToken && path !== "/api/v1/auth/refresh") {
    const refreshResponse = await fetch("/api/v1/auth/refresh", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({refresh_token: state.refreshToken}),
    });
    if (refreshResponse.ok) {
      const session = await refreshResponse.json();
      state.accessToken = session.access_token;
      state.refreshToken = session.refresh_token || state.refreshToken;
      sessionStorage.setItem("nynsa-access-token", state.accessToken);
      sessionStorage.setItem("nynsa-refresh-token", state.refreshToken);
      headers.set("Authorization", `Bearer ${state.accessToken}`);
      const retry = await fetch(path, { ...options, headers });
      if (retry.ok) return retry.json();
    }
  }
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.error?.message || `Request failed (${response.status})`);
  }
  return response.json();
}

function openDialog(id) {
  const dialog = document.getElementById(id);
  if (typeof dialog.showModal === "function") dialog.showModal();
}

async function loadProducts() {
  try {
    const data = await api("/api/v1/products");
    $("#module-list").innerHTML = data.products.map((product) => `
      <article class="module-item">
        <strong>${product.availability.replace("_", " ")}</strong>
        <h3>${product.name}</h3>
        <p>${product.availability === "AVAILABLE" ? "Operational module" : "Not yet operational"}</p>
      </article>
    `).join("");
  } catch (error) {
    $("#module-list").innerHTML = `<div class="module-item"><h3>Products unavailable</h3><p>${error.message}</p></div>`;
  }
}

async function loadWorkspace() {
  if (!state.userId) {
    workspaceContent.innerHTML = "<p>Sign in or register a local identity to open a workspace.</p>";
    return;
  }
  workspaceContent.innerHTML = "<p>Loading workspaces…</p>";
  try {
    const data = await api("/api/v1/workspaces");
    if (!data.workspaces.length) {
      workspaceContent.innerHTML = `
        <p><strong>No authorised business workspace.</strong></p>
        <p>Submit a business application. An approved application creates an owner membership.</p>
        <button class="button primary" id="submit-application" type="button">Submit application</button>
      `;
      $("#submit-application").addEventListener("click", () => openDialog("application-dialog"));
      return;
    }
    workspaceContent.innerHTML = data.workspaces.map(({business, membership}) => `
      <p><strong>${business.name}</strong></p>
      <p>Role: ${membership.role}</p>
      <p>Membership: ${membership.is_active ? "Active" : "Inactive"}</p>
    `).join("");
  } catch (error) {
    workspaceContent.innerHTML = `<p><strong>Workspace unavailable</strong></p><p>${error.message}</p>`;
  }
}

async function checkHealth() {
  try {
    await api("/api/v1/health");
    apiStatus.textContent = "API ready";
    apiStatus.className = "status ready";
  } catch (error) {
    apiStatus.textContent = "API unavailable";
    apiStatus.className = "status error";
  }
}

$("#open-register").addEventListener("click", () => openDialog("auth-signup-dialog"));
$("#hero-register").addEventListener("click", () => {
  openDialog("auth-signup-dialog");
});
$("#open-sign-in").addEventListener("click", () => openDialog("auth-dialog"));
$("#logout").addEventListener("click", async () => {
  try {
    await api("/api/v1/auth/logout", {method: "POST"});
  } catch (error) {
    // Clear local session even if provider logout fails.
  }
  state.accessToken = null;
  state.refreshToken = null;
  state.userId = null;
  state.developmentToken = null;
  sessionStorage.clear();
  showToast("Signed out");
  await loadWorkspace();
});
$("#open-admin-portal").addEventListener("click", () => openDialog("admin-login-dialog"));
$("#open-business-portal").addEventListener("click", () => openDialog("business-login-dialog"));
$("#hero-sign-in").addEventListener("click", () => openDialog("auth-dialog"));
$("#open-account").addEventListener("click", async () => {
  if (!state.userId) {
    openDialog("identity-dialog");
    return;
  }
  openDialog("account-dialog");
  $("#account-content").innerHTML = "<p>Loading account…</p>";
  try {
    const account = await api("/api/v1/account");
    $("#account-content").innerHTML = `
      <p><strong>${account.display_name}</strong></p>
      <p>${account.email}</p>
      <p>Email verification: ${account.email_verified ? "Verified" : "Not verified"}</p>
    `;
  } catch (error) {
    $("#account-content").innerHTML = `<p>${error.message}</p>`;
  }
});
$("#open-notifications").addEventListener("click", async () => {
  if (!state.userId) {
    openDialog("identity-dialog");
    return;
  }
  openDialog("notifications-dialog");
  $("#notifications-content").innerHTML = "<p>Loading notifications…</p>";
  try {
    const data = await api("/api/v1/notifications");
    $("#notifications-content").innerHTML = data.empty
      ? "<p><strong>No notifications</strong></p><p>There are no in-app notifications yet.</p>"
      : data.notifications.map((item) => `<p>${item.message}</p>`).join("");
  } catch (error) {
    $("#notifications-content").innerHTML = `<p>${error.message}</p>`;
  }
});

document.querySelectorAll("[data-close-dialog]").forEach((button) => {
  button.addEventListener("click", () => button.closest("dialog").close());
});

$("#admin-login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const payload = Object.fromEntries(new FormData(event.currentTarget));
  try {
    const response = await fetch("/api/v1/auth/admin/login", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(payload),
    });
    const body = await response.json();
    if (!response.ok) throw new Error(body.error?.message || "Admin sign-in failed");
    state.accessToken = body.access_token;
    sessionStorage.setItem("nynsa-access-token", body.access_token);
    if (body.refresh_token) {
      state.refreshToken = body.refresh_token;
      sessionStorage.setItem("nynsa-refresh-token", body.refresh_token);
    }
    event.currentTarget.closest("dialog").close();
    showToast(`Verified ${body.position}`);
  } catch (error) {
    showToast(error.message, true);
  }
});

$("#business-login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const payload = Object.fromEntries(new FormData(event.currentTarget));
  try {
    const response = await fetch("/api/v1/auth/business/login", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(payload),
    });
    const body = await response.json();
    if (!response.ok) throw new Error(body.error?.message || "Business sign-in failed");
    state.accessToken = body.access_token;
    sessionStorage.setItem("nynsa-access-token", body.access_token);
    event.currentTarget.closest("dialog").close();
    showToast(`Verified ${body.role}`);
    await loadWorkspace();
  } catch (error) {
    showToast(error.message, true);
  }
});

$("#auth-login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const payload = Object.fromEntries(new FormData(event.currentTarget));
  try {
    const session = await fetch("/api/v1/auth/login", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(payload),
    }).then(async (response) => {
      const body = await response.json();
      if (!response.ok) throw new Error(body.error?.message || "Sign-in failed");
      return body;
    });
    state.accessToken = session.access_token;
    state.refreshToken = session.refresh_token || null;
    sessionStorage.setItem("nynsa-access-token", session.access_token);
    if (state.refreshToken) sessionStorage.setItem("nynsa-refresh-token", state.refreshToken);
    event.currentTarget.closest("dialog").close();
    showToast("Signed in");
    await loadWorkspace();
  } catch (error) {
    showToast(error.message, true);
  }
});

$("#auth-signup-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const payload = Object.fromEntries(new FormData(event.currentTarget));
  try {
    const result = await fetch("/api/v1/auth/signup", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(payload),
    }).then(async (response) => {
      const body = await response.json();
      if (!response.ok) throw new Error(body.error?.message || "Registration failed");
      return body;
    });
    if (result.access_token) {
      state.accessToken = result.access_token;
      state.refreshToken = result.refresh_token || null;
      sessionStorage.setItem("nynsa-access-token", result.access_token);
      if (state.refreshToken) sessionStorage.setItem("nynsa-refresh-token", state.refreshToken);
    }
    event.currentTarget.closest("dialog").close();
    showToast("Account created. Verify email if Supabase requires confirmation.");
  } catch (error) {
    showToast(error.message, true);
  }
});

$("#open-recovery").addEventListener("click", () => {
  document.getElementById("auth-dialog").close();
  openDialog("recovery-dialog");
});

$("#recovery-form").addEventListener("submit", async (event) => {
  event.preventDefault();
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
  }
});

$("#identity-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const payload = Object.fromEntries(new FormData(event.currentTarget));
  try {
    const user = await api("/api/v1/users/register", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    state.userId = user.id;
    state.developmentToken = user.development_token || null;
    sessionStorage.setItem("nynsa-user-id", user.id);
    if (state.developmentToken) {
      sessionStorage.setItem("nynsa-development-token", state.developmentToken);
    }
    event.currentTarget.closest("dialog").close();
    showToast("Local identity created");
    await loadWorkspace();
  } catch (error) {
    showToast(error.message, true);
  }
});

$("#application-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!state.userId) {
    showToast("Register a local identity first", true);
    return;
  }
  const payload = Object.fromEntries(new FormData(event.currentTarget));
  try {
    await api("/api/v1/applications", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    event.currentTarget.closest("dialog").close();
    showToast("Application submitted for review");
  } catch (error) {
    showToast(error.message, true);
  }
});

checkHealth();
loadProducts();
loadWorkspace();

if (state.accessToken) {
  api("/api/v1/me").catch(() => {
    state.accessToken = null;
    sessionStorage.removeItem("nynsa-access-token");
  });
}
