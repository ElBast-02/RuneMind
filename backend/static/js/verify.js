import { api, showStatus } from "./api.js";

const form = document.getElementById("verify-form");
const message = document.getElementById("message");
const resend = document.getElementById("resend-button");
let deadline = Date.now() + Number(resend.dataset.cooldown) * 1000;

function updateTimer() {
    const remaining = Math.max(0, Math.ceil((deadline - Date.now()) / 1000));
    resend.disabled = remaining > 0;
    resend.textContent = remaining ? `Resend in ${remaining}s` : "Resend code";
}

updateTimer();
const timer = setInterval(updateTimer, 1000);

form.addEventListener("submit", async event => {
    event.preventDefault();
    const button = event.submitter;
    button.disabled = true;
    try {
        const { ok, body } = await api("/api/verify-email", { code: form.elements.code.value });
        showStatus(message, body.message || body.error || "Could not verify your email.", !ok);
        if (ok) {
            clearInterval(timer);
            form.hidden = true;
            resend.hidden = true;
            form.after(message);
            const signIn = document.querySelector(".verification-actions a");
            signIn.textContent = "Continue to sign in";
            signIn.focus();
        }
    } catch {
        showStatus(message, "Unable to reach RuneMind. Try again.", true);
    } finally {
        button.disabled = false;
    }
});

resend.addEventListener("click", async () => {
    resend.disabled = true;
    deadline = Date.now() + 10_000;
    try {
        const { ok, body, retryAfter } = await api("/api/resend-verification");
        deadline = Date.now() + (body.resend_after || retryAfter) * 1000;
        showStatus(message, body.message || body.error || "Could not resend the code.", !ok);
    } catch {
        deadline = Date.now();
        showStatus(message, "Unable to reach RuneMind. Try again.", true);
    } finally {
        updateTimer();
    }
});
