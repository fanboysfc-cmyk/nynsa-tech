const form = document.querySelector("#admin-bootstrap-form");
const statusElement = document.querySelector("#admin-bootstrap-window");
const messageElement = document.querySelector("#admin-setup-message");
const positionSelect = document.querySelector("#admin-bootstrap-position");
const submitButton = form.querySelector('[type="submit"]');
const createdResult = document.querySelector("#admin-created-result");
const createdId = document.querySelector("#admin-created-id");

document.querySelectorAll(".password-toggle").forEach((button) => {
  button.addEventListener("click", () => {
    const input = document.getElementById(button.dataset.passwordInput);
    if (!input) return;
    const show = input.type === "password";
    input.type = show ? "text" : "password";
    button.textContent = show ? "Hide" : "Show";
    button.setAttribute("aria-label", show ? "Hide password" : "Show password");
  });
});

function showMessage(message, isSuccess = false) {
  messageElement.textContent = message;
  messageElement.hidden = !message;
  messageElement.classList.toggle("success", Boolean(message) && isSuccess);
}

function setFormEnabled(enabled) {
  form.querySelectorAll("input, select, .password-toggle").forEach((field) => {
    field.disabled = !enabled;
  });
  submitButton.disabled = !enabled;
}

async function loadAdminBootstrapStatus() {
  statusElement.textContent = "Checking whether setup is available…";
  positionSelect.replaceChildren(new Option("Select an available position", ""));
  setFormEnabled(false);

  try {
    const response = await fetch("/api/v1/admin/bootstrap/status");
    const body = await response.json();
    if (!response.ok) {
      throw new Error(body.error?.message || "Administrator setup is unavailable.");
    }

    if (body.accounts_created >= 5 || body.available_positions?.length === 0) {
      window.location.replace("/admin-login.html?setup=complete");
      return;
    }

    const positions = [
      "CEO",
      "CTO",
      "COO",
      "CFO",
      "Head of Marketing & Communications",
    ];
    const availablePositions = positions.filter((position) =>
      body.available_positions?.includes(position)
    );
    for (const position of availablePositions) {
      positionSelect.add(new Option(position, position));
    }

    const canRegister = body.state === "OPEN"
      && body.registration_enabled === true
      && availablePositions.length > 0;
    if (body.registration_enabled !== true) {
      statusElement.textContent = "Administrator setup is unavailable. Contact the NYNSA representative who invited you.";
    } else if (body.state !== "OPEN") {
      statusElement.textContent = "The one-time setup window is closed. New administrator accounts cannot be created.";
    } else if (!availablePositions.length) {
      statusElement.textContent = "All five administrator positions have been assigned.";
    } else {
      const deadline = new Date(body.expires_at);
      const deadlineText = Number.isNaN(deadline.valueOf())
        ? "the server deadline"
        : new Intl.DateTimeFormat(undefined, {
          dateStyle: "medium",
          timeStyle: "short",
        }).format(deadline);
      statusElement.textContent =
        `${body.accounts_created} of 5 positions assigned. Setup closes ${deadlineText}.`;
    }
    setFormEnabled(canRegister);
  } catch (error) {
    statusElement.textContent = error.message;
    setFormEnabled(false);
  }
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const values = Object.fromEntries(new FormData(form));
  if (values.password !== values.confirm_password) {
    showMessage("Passwords do not match.");
    return;
  }
  submitButton.disabled = true;
  submitButton.textContent = "Creating account…";
  showMessage("");

  try {
    const response = await fetch("/api/v1/admin/bootstrap", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({
        email: values.email,
        username: values.username,
        display_name: values.display_name,
        position: values.position,
        password: values.password,
        confirm_password: values.confirm_password,
        bootstrap_key: values.bootstrap_key,
      }),
    });
    const body = await response.json();
    if (!response.ok) {
      throw new Error(body.error?.message || "Administrator setup could not be completed.");
    }

    form.reset();
    form.hidden = true;
    createdId.textContent = body.nynsa_id;
    createdResult.hidden = false;
    showMessage(
      "Your account was created. Save your NYNSA ID and continue to sign in.",
      true,
    );
  } catch (error) {
    form.elements.password.value = "";
    form.elements.confirm_password.value = "";
    form.elements.bootstrap_key.value = "";
    showMessage(error.message);
  } finally {
    submitButton.textContent = "Create administrator account";
    await loadAdminBootstrapStatus();
  }
});

loadAdminBootstrapStatus();
