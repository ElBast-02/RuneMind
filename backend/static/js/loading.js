// Shows that RuneMind is working: a line at the top of the page and a spinner on the pressed button.
const line = document.getElementById("loading");
let pressed = null;
let timer;

export function startLoading() {
    line.textContent = "Loading…";
    pressed?.setAttribute("aria-busy", "true");
    // A page change can be cancelled without any event, so the state never stays forever.
    clearTimeout(timer);
    timer = setTimeout(stopLoading, 15_000);
}

export function stopLoading() {
    clearTimeout(timer);
    line.textContent = "";
    for (const button of document.querySelectorAll("button[aria-busy]")) button.removeAttribute("aria-busy");
}

// Pressing Enter in a form also clicks its button, so this finds the button in every case.
document.addEventListener("click", event => { pressed = event.target.closest("button"); }, true);
// A form that is already on its way is not sent twice.
document.addEventListener("submit", event => {
    if (event.submitter?.hasAttribute("aria-busy")) event.preventDefault();
});
// The next page is on its way, after a link, a form or a finished request.
window.addEventListener("beforeunload", startLoading);
// The Back button can show this page again exactly as it was left.
window.addEventListener("pageshow", stopLoading);
