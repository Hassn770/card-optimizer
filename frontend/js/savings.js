/*
  Savings page: the user types what they spend in a typical month per
  category, and the server compares two things:
    - using the best of their cards in every category, and
    - using one single card for everything (the average over their cards).
  The difference is the saving. The maths lives in backend/savings.py.
*/

(function () {
  const el = Ui.el;
  const money = Ui.money;

  const states = {
    loading: document.getElementById("state-loading"),
    error: document.getElementById("state-error"),
    "no-cards": document.getElementById("state-no-cards"),
    ready: document.getElementById("state-ready"),
  };
  const form = document.getElementById("savings-form");
  const commonFields = document.getElementById("common-fields");
  const moreFields = document.getElementById("more-fields");
  // What most people spend on every month; the rest waits behind "more".
  const COMMON = ["groceries", "dining", "fuel", "online_shopping", "food_delivery", "telecom"];
  const formError = document.getElementById("form-error");
  const submitButton = document.getElementById("submit-button");
  const results = document.getElementById("results");

  let cardIds = [];

  function show(name) {
    Object.keys(states).forEach(function (key) {
      states[key].hidden = key !== name;
    });
  }

  // One row per category: its name and an amount field.
  function renderFields(categories) {
    commonFields.replaceChildren();
    moreFields.replaceChildren();
    const order = function (c) { return (COMMON.indexOf(c.code) + 1) || COMMON.length + 1; };
    categories.slice().sort(function (a, b) { return order(a) - order(b); }).forEach(function (category) {
      const row = el("div", "field-row");
      const input = el("input", "field-input");
      input.type = "text";
      input.inputMode = "decimal";
      input.autocomplete = "off";
      input.maxLength = 10;
      input.placeholder = "0";
      input.id = "spend-" + category.code;
      input.dataset.code = category.code;
      input.dataset.name = category.name_ar;
      const label = el("label", "field-label", category.name_ar);
      label.htmlFor = input.id;
      row.append(label, input);
      (COMMON.includes(category.code) ? commonFields : moreFields).appendChild(row);
    });
  }

  // Reads the form. Returns { spending } or { error, input }.
  function readSpending() {
    const spending = {};
    const inputs = form.querySelectorAll("input");
    for (let i = 0; i < inputs.length; i++) {
      const input = inputs[i];
      if (input.value.trim() === "") continue; // empty means "nothing here"
      const amount = Ui.parseAmount(input.value);
      if (amount === null) {
        return { error: "المبلغ في فئة «" + input.dataset.name + "» غير صحيح. اكتب رقماً مثل 1500.", input: input };
      }
      if (Number(amount) > 0) {
        spending[input.dataset.code] = amount;
      }
    }
    if (Object.keys(spending).length === 0) {
      return { error: "اكتب صرفك الشهري في فئة واحدة على الأقل.", input: inputs[0] };
    }
    return { spending: spending };
  }

  function renderResults(data) {
    results.replaceChildren();

    const total = el("article", "saving-total");
    if (cardIds.length < 2) {
      total.append(
        el("p", "best-label", "استردادك الشهري المتوقع"),
        el("p", "saving-amount", money(data.optimized_sar)),
        el("p", "", "تملك بطاقة واحدة فقط، فلا يوجد ما نقارنها به. أضف بطاقاتك الأخرى لترى الفرق.")
      );
    } else {
      total.append(
        el("p", "best-label", "توفيرك المتوقع"),
        el("p", "saving-amount", money(data.saving_sar) + " شهرياً"),
        el("p", "", "أي نحو " + money(data.yearly_saving_sar) + " في السنة."),
        el("p", "", "باختيار أفضل بطاقة لكل فئة تسترجع " + money(data.optimized_sar) +
          " شهرياً، مقابل " + money(data.baseline_sar) +
          " في المتوسط لو استخدمت بطاقة واحدة لكل شيء.")
      );
    }
    results.appendChild(total);

    const byCategory = el("section", "detail-section");
    byCategory.appendChild(el("h2", "section-title", "أفضل بطاقة لكل فئة"));
    const list = el("ul", "fact-list");
    data.by_category.forEach(function (row) {
      const item = el("li", "fact");
      const top = el("div", "fact-top");
      top.append(
        el("span", "fact-label", row.category_name_ar),
        el("span", "fact-value", money(row.returned_sar))
      );
      item.appendChild(top);
      item.appendChild(
        el("p", "fact-extra",
          row.best_card_name_ar
            ? row.best_card_name_ar + " · من صرف " + money(row.spending_sar)
            : "لا استرداد من أي بطاقة · من صرف " + money(row.spending_sar))
      );
      list.appendChild(item);
    });
    byCategory.appendChild(list);
    results.appendChild(byCategory);

    if (data.single_card_totals.length > 0) {
      const single = el("section", "detail-section");
      single.appendChild(el("h2", "section-title", "كل بطاقة وحدها، وهل تغطي رسومها السنوية؟"));
      const totals = el("ul", "fact-list");
      data.single_card_totals.forEach(function (row) {
        const item = el("li", "fact");
        const top = el("div", "fact-top");
        top.append(
          el("span", "fact-label", row.card_name_ar),
          el("span", "fact-value", money(row.returned_sar))
        );
        item.appendChild(top);
        const fee = Number(row.annual_fee_sar);
        const net = Number(row.yearly_net_sar);
        item.appendChild(el("p", "fact-note",
          fee > 0
            ? "في السنة: كاش باك " + money(Number(row.returned_sar) * 12) + " ناقص رسوم " +
              money(fee) + " = " + (net >= 0 ? "ربح " + money(net) : "خسارة " + money(-net))
            : "بلا رسوم سنوية مسجّلة"));
        totals.appendChild(item);
      });
      single.appendChild(totals);
      results.appendChild(single);
    }

    results.appendChild(
      el("p", "notice notice-warning",
        "هذا تقدير: يحسب الكاش باك فقط بحدوده الشهرية، ولا يشمل العروض المؤقتة. الرسوم السنوية لا تغيّر التوفير لأنك تدفعها في كل الحالات، لكنها تظهر عند كل بطاقة. ويفترض أن بنكك يصنّف مشترياتك كما صنّفتها هنا.")
    );
    results.hidden = false;
  }

  function renderResultsError(message) {
    const box = el("div", "state-message");
    box.setAttribute("role", "alert");
    const title = el("p", "state-title is-danger", "تعذّر حساب التوفير");
    box.append(title, el("p", "state-text", message + " اضغط «احسب التوفير» للمحاولة مرة أخرى."));
    results.replaceChildren(box);
    results.hidden = false;
  }

  form.addEventListener("submit", async function (event) {
    event.preventDefault();
    formError.hidden = true;

    const read = readSpending();
    if (read.error) {
      formError.textContent = read.error;
      formError.hidden = false;
      const hiddenIn = read.input.closest("details");
      if (hiddenIn) hiddenIn.open = true;
      read.input.focus();
      return;
    }

    submitButton.disabled = true;
    results.replaceChildren(
      el("div", "skeleton skeleton-block"),
      el("span", "visually-hidden", "جارٍ الحساب")
    );
    results.hidden = false;
    try {
      renderResults(await Api.savings(cardIds, read.spending));
    } catch (error) {
      renderResultsError(error.message);
    } finally {
      submitButton.disabled = false;
    }
    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    results.scrollIntoView({ behavior: reduceMotion ? "auto" : "smooth", block: "start" });
  });

  async function loadPage() {
    show("loading");
    let categories;
    try {
      cardIds = await Ui.loadMyCardIds();
      if (cardIds.length === 0) {
        show("no-cards");
        return;
      }
      categories = await Api.getCategories();
    } catch (error) {
      states.error.querySelector(".state-text").textContent = error.message;
      show("error");
      return;
    }
    renderFields(categories);
    show("ready");
  }

  document.getElementById("retry-button").addEventListener("click", loadPage);
  loadPage();
})();
