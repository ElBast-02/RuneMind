import { api, showStatus } from "./api.js";

for (const form of document.querySelectorAll("[data-account-form]")) {
    const message = form.querySelector("[role=status]");
    const button = form.querySelector("button[type=submit]");
    const errors = new Map([...form.querySelectorAll("[data-field-error]")].map(
        item => [item.dataset.fieldError, item]
    ));
    const isReset = form.hasAttribute("data-reset");
    let token = "";
    if (isReset) {
        token = new URLSearchParams(window.location.hash.slice(1)).get("token") || "";
        history.replaceState(null, "", window.location.pathname);
        if (!token) {
            button.disabled = true;
            showStatus(message, "This reset link is invalid or incomplete.", true);
        }
    }

    form.addEventListener("input", event => {
        const error = errors.get(event.target.name);
        if (error) error.textContent = "";
        if (event.target.name === "password" && errors.has("confirm_password")) {
            errors.get("confirm_password").textContent = "";
        }
        if (!isReset || token) showStatus(message, "");
    });
    form.addEventListener("submit", async event => {
        event.preventDefault();
        if (button.disabled) return;
        for (const error of errors.values()) error.textContent = "";
        showStatus(message, "");
        const data = Object.fromEntries(new FormData(form));
        if (data.confirm_password !== undefined && data.password !== data.confirm_password) {
            errors.get("confirm_password").textContent = "Passwords must match.";
            form.elements.namedItem("confirm_password").focus();
            return;
        }
        if (isReset) data.token = token;
        button.disabled = true;
        let finished = false;
        try {
            const { ok, body } = await api(form.getAttribute("action"), data);
            if (ok && form.dataset.next) {
                finished = true;
                window.location.assign(form.dataset.next);
                return;
            }
            if (!ok && errors.has(body.field)) {
                errors.get(body.field).textContent = body.error;
                form.elements.namedItem(body.field).focus();
            } else {
                showStatus(message, body.message || body.error || "Request failed.", !ok);
            }
            if (ok && form.hasAttribute("data-password-success")) {
                finished = true;
                token = "";
                form.reset();
                for (const control of form.querySelectorAll("input, button")) control.disabled = true;
                const link = form.querySelector("[data-sign-in]");
                link.hidden = false;
                link.focus();
                for (const panel of document.querySelectorAll("[data-settings-secondary]")) panel.hidden = true;
            }
            if (ok && form.hasAttribute("data-email-request")) {
                // Show step 2 for the address the code was sent to.
                const confirm = document.querySelector("[data-email-confirm]");
                confirm.reset();
                confirm.elements.email.value = data.email;
                confirm.hidden = false;
                confirm.elements.code.focus();
            }
            if (ok && form.hasAttribute("data-username")) {
                document.querySelector(".account-menu summary").textContent = data.username.trim();
            }
        } catch {
            showStatus(message, "Unable to reach RuneMind. Try again.", true);
        } finally {
            button.disabled = finished;
        }
    });
}
