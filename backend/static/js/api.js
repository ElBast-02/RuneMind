import { startLoading, stopLoading } from "./loading.js";

export async function api(path, data, method = "POST") {
    const headers = { Accept: "application/json" };
    const options = { credentials: "same-origin", headers };
    if (method !== "GET") {
        options.method = method;
        headers["X-CSRF-Token"] = document.querySelector('meta[name="csrf-token"]').content;
        if (data !== undefined) {
            headers["Content-Type"] = "application/json";
            options.body = JSON.stringify(data);
        }
    }
    startLoading();
    try {
        const response = await fetch(path, options);
        const body = await response.json().catch(() => ({}));
        return { ok: response.ok, body, retryAfter: Number(response.headers.get("Retry-After")) || 0 };
    } finally {
        stopLoading();
    }
}

export function showStatus(element, text, error = false) {
    element.textContent = text;
    element.classList.toggle("status-error", error);
}
