const characterForm = document.getElementById("character-form");
const attributeInputs = Array.from(characterForm.querySelectorAll('input[type="number"]'));
const characterMessage = document.getElementById("character-message");

// ==========================================
// SAVE CHARACTER
// ==========================================

characterForm.addEventListener("submit", async function (event) {
    event.preventDefault();

    const characterData = { name: characterForm.elements.namedItem("name").value.trim() };
    for (const input of attributeInputs) {
        characterData[input.name] = input.valueAsNumber;
    }

    try {
        const response = await fetch("/api/characters", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify(characterData)
        });

        const result = await response.json();

        if (response.ok) {
            characterMessage.textContent = result.message;
            characterForm.reset();

            // Refresh the saved characters immediately
            await loadCharacters();
        } else {
            characterMessage.textContent =
                result.error || "Failed to save character.";
        }

    } catch (error) {
        characterMessage.textContent =
            "Could not connect to the server.";
    }
});


// ==========================================
// LOAD SAVED CHARACTERS
// ==========================================

async function loadCharacters() {
    const characterList = document.getElementById("character-list");

    try {
        const response = await fetch("/api/characters");
        const result = await response.json();

        if (!response.ok) {
            characterList.textContent =
                result.error || "Failed to load characters.";
            return;
        }

        characterList.replaceChildren();

        if (result.characters.length === 0) {
            const message = document.createElement("p");
            message.textContent = "You have no saved characters yet.";
            characterList.appendChild(message);
            return;
        }

        result.characters.forEach(function (character) {
            const card = document.createElement("div");
            card.className = "rm-panel";
            card.style.marginTop = "15px";

            const name = document.createElement("h3");
            name.textContent = character.name;

            const attributes = document.createElement("p");
            attributes.textContent = attributeInputs
                .map(input => `${input.labels[0].textContent}: ${character[input.name]}`)
                .join(" | ");

            card.appendChild(name);
            card.appendChild(attributes);
            characterList.appendChild(card);
        });

    } catch (error) {
        characterList.textContent =
            "Could not load saved characters.";
    }
}


// ==========================================
// LOAD CHARACTERS WHEN PAGE OPENS
// ==========================================

loadCharacters();