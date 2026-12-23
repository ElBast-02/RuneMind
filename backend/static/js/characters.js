import { api, showStatus } from "./api.js";

const form = document.getElementById("character-form");
const feedback = document.getElementById("save-feedback");
if (feedback && sessionStorage.getItem("character-saved")) {
    showStatus(feedback, sessionStorage.getItem("character-saved"));
    sessionStorage.removeItem("character-saved");
}

if (form) {
    const level = form.elements.namedItem("level");
    const startingClass = form.elements.namedItem("starting_class");
    const message = document.getElementById("character-message");
    const button = form.querySelector("button[type=submit]");

    const presetButton = document.getElementById("use-starting-stats");
    const attributes = [...form.querySelectorAll(".attribute-fields input")];
    const name = form.elements.namedItem("name");
    const budget = document.getElementById("summary-budget");

    function preset() {
        const data = startingClass.selectedOptions[0]?.dataset.preset;
        return data ? JSON.parse(data) : null;
    }

    function updateForm() {
        const values = preset();
        level.min = values?.level ?? 1;
        if (!presetButton) return;
        presetButton.disabled = !values;
        for (const input of attributes) input.min = values?.[input.name] ?? 1;

        const total = attributes.reduce((sum, input) => sum + (input.valueAsNumber || 0), 0);
        const expected = values && level.value && level.validity.valid
            ? attributes.reduce((sum, input) => sum + values[input.name], level.valueAsNumber - values.level)
            : null;
        document.getElementById("summary-name").textContent = name.value.trim() || "?";
        document.getElementById("summary-class").textContent = startingClass.value || "?";
        document.getElementById("summary-level").textContent = level.value || "?";
        document.getElementById("summary-points").textContent = expected === null ? total : `${total} / ${expected}`;
        const art = document.getElementById("summary-art");
        const portraits = {Samurai: "art-samurai", Astrologer: "art-faith", Prisoner: "art-faith",
            Prophet: "art-faith", Confessor: "art-faith", Vagabond: "art-gold-knight", Hero: "art-knight",
            Warrior: "art-knight", Bandit: "art-faith"};
        art.classList.remove("art-samurai", "art-neutral", "art-knight", "art-gold-knight", "art-faith");
        art.classList.add(portraits[startingClass.value] || "art-neutral");

        const allValid = attributes.every(input => input.validity.valid);
        let guidance = "Choose a class and enter a valid level and all eight attributes.";
        if (expected !== null && allValid) {
            if (total < expected) {
                const left = expected - total;
                guidance = `${left} ${left === 1 ? "point" : "points"} left to assign.`;
            }
            else if (total > expected) guidance = `Remove ${total - expected} attribute points.`;
            else guidance = "Attribute allocation matches this level.";
        }
        showStatus(budget, guidance, expected !== null && allValid && total !== expected);
    }

    presetButton?.addEventListener("click", () => {
        const values = preset();
        if (!values) return;
        const inputs = [level, ...attributes];
        if (inputs.some(input => input.value && input.valueAsNumber !== values[input.name]) &&
            !window.confirm("Replace the current level and attributes with the selected class's starting stats?")) return;
        for (const input of inputs) input.value = values[input.name];
        showStatus(message, "");
        updateForm();
    });
    updateForm();
    form.addEventListener("input", () => {
        showStatus(message, "");
        if (feedback) showStatus(feedback, "");
        updateForm();
    });
    form.addEventListener("submit", async event => {
        event.preventDefault();
        if (button.disabled) return;
        showStatus(message, "");
        if (feedback) showStatus(feedback, "");

        const data = Object.fromEntries(new FormData(form));
        for (const input of form.querySelectorAll('input[type="number"]')) {
            data[input.name] = input.value ? input.valueAsNumber : null;
        }
        if (data.name !== undefined && !data.name.trim()) {
            showStatus(message, "Enter a character name.", true);
            form.elements.namedItem("name").focus();
            return;
        }
        if (presetButton && budget.classList.contains("status-error")) {
            showStatus(message, budget.textContent, true);
            return;
        }
        button.disabled = true;
        try {
            const { ok, body } = await api(form.getAttribute("action"), data, form.dataset.method || "POST");
            if (ok) {
                sessionStorage.setItem("character-saved", body.message || "Character details saved.");
                if (form.dataset.method === "PATCH") {
                    window.location.reload();
                } else {
                    window.location.assign(`/characters?selected=${body.character_id}#character-detail`);
                }
                return;
            }
            showStatus(message, body.error || "Could not save character.", true);
        } catch {
            showStatus(message, "Unable to reach RuneMind. Try again.", true);
        }
        button.disabled = false;
    });
}

