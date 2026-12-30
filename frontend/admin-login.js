const form = document.querySelector("#admin-login-form");
const message = document.querySelector("#admin-auth-message");
const recoveryChoice = document.querySelector("#admin-recovery-choice");
const idRecoveryForm = document.querySelector("#admin-id-recovery-form");
const passwordRecoveryForm = document.querySelector("#admin-password-recovery-form");
const idCodeField = document.querySelector("#admin-id-code-field");
const recoveredId = document.querySelector("#admin-recovered-id");
const recoveredIdValue = document.querySelector("#admin-recovered-id-value");
const recoveryLink = document.querySelector("#admin-recovery-link");
const submitButton = form.querySelector('[type="submit"]');

async function syncAdministratorSetupLink() {
  const link = document.querySelector(".administrator-link[href='/admin-setup.html']");
  try {
    const response = await fetch("/api/v1/admin/bootstrap/status");
    if (!response.ok) {
      console.error("Administrator setup status returned HTTP", response.status);
      return;
    }
    const status = await response.json();
    link.hidden = status.accounts_created >= 5
      || status.available_positions?.length === 0;
  } catch (error) {
    console.error("Could not check administrator setup status.", error);
  }
}

syncAdministratorSetupLink();

function showMessage(text, success = false) {
  message.textContent = text;
  message.hidden = !text;
  message.classList.toggle("success", Boolean(text) && success);
}

function showOnly(section) {
  for (const element of [
    form,
    recoveryChoice,
    idRecoveryForm,
    passwordRecoveryForm,
    recoveredId,
  ]) {
    element.hidden = element !== section;
  }
  showMessage("");
}

function clearExistingSession() {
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
    "nynsa-admin-mfa-enrollment",
  ]) {
    sessionStorage.removeItem(key);
  }
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  submitButton.disabled = true;
  submitButton.textContent = "Verifying access…";
  showMessage("");
  const values = Object.fromEntries(new FormData(form));

  try {
    const payload = {
      nynsa_id: values.nynsa_id.trim().toUpperCase(),
      password: values.password,
    };
    if (values.mfa_code) payload.mfa_code = values.mfa_code;
    const response = await fetch("/api/v1/auth/admin/login", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(payload),
    });
    const body = await response.json();
    if (!response.ok) {
      throw new Error(body.error?.message || "Those details don’t match.");
    }
    if (body.mfa_required) {
      const field = document.querySelector("#admin-mfa-field");
      field.hidden = false;
      field.querySelector("input").disabled = false;
      field.querySelector("input").required = true;
      showMessage("Enter the current code from your authenticator app.");
      return;
    }
    if (body.mfa_enrollment_required) {
      clearExistingSession();
      sessionStorage.setItem("nynsa-admin-mfa-enrollment", JSON.stringify(body));
      window.location.assign("/");
      return;
    }
    if (!body.access_token) {
      throw new Error("The server did not return a verified administrator session.");
    }
    clearExistingSession();
    sessionStorage.setItem("nynsa-access-token", body.access_token);
    if (body.refresh_token) {
      sessionStorage.setItem("nynsa-refresh-token", body.refresh_token);
    }
    sessionStorage.setItem("nynsa-portal", "administrator");
    sessionStorage.setItem("nynsa-position", body.position);
    sessionStorage.setItem("nynsa-destination", body.destination || "/admin/overview");
    if (body.must_change_password) {
      sessionStorage.setItem("nynsa-must-change-password", "true");
    }
    window.location.assign("/");
  } catch (error) {
    showMessage(error.message);
  } finally {
    submitButton.disabled = false;
    submitButton.textContent = "Sign in";
  }
});

