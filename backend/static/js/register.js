import { api, showStatus } from "./api.js";

const form = document.getElementById("register-form");
const fields = ["username", "email", "password", "confirm_password"];
const password = form.elements.namedItem("password");
const confirmation = form.elements.namedItem("confirm_password");
const message = document.getElementById("message");
const button = form.querySelector("button[type=submit]");

const tests = {
    length: value => [...value].length >= 8 && [...value].length <= 128,
    upper: value => /[A-Z]/.test(value),
    lower: value => /[a-z]/.test(value),
    digit: value => /[0-9]/.test(value),
    special: value => /[^\p{L}\p{N}\p{White_Space}\x1c-\x1f]|_/u.test(value),
};
const emailPattern = /^[^\s@<>(),;:\\]+@[^\s@<>(),;:\\]+\.[^\s@<>(),;:\\]+$/u;

function fieldError(name, error = "") {
    document.getElementById(`${name}-error`).textContent = error;
    const input = form.elements.namedItem(name);
    if (error) input.setAttribute("aria-invalid", "true");
    else input.removeAttribute("aria-invalid");
}

function updateRules() {
    for (const rule of form.querySelectorAll("[data-rule]")) {
        const passed = tests[rule.dataset.rule](password.value);
        rule.dataset.passed = passed;
        rule.setAttribute("aria-label", `${rule.textContent}: ${passed ? "met" : "not met"}`);
    }
}

form.addEventListener("input", event => {
    const name = event.target.name;
    if (fields.includes(name)) fieldError(name);
    if (name === "password") {
        fieldError("confirm_password");
        updateRules();
    }
    showStatus(message, "");
});
updateRules();

form.addEventListener("submit", async event => {
    event.preventDefault();
    if (button.disabled) return;
    const data = Object.fromEntries(new FormData(form));
    data.username = data.username.trim();
    data.email = data.email.trim();
    const errors = {};
    if (!data.username || [...data.username].length > 50) errors.username = "Choose a username of 1 to 50 characters.";
    if (!emailPattern.test(data.email) || [...data.email].length > 120) errors.email = "Enter a valid email address.";
    if (!Object.values(tests).every(test => test(password.value))) errors.password = "Complete all password requirements.";
    if (!confirmation.value) errors.confirm_password = "Confirm your password.";
    else if (confirmation.value !== password.value) errors.confirm_password = "Passwords must match.";
    showStatus(message, "");
    for (const name of fields) fieldError(name, errors[name]);
    if (Object.keys(errors).length) {
        form.elements.namedItem(Object.keys(errors)[0]).focus();
        return;
    }
    button.disabled = true;
    try {
        const { ok, body } = await api("/api/register", data);
        if (ok) {
            window.location.assign("/verify-email");
            return;
        }
        const serverErrors = body.errors || (fields.includes(body.field) ? { [body.field]: body.error } : {});
        const invalid = fields.filter(name => serverErrors[name] && form.elements.namedItem(name).value.trim() === data[name].trim());
        invalid.forEach(name => fieldError(name, serverErrors[name]));
        if (invalid.length) form.elements.namedItem(invalid[0]).focus();
        else if (!Object.keys(serverErrors).length) showStatus(message, body.error || "Could not register.", true);
    } catch {
        showStatus(message, "Unable to reach RuneMind. Try again.", true);
    } finally {
        button.disabled = false;
    }
});
