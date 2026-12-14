import { api, showStatus } from "./api.js";

const button = document.getElementById("logout-button");
const message = document.getElementById("logout-message");

button.addEventListener("click", async () => {
    button.disabled = true;
    try {
        const { ok, body } = await api("/api/logout");
        if (ok) {
            window.location.assign("/login");
            return;
        }
        showStatus(message, body.error || "Could not sign out.", true);
    } catch {
        showStatus(message, "Unable to reach RuneMind. Try again.", true);
    } finally {
        button.disabled = false;
    }
});
