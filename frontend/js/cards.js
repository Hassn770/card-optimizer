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

  const search = document.getElementById("card-search");
  const searchEmpty = document.getElementById("search-empty");

  let selectedIds = new Set();

  // So "الفرسان", "الفُرسان" and "alfursan" typed loosely still match.
  function plain(text) {
    return text.toLowerCase()
      .replace(/[\u064B-\u0652\u0640]/g, "")
      .replace(/[أإآ]/g, "ا").replace(/ة/g, "ه").replace(/ى/g, "ي")
      .trim();
  }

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
    bankList.querySelectorAll(".bank").forEach(function (group) {
      const picked = group.querySelectorAll("input:checked").length;
      group.querySelector(".bank-picked").textContent = picked
        ? "عندك " + picked
        : String(group.querySelectorAll("input").length);
      group.querySelector(".bank-picked").classList.toggle("is-picked", picked > 0);
    });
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

      // Closed until tapped or searched, so 150 cards are not one long list.
      const group = document.createElement("details");
      group.className = "bank";
      group.open = bank.cards.some(function (card) { return selectedIds.has(card.id); });

      const name = document.createElement("summary");
      name.className = "bank-name";
      name.append(
        Ui.withLogo("span", "bank-name-row", bank.code, bank.name_ar),
        Ui.el("span", "bank-picked")
      );
      group.appendChild(name);

      const list = document.createElement("ul");
      list.className = "card-list";

      bank.cards.forEach(function (card) {
        const item = document.createElement("li");
        item.className = "card-item";
        item.dataset.search = plain([card.name_ar, card.name_en, bank.name_ar, bank.name_en].join(" "));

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

        const text = Ui.el("span", "card-text");
        text.append(cardName, type);
        label.append(checkbox, CardFace.face(card, bank.code, bank.name_ar), text);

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

  // Every typed word must appear in the card's or the bank's name.
  search.addEventListener("input", function () {
    const words = plain(search.value).split(/\s+/).filter(Boolean);
    let found = 0;
    bankList.querySelectorAll(".bank").forEach(function (group) {
      let inGroup = 0;
      group.querySelectorAll(".card-item").forEach(function (item) {
        const match = words.every(function (word) { return item.dataset.search.includes(word); });
        item.hidden = !match;
        if (match) inGroup += 1;
      });
      group.hidden = inGroup === 0;
      group.open = words.length ? inGroup > 0 : group.querySelector("input:checked") !== null;
      found += inGroup;
    });
    searchEmpty.hidden = found > 0;
  });

  // Enter in the search box must not submit and reload the page.
  states.ready.addEventListener("submit", function (event) { event.preventDefault(); });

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
