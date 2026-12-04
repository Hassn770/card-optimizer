/*
  "My cards" page: show every card grouped by bank, let the user tick the ones
  they own, and save each change at once on their device.
*/

(function () {
  const CARD_TYPE_LABELS = { credit: "ائتمانية", mada: "مدى", prepaid: "مسبقة الدفع" };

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

  // A tone per bank, so the tiles read as cards from different banks. These
  // are plain colours chosen for contrast with white text, not the banks'
  // logos or official brand colours.
  const BANK_TONES = {
    RAJHI: "#1d3a8a",
    SNB: "#0b5e48",
    SAB: "#7a1f3d",
    ALINMA: "#6b4a1c",
    ALJAZIRA: "#2f4858",
  };

  // "مصرف الراجحي" -> "ر", "البنك الأهلي السعودي" -> "أ".
  function bankInitial(name) {
    return name.replace(/^(مصرف|البنك|بنك)\s+/, "").replace(/^ال/, "").slice(0, 1);
  }

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  // Build the tiles with createElement and textContent, never innerHTML:
  // names from the server are inserted as text, so they can never run as HTML.
  function renderBanks(banks) {
    bankList.replaceChildren();
    banks.forEach(function (bank) {
      if (bank.cards.length === 0) return;

      const group = el("fieldset", "bank");
      group.style.setProperty("--bank", BANK_TONES[bank.code] || "#0f2a4a");

      const legend = el("legend", "bank-name");
      legend.append(
        el("span", "bank-mark", bankInitial(bank.name_ar)),
        el("span", "bank-title", bank.name_ar),
        el("span", "bank-count", bank.cards.length + " بطاقات")
      );
      group.appendChild(legend);

      const list = el("ul", "card-grid");

      bank.cards.forEach(function (card) {
        const item = el("li", "card-tile");

        // The whole card is the checkbox's label: tap anywhere to select it.
        const label = el("label", "card-face");

        const checkbox = document.createElement("input");
        checkbox.type = "checkbox";
        checkbox.className = "card-check";
        checkbox.value = String(card.id);
        checkbox.checked = selectedIds.has(card.id);

        const top = el("span", "card-top");
        top.append(el("span", "card-bank", bank.name_ar), el("span", "card-tick"));

        const chip = el("span", "card-chip");
        chip.setAttribute("aria-hidden", "true");

        const cardName = el("span", "card-name", card.name_ar);

        const tags = el("span", "card-tags");
        tags.appendChild(el("span", "card-tag", CARD_TYPE_LABELS[card.card_type] || card.card_type));
        tags.appendChild(el("span", "card-tag",
          card.reward_type === "points" ? "نقاط" : "كاش باك"));

        label.append(checkbox, top, chip, cardName, tags);

        // Outside the label, so tapping it opens the page instead of selecting.
        const details = el("a", "card-details-link", "التفاصيل والمصادر");
        details.href = "/card.html?id=" + card.id;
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
