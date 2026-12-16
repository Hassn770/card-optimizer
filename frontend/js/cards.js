/*
  "My cards" page: show every card grouped by bank, let the user tick the ones
  they own, and save each change at once on their device.
*/

(function () {
  const CARD_TYPE_LABELS = { credit: "ائتمانية", mada: "خصم مباشر", prepaid: "مسبقة الدفع" };

  const states = {
    loading: document.getElementById("state-loading"),
    error: document.getElementById("state-error"),
    empty: document.getElementById("state-empty"),
    ready: document.getElementById("state-ready"),
  };
  const bankList = document.getElementById("bank-list");
  const saveBar = document.getElementById("save-bar");
  const selectedCount = document.getElementById("selected-count");
  const clearButton = document.getElementById("clear-button");
  const storageWarning = document.getElementById("storage-warning");

  let selectedIds = new Set();

  // Show one state block and hide the other three.
  function show(name) {
    Object.keys(states).forEach(function (key) {
      states[key].hidden = key !== name;
    });
    saveBar.hidden = name !== "ready";
  }

  // Arabic has different words for 1, 2, 3-10 and 11+.
  function countText(count) {
    if (count === 0) return "لم تختر أي بطاقة";
    if (count === 1) return "اخترت بطاقة واحدة";
    if (count === 2) return "اخترت بطاقتين";
    if (count <= 10) return "اخترت " + count + " بطاقات";
    return "اخترت " + count + " بطاقة";
  }

  function updateSaveBar() {
    selectedCount.textContent = countText(selectedIds.size);
    clearButton.disabled = selectedIds.size === 0;
  }

  function persist() {
    const saved = CardStorage.save(Array.from(selectedIds));
    storageWarning.hidden = saved;
    updateSaveBar();
  }

  // Build the list with createElement and textContent, never innerHTML:
  // names from the server are inserted as text, so they can never run as HTML.
  function renderBanks(banks) {
    bankList.replaceChildren();
    banks.forEach(function (bank) {
      if (bank.cards.length === 0) return;

      const group = document.createElement("fieldset");
      group.className = "bank";

      const name = document.createElement("legend");
      name.className = "bank-name";
      name.appendChild(Ui.withLogo("span", "bank-name-row", bank.code, bank.name_ar));
      group.appendChild(name);

      const list = document.createElement("ul");
      list.className = "card-list";

      bank.cards.forEach(function (card) {
        const item = document.createElement("li");
        item.className = "card-item";

        const label = document.createElement("label");
        label.className = "card-option";

        const checkbox = document.createElement("input");
        checkbox.type = "checkbox";
        checkbox.value = String(card.id);
        checkbox.checked = selectedIds.has(card.id);

        const cardName = document.createElement("span");
        cardName.className = "card-name";
        cardName.textContent = card.name_ar;

        const type = document.createElement("span");
        type.className = "card-type";
        type.textContent = (CARD_TYPE_LABELS[card.card_type] || card.card_type) +
          (card.reward_type === "points" ? " · نقاط" : "");

        label.append(checkbox, cardName, type);

        // Outside the label, so tapping it opens the page instead of ticking.
        const details = document.createElement("a");
        details.className = "card-details-link";
        details.href = "/card.html?id=" + card.id;
        details.textContent = "التفاصيل";
        details.setAttribute("aria-label", "تفاصيل " + card.name_ar);

        item.append(label, details);
        list.appendChild(item);
      });

      group.appendChild(list);
      bankList.appendChild(group);
    });
  }

  async function loadPage() {
    show("loading");
    let banks;
    try {
      banks = await Api.getBanks();
    } catch (error) {
      states.error.querySelector(".state-text").textContent = error.message;
      show("error");
      return;
    }

    const existingIds = new Set();
    banks.forEach(function (bank) {
      bank.cards.forEach(function (card) { existingIds.add(card.id); });
    });
    if (existingIds.size === 0) {
      show("empty");
      return;
    }

    // Drop saved ids of cards that no longer exist, so a removed card can
    // never be sent to the recommendation later.
    const saved = CardStorage.load();
    selectedIds = new Set(saved.filter(function (id) { return existingIds.has(id); }));
    if (selectedIds.size !== saved.length) {
      CardStorage.save(Array.from(selectedIds));
    }

    renderBanks(banks);
    updateSaveBar();
    show("ready");
  }

  // One listener on the list handles every checkbox (event delegation).
  bankList.addEventListener("change", function (event) {
    const checkbox = event.target;
    if (checkbox.type !== "checkbox") return;
    const id = Number(checkbox.value);
    if (checkbox.checked) {
      selectedIds.add(id);
    } else {
      selectedIds.delete(id);
    }
    persist();
  });

  clearButton.addEventListener("click", function () {
    selectedIds.clear();
    bankList.querySelectorAll("input[type=checkbox]").forEach(function (checkbox) {
      checkbox.checked = false;
    });
    persist();
  });

  document.getElementById("retry-button").addEventListener("click", loadPage);

  storageWarning.hidden = CardStorage.isAvailable();
  loadPage();
})();
