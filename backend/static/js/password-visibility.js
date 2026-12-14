for (const toggle of document.querySelectorAll(".password-toggle")) {
    const password = document.getElementById(toggle.getAttribute("aria-controls"));
    const label = password.labels[0].textContent.trim().toLowerCase();
    toggle.addEventListener("click", () => {
        const reveal = password.type === "password";
        password.type = reveal ? "text" : "password";
        toggle.setAttribute("aria-label", `${reveal ? "Hide" : "Show"} ${label}`);
    });
}
