const toggle = document.querySelector(".menu-toggle");
const header = toggle.closest(".site-header");
const menu = document.getElementById(toggle.getAttribute("aria-controls"));

toggle.hidden = false;
header.classList.add("has-menu");

function setOpen(open) {
    toggle.setAttribute("aria-expanded", String(open));
    header.classList.toggle("menu-open", open);
}

toggle.addEventListener("click", () => setOpen(toggle.getAttribute("aria-expanded") === "false"));
header.addEventListener("keydown", event => {
    if (event.key === "Escape" && toggle.getAttribute("aria-expanded") === "true") {
        setOpen(false);
        toggle.focus();
    }
});
menu.addEventListener("click", event => {
    if (event.target.closest("a") && toggle.getAttribute("aria-expanded") === "true") {
        setOpen(false);
    }
});