const activationForms = [...document.querySelectorAll("form[data-activate]")];
const activationMessage = document.getElementById("activation-message");
const activePreview = document.querySelector("[data-active-preview]");
const buildPreview = document.querySelector("[data-build-preview]");
const bossPreview = document.querySelector("[data-boss-preview]");
const ratingPreview = document.querySelector("[data-rating-preview]");

for (const picker of activationForms) {
    picker.addEventListener("submit", async event => {
        event.preventDefault();
        const input = picker.elements.namedItem("character_id");
        const id = Number(input.value);
        const buttons = activationForms.map(item => item.querySelector("button"));
        const disabled = buttons.map(button => button.disabled);
        for (const button of buttons) button.disabled = true;
        showStatus(activationMessage, "");
        let activeId;
        try {
            const { ok, body } = await api(picker.getAttribute("action"), { character_id: id }, "PUT");
            if (!ok) {
                showStatus(activationMessage, body.error || "Could not set active character.", true);
                return;
            }
            activeId = String(body.character_id);
            if (activePreview) {
                const preview = document.getElementById(`active-preview-${activeId}`);
                const builds = document.getElementById(`build-preview-${activeId}`);
                if (buildPreview && builds) buildPreview.replaceChildren(builds.content.cloneNode(true));
                const bosses = document.getElementById(`boss-preview-${activeId}`);
                if (bossPreview && bosses) bossPreview.replaceChildren(bosses.content.cloneNode(true));
                const ratings = document.getElementById(`rating-preview-${activeId}`);
                if (ratingPreview && ratings) ratingPreview.replaceChildren(ratings.content.cloneNode(true));
                activePreview.replaceChildren(preview.content.cloneNode(true));
            }
            for (const badge of document.querySelectorAll("[data-active-badge]")) {
                badge.hidden = badge.dataset.activeBadge !== activeId;
            }
            const buildContext = document.querySelector("[data-character-builds]");
            if (buildContext) {
                const selectedIsActive = buildContext.dataset.characterBuilds === activeId;
                buildContext.querySelector("a").hidden = !selectedIsActive;
                buildContext.querySelector("[data-builds-hint]").hidden = selectedIsActive;
            }
            showStatus(activationMessage, body.message);
        } catch {
            showStatus(activationMessage, "Unable to reach RuneMind. Try again.", true);
        } finally {
            activationForms.forEach((item, index) => {
                const field = item.elements.namedItem("character_id");
                if (activeId && field.tagName === "SELECT") field.value = activeId;
                buttons[index].disabled = activeId
                    ? field.type === "hidden" && field.value === activeId
                    : disabled[index];
            });
        }
    });
}

const deletion = document.getElementById("delete-character");
if (deletion) {
    const open = document.getElementById("open-delete");
    const cancel = document.getElementById("cancel-delete");
    const form = deletion.querySelector("form[data-delete]");
    const message = form.querySelector("[role=status]");
    const button = form.querySelector("button[type=submit]");
    open.addEventListener("click", () => {
        showStatus(message, "");
        deletion.showModal();
    });
    cancel.addEventListener("click", () => deletion.close());
    deletion.addEventListener("cancel", event => {
        if (button.disabled) event.preventDefault();
    });
    form.addEventListener("submit", async event => {
        event.preventDefault();
        if (button.disabled) return;
        button.disabled = true;
        cancel.disabled = true;
        try {
            const { ok, body } = await api(form.getAttribute("action"), { confirm: true }, "DELETE");
            if (ok) {
                sessionStorage.setItem("character-saved", body.message);
                window.location.assign("/characters");
                return;
            }
            showStatus(message, body.error || "Could not delete this character.", true);
        } catch {
            showStatus(message, "Unable to reach RuneMind. Try again.", true);
        }
        button.disabled = false;
        cancel.disabled = false;
    });
}
