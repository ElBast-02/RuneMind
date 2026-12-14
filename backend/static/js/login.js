import { api, showStatus } from "./api.js";

const form = document.getElementById("login-form");
const message = document.getElementById("message");

form.addEventListener("submit", async event => {
    event.preventDefault();
    const button = event.submitter;
    button.disabled = true;
    showStatus(message, "Signing in…");
    try {
        const data = Object.fromEntries(new FormData(form));
        data.remember = form.elements.namedItem("remember").checked;
        const { ok, body } = await api("/api/login", data);
        if (ok || body.verification_required) {
            window.location.assign(ok ? "/dashboard" : "/verify-email");
            return;
        }
        showStatus(message, body.error || "Could not sign in.", true);
    } catch {
        showStatus(message, "Unable to reach RuneMind. Try again.", true);
    } finally {
        button.disabled = false;
    }
});
