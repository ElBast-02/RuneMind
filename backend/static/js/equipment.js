// Edit, delete and create links point to a closed form, such as #delete-build. Open that form.
function openLinkedForm() {
    const form = document.getElementById(location.hash.slice(1));
    if (form?.tagName !== "DETAILS") return;
    form.open = true;
    form.querySelector("input:not([type=hidden])")?.focus();
}
window.addEventListener("hashchange", openLinkedForm);
// The address does not change when the same link is used twice, so a click opens the form too.
document.addEventListener("click", event => {
    if (event.target.closest('a[href^="#"]')) setTimeout(openLinkedForm);
});
openLinkedForm();
