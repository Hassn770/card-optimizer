/*
  Compare page: every card in the database ranked for one kind of spending.
  The ranking is done by the server (GET /api/compare) with the same engine
  as the recommendation page; this file only reads the form and draws rows.
*/

(function () {
  const el = Ui.el;
  const form = document.getElementById("compare-form");
  const chipsBox = document.getElementById("category-chips");
  const monthlyInput = document.getElementById("monthly-input");
  const formError = document.getElementById("form-error");
  const states = {
    loading: document.getElementById("state-loading"),
    error: document.getElementById("state-error"),
    results: document.getElementById("results"),
  };
  const list = document.getElementById("compare-list");
  const summary = document.getElementById("compare-summary");

  // "other" is the catch-all bucket, not something a person shops for.
  const HIDDEN_CATEGORIES = ["other"];
  const DEFAULT_CATEGORY = "groceries";

  let selected = null;
  let banksById = {}; // card id -> { card, bank }, for the card picture

  function show(name) {
    Object.keys(states).forEach(function (key) { states[key].hidden = key !== name; });
  }

  function selectChip(code) {
    selected = code;
    chipsBox.querySelectorAll(".chip").forEach(function (chip) {
      chip.setAttribute("aria-pressed", String(chip.dataset.code === code));
    });
  }

  function renderChips(categories) {
    categories
      .filter(function (c) { return HIDDEN_CATEGORIES.indexOf(c.code) === -1; })
      .forEach(function (category) {
        const chip = el("button", "chip", category.name_ar);
        chip.type = "button";
        chip.dataset.code = category.code;
        chip.setAttribute("aria-pressed", "false");
        chip.addEventListener("click", function () {
          selectChip(category.code);
          run();
        });
        chipsBox.appendChild(chip);
      });
  }

  function row(result, index) {
    const item = el("li", "compare-row" + (index === 0 ? " is-best" : ""));
    const entry = banksById[result.card_id];
    if (entry) item.appendChild(CardFace.face(entry.card, entry.bank.code, entry.bank.name_ar));

    const main = el("div", "compare-main");
    if (index === 0) main.appendChild(el("span", "best-badge", "الأفضل لصرفك"));
    const name = el("a", "compare-name", (index + 1) + ". " + result.card_name_ar);
    name.href = "/card.html?id=" + encodeURIComponent(result.card_id);
    main.append(name, el("p", "compare-bank", result.bank_name_ar + " · " + result.reason));
    result.conditions.forEach(function (text) { main.appendChild(el("p", "compare-condition", text)); });
    item.appendChild(main);

    const numbers = el("dl", "compare-numbers");
    addNumber(numbers, "يرجع لك شهرياً", CardFace.formatSar(result.monthly_return_sar));
    addNumber(numbers, "الرسوم السنوية", CardFace.feeText(result.annual_fee_sar));
    const net = addNumber(numbers, "الصافي في السنة", CardFace.formatSar(result.yearly_net_sar));
    net.classList.add(Number(result.yearly_net_sar) < 0 ? "is-negative" : "is-positive");
    item.appendChild(numbers);
    return item;
  }

  function addNumber(listNode, label, value) {
    const box = el("div", "compare-number");
    const dd = el("dd", "", value);
    box.append(el("dt", "", label), dd);
    listNode.appendChild(box);
    return dd;
  }

  async function run() {
    formError.hidden = true;
    const amount = Ui.parseAmount(monthlyInput.value);
    if (amount === null || Number(amount) <= 0) {
      formError.textContent = "اكتب مبلغاً صحيحاً أكبر من صفر، مثل 2000.";
      formError.hidden = false;
      return;
    }
    const url = new URL(window.location.href);
    url.searchParams.set("category", selected);
    url.searchParams.set("monthly", amount);
    history.replaceState(null, "", url);

    show("loading");
    try {
      const data = await Api.compare(selected, amount);
      summary.textContent = "إذا صرفت " + CardFace.formatSar(data.monthly_spend_sar) +
        " شهرياً على " + data.category_name_ar + ":";
      list.replaceChildren.apply(list, data.results.map(row));
      show("results");
    } catch (error) {
      document.getElementById("error-text").textContent = error.message;
      show("error");
    }
  }

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    run();
  });

  async function start() {
    const params = new URLSearchParams(window.location.search);
    if (params.get("monthly")) monthlyInput.value = params.get("monthly");
    try {
      const both = await Promise.all([Api.getCategories(), Api.getBanks()]);
      renderChips(both[0]);
      both[1].forEach(function (bank) {
        bank.cards.forEach(function (card) { banksById[card.id] = { card: card, bank: bank }; });
      });
      const wanted = params.get("category");
      const known = both[0].some(function (c) { return c.code === wanted; });
      selectChip(known ? wanted : DEFAULT_CATEGORY);
      run();
    } catch (error) {
      document.getElementById("error-text").textContent = error.message;
      show("error");
    }
  }

  start();
})();