recoveryLink.addEventListener("click", () => showOnly(recoveryChoice));
document.querySelector("#recover-admin-id-button").addEventListener("click", () => {
  showOnly(idRecoveryForm);
});
document.querySelector("#recover-admin-password-button").addEventListener("click", () => {
  showOnly(passwordRecoveryForm);
});
document.querySelector("#admin-recovery-back").addEventListener("click", () => {
  showOnly(form);
});
document.querySelectorAll("[data-admin-back-signin]").forEach((button) => {
  button.addEventListener("click", () => showOnly(form));
});

idRecoveryForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const values = Object.fromEntries(new FormData(idRecoveryForm));
  const button = idRecoveryForm.querySelector('[type="submit"]');
  button.disabled = true;
  showMessage("");

  try {
    const verifying = !idCodeField.hidden;
    const response = await fetch(
      verifying
        ? "/api/v1/auth/admin/id-recovery/verify"
        : "/api/v1/auth/admin/id-recovery",
      {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify(verifying
          ? {email: values.email, code: values.code}
          : {email: values.email}),
      },
    );
    const body = await response.json();
    if (!response.ok) {
      throw new Error(body.error?.message || "NYNSA ID recovery is unavailable right now.");
    }
    if (verifying) {
      recoveredIdValue.textContent = body.nynsa_id;
      showOnly(recoveredId);
      return;
    }
    idCodeField.hidden = false;
    idCodeField.querySelector("input").disabled = false;
    idCodeField.querySelector("input").required = true;
    button.textContent = "Verify code";
    showMessage(
      body.message || "If the address belongs to an administrator, check for a verification code or sign-in link.",
      true,
    );
  } catch (error) {
    showMessage(error.message);
  } finally {
    button.disabled = false;
  }
});

passwordRecoveryForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = passwordRecoveryForm.querySelector('[type="submit"]');
  button.disabled = true;
  showMessage("");
  try {
    const values = Object.fromEntries(new FormData(passwordRecoveryForm));
    const response = await fetch("/api/v1/auth/recover", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({email: values.email}),
    });
    const body = await response.json();
    if (!response.ok) {
      throw new Error(body.error?.message || "Password recovery is unavailable right now.");
    }
    showMessage(
      body.message || "If the account exists, password reset instructions will be sent.",
      true,
    );
  } catch (error) {
    showMessage(error.message);
  } finally {
    button.disabled = false;
  }
});

for (const event of ["pointerdown", "keydown", "input", "click"]) {
  document.addEventListener(event, () => {
    const input = document.activeElement;
    if (input?.name === "nynsa_id") input.value = input.value.toUpperCase();
  }, {passive: true});
}

const recoveryParams = new URLSearchParams(window.location.hash.slice(1));
if (recoveryParams.get("type") === "magiclink") {
  const accessToken = recoveryParams.get("access_token");
  const hasError = recoveryParams.has("error");
  window.history.replaceState(
    null,
    document.title,
    `${window.location.pathname}${window.location.search}`,
  );
  if (accessToken && !hasError) {
    showOnly(idRecoveryForm);
    idRecoveryForm.hidden = true;
    fetch("/api/v1/auth/admin/id-recovery/verify-link", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({access_token: accessToken}),
    })
      .then(async (response) => {
        const body = await response.json();
        if (!response.ok) {
          throw new Error(body.error?.message || "That recovery link is invalid or expired.");
        }
        recoveredIdValue.textContent = body.nynsa_id;
        showOnly(recoveredId);
      })
      .catch((error) => {
        showOnly(form);
        showMessage(error.message);
      });
  } else {
    showMessage("That recovery link is invalid or expired. Request a new one.");
  }
}

document.querySelectorAll(".password-toggle").forEach((button) => {
  button.addEventListener("click", () => {
    const targetForm = document.getElementById(button.dataset.passwordTarget);
    const input = targetForm?.querySelector('input[type="password"], input[type="text"][name="password"]');
    if (!input) return;
    const show = input.type === "password";
    input.type = show ? "text" : "password";
    button.textContent = show ? "Hide" : "Show";
    button.setAttribute("aria-label", show ? "Hide password" : "Show password");
  });
});
