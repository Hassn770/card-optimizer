/*
  Compare page: every card in the database ranked for one kind of spending.
  The ranking is done by the server (GET /api/compare) with the same engine
  as the recommendation page. This file reads the form, filters the answer by
  kind of card and bank, and draws the rows, a page at a time.
*/

(function () {
  const el = Ui.el;
  const form = document.getElementById("compare-form");
  const chipsBox = document.getElementById("category-chips");
  const monthlyInput = document.getElementById("monthly-input");
  const formError = document.getElementById("form-error");
  const bankSelect = document.getElementById("bank-select");
  const showChips = document.querySelectorAll(".chip[data-show]");
  const states = {
    loading: document.getElementById("state-loading"),
    error: document.getElementById("state-error"),
    results: document.getElementById("results"),
  };
  const list = document.getElementById("compare-list");
  const summary = document.getElementById("compare-summary");
  const moreButton = document.getElementById("more-button");
  const unvalued = document.getElementById("unvalued");

  // "other" is the catch-all bucket, not something a person shops for.
  const HIDDEN_CATEGORIES = ["other"];
  const DEFAULT_CATEGORY = "groceries";
  const FIRST_ROWS = 10;
  const MORE_ROWS = 20;
  const TYPING_DELAY_MS = 400;

  let selected = null;
  let entries = {}; // card id -> { card, bank }, for the picture and filters
  let answer = null; // the last answer from the server
  let shownRows = FIRST_ROWS;
  let filter = "all";
  let runNumber = 0; // ignore answers that arrive after a newer request
  let typingTimer = null;

  function show(name) {
    Object.keys(states).forEach(function (key) { states[key].hidden = key !== name; });
  }

  function showError(message) {
    document.getElementById("error-text").textContent = message;
    show("error");
  }

  function selectChip(code) {
    selected = code;
    chipsBox.querySelectorAll(".chip").forEach(function (chip) {
      chip.setAttribute("aria-pressed", String(chip.dataset.code === code));
    });
  }

  // On a phone the chips are one scrolling row: bring the chosen one into it.
  function revealChip() {
    const chip = chipsBox.querySelector('[aria-pressed="true"]');
    if (!chip) return;
    const row = chipsBox.getBoundingClientRect();
    const box = chip.getBoundingClientRect();
    chipsBox.scrollLeft += box.left + box.width / 2 - (row.left + row.width / 2);
  }

  function renderChips(categories) {
    chipsBox.replaceChildren();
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

  function renderBanks(banks) {
    bankSelect.replaceChildren(bankSelect.options[0]);
    banks.forEach(function (bank) {
      if (bank.cards.length === 0) return;
      const option = el("option", "", bank.name_ar);
      option.value = bank.code;
      bankSelect.appendChild(option);
    });
  }

  // ------------------------------------------------------------------ rows

  function row(result, isBest) {
    const item = el("li", "compare-row" + (isBest ? " is-best" : ""));
    const main = el("div");
    if (isBest) main.appendChild(el("span", "best-badge", "الأفضل لصرفك"));
    const name = el("a", "compare-name", result.card_name_ar);
    name.href = "/card.html?id=" + encodeURIComponent(result.card_id);
    main.append(name, el("p", "compare-bank", result.bank_name_ar + " · " + result.reason));
    result.conditions.forEach(function (text) { main.appendChild(el("p", "compare-condition", text)); });
    item.append(CardFace.thumb(entries[result.card_id]), main);
    return item;
  }

  function feeWords(result) {
    return Number(result.annual_fee_sar) ? "رسومها " + CardFace.formatSar(result.annual_fee_sar) : "بدون رسوم";
  }

  // A card we can count: the yearly net is the number that decides.
  function valuedRow(result, isBest) {
    const item = row(result, isBest);
    const net = Number(result.yearly_net_sar);
    const numbers = el("div", "compare-numbers");
    numbers.append(
      el("span", "compare-net" + (net < 0 ? " is-negative" : ""), CardFace.formatSar(net)),
      el("span", "compare-sums", "يرجع " + CardFace.formatSar(result.monthly_return_sar) + " شهرياً · " + feeWords(result))
    );
    item.appendChild(numbers);
    return item;
  }

  function unvaluedRow(result) {
    const item = row(result, false);
    const numbers = el("div", "compare-numbers");
    numbers.appendChild(el("span", "compare-net", CardFace.feeText(result.annual_fee_sar)));
    item.appendChild(numbers);
    return item;
  }

  function render() {
    const wanted = answer.results.filter(function (result) {
      const entry = entries[result.card_id];
      if (!entry) return filter === "all" && !bankSelect.value;
      return CardFace.matches(filter, entry.card) && (!bankSelect.value || entry.bank.code === bankSelect.value);
    });
    const isUnvalued = function (result) {
      const entry = entries[result.card_id];
      return Boolean(entry) && CardFace.isUnvalued(entry.card) && Number(result.monthly_return_sar) === 0;
    };
    // Cards that return nothing here have nothing to compare.
    const ranked = wanted.filter(function (r) { return Number(r.monthly_return_sar) > 0; });
    const points = wanted.filter(isUnvalued);

    summary.textContent = ranked.length === 0
      ? "ولا بطاقة بهذه الشروط ترجّع لك مبلغاً نقدر نحسبه على " + answer.category_name_ar + ". غيّر الفلتر أو البنك."
      : "صافي السنة لو صرفت " + CardFace.formatSar(answer.monthly_spend_sar) + " شهرياً على " +
        answer.category_name_ar + ". ترجّع لك مبلغاً هنا: " + ranked.length + " من " + answer.results.length + " بطاقة.";
    list.replaceChildren.apply(list, ranked.slice(0, shownRows).map(function (result, index) {
      return valuedRow(result, index === 0 && Number(result.yearly_net_sar) > 0);
    }));

    const left = ranked.length - shownRows;
    moreButton.hidden = left <= 0;
    moreButton.textContent = "اعرض المزيد (باقي " + left + ")";

    unvalued.hidden = points.length === 0;
    document.getElementById("unvalued-title").textContent = "بطاقات نقاط قيمتها غير معلنة (" + points.length + ")";
    const unvaluedList = document.getElementById("unvalued-list");
    unvaluedList.replaceChildren.apply(unvaluedList, points.map(unvaluedRow));
  }

  // ------------------------------------------------------------------- run

  async function run() {
    clearTimeout(typingTimer);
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

    const number = ++runNumber;
    if (states.results.hidden) show("loading");
    else states.results.setAttribute("aria-busy", "true"); // the rows stay until the answer comes
    try {
      const data = await Api.compare(selected, amount);
      if (number !== runNumber) return;
      states.results.removeAttribute("aria-busy");
      answer = data;
      shownRows = FIRST_ROWS;
      render();
      show("results");
    } catch (error) {
      if (number !== runNumber) return;
      states.results.removeAttribute("aria-busy");
      showError(error.message);
    }
  }

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    run();
  });
  monthlyInput.addEventListener("input", function () {
    clearTimeout(typingTimer);
    typingTimer = setTimeout(run, TYPING_DELAY_MS);
  });

  function refilter() {
    shownRows = FIRST_ROWS;
    if (answer) render();
  }
  showChips.forEach(function (chip) {
    chip.addEventListener("click", function () {
      filter = chip.dataset.show;
      showChips.forEach(function (other) { other.setAttribute("aria-pressed", String(other === chip)); });
      refilter();
    });
  });
  bankSelect.addEventListener("change", refilter);

  moreButton.addEventListener("click", function () {
    const next = shownRows;
    shownRows += MORE_ROWS;
    render();
    // Keep the keyboard where the new rows start, not on a button that moved.
    const first = list.children[next];
    if (first) first.querySelector("a").focus({ preventScroll: true });
  });

  async function start() {
    const params = new URLSearchParams(window.location.search);
    if (params.get("monthly")) monthlyInput.value = params.get("monthly");
    show("loading");
    try {
      const both = await Promise.all([Api.getCategories(), Api.getBanks()]);
      renderChips(both[0]);
      renderBanks(both[1]);
      both[1].forEach(function (bank) {
        bank.cards.forEach(function (card) { entries[card.id] = { card: card, bank: bank }; });
      });
      const wanted = params.get("category");
      const known = both[0].some(function (c) { return c.code === wanted; });
      selectChip(known ? wanted : DEFAULT_CATEGORY);
      revealChip();
      run();
    } catch (error) {
      showError(error.message);
    }
  }

  document.getElementById("retry-button").addEventListener("click", function () {
    if (selected) run(); else start();
  });
  start();
})();
