const shortcut = document.querySelector("[data-open-build]");
if (shortcut) {
    shortcut.addEventListener("click", event => {
        const field = document.getElementById("build-name");
        if (!field) return;
        event.preventDefault();
        field.closest("details").open = true;
        field.focus();
    });
}
