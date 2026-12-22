/*
  Recommendation page: the user types a merchant and an amount, and we show
  their own cards ranked from best to worst for that purchase.

  The ranking itself is done by the server (POST /api/recommendations). This
  file only collects the input, calls the server and draws the answer.
*/

(function () {
  const SEARCH_DELAY_MS = 250; // wait for a pause in typing before searching
  const MIN_QUERY_LENGTH = 2;

  const states = {
    loading: document.getElementById("state-loading"),
    error: document.getElementById("state-error"),
    "no-cards": document.getElementById("state-no-cards"),
    ready: document.getElementById("state-ready"),
  };
  const form = document.getElementById("purchase-form");
  const merchantInput = document.getElementById("merchant-input");
  const amountInput = document.getElementById("amount-input");
  const suggestions = document.getElementById("suggestions");
  const merchantHint = document.getElementById("merchant-hint");
  const formError = document.getElementById("form-error");
  const submitButton = document.getElementById("submit-button");
  const results = document.getElementById("results");

  const myDeck = document.getElementById("my-deck");

  let cardIds = [];
  let selectedMerchant = null; // the merchant picked from the suggestions
  let searchTimer = null;
  let searchNumber = 0; // lets us ignore answers to searches that are out of date
  let lastAmount = null; // the amount of the result on screen, for re-running

  function show(name) {
    Object.keys(states).forEach(function (key) {
      states[key].hidden = key !== name;
    });
  }

  const el = Ui.el;
  const money = Ui.money;
  const formatDate = Ui.formatDate;

  function showFormError(message) {
    formError.textContent = message;
    formError.hidden = false;
  }

  function clearFormError() {
    formError.hidden = true;
  }

  function showHint(message) {
    merchantHint.textContent = message;
    merchantHint.hidden = false;
  }

  function hideSuggestions() {
    suggestions.hidden = true;
    suggestions.replaceChildren();
  }

  // ---------------------------------------------------------------- search

  function renderSuggestions(merchants) {
    suggestions.replaceChildren();
    merchants.forEach(function (merchant) {
      const item = document.createElement("li");
      // A real <button>, so it works with the keyboard and screen readers.
      const button = el("button", "suggestion");
      button.type = "button";
      button.append(
        el("span", "suggestion-name", merchant.name_ar),
        el("span", "suggestion-detail", merchant.name_en + " · " + merchant.category_name_ar)
      );
      button.addEventListener("click", function () { selectMerchant(merchant); });
      item.appendChild(button);
      suggestions.appendChild(item);
    });
    suggestions.hidden = merchants.length === 0;
  }

  function selectMerchant(merchant) {
    selectedMerchant = merchant;
    merchantInput.value = merchant.name_ar;
    hideSuggestions();
    merchantHint.hidden = true;
    clearFormError();
    amountInput.focus();
  }

  async function runSearch(query) {
    const myNumber = ++searchNumber;
    let merchants;
    try {
      merchants = await Api.searchMerchants(query);
    } catch (error) {
      if (myNumber !== searchNumber) return;
      hideSuggestions();
      showHint("تعذّر البحث عن المتجر. " + error.message);
      return;
    }
    // The user kept typing while we waited: a newer search is on its way.
    if (myNumber !== searchNumber) return;

    renderSuggestions(merchants);
    if (merchants.length === 0) {
      showHint("لم نجد هذا المتجر في قائمتنا. يمكنك المتابعة وسنحسب على النسبة الأساسية لكل بطاقة.");
    } else {
      merchantHint.hidden = true;
    }
  }

  merchantInput.addEventListener("input", function () {
    selectedMerchant = null; // any edit cancels the earlier choice
    clearFormError();
    clearTimeout(searchTimer);
    searchNumber++; // cancel answers still on their way

    const query = merchantInput.value.trim();
    if (query.length < MIN_QUERY_LENGTH) {
      hideSuggestions();
      merchantHint.hidden = true;
      return;
    }
    searchTimer = setTimeout(function () { runSearch(query); }, SEARCH_DELAY_MS);
  });

  // --------------------------------------------------------------- results

  function renderOffer(result) {
    const box = el("div", "offer");
    box.appendChild(el("p", "offer-title", "عرض: " + result.offer_title));
    if (result.promo_code) {
      const line = el("p", "offer-line", "كود الخصم: ");
      line.appendChild(el("strong", "promo-code", result.promo_code));
      box.appendChild(line);
    }
    if (result.offer_end_date) {
      box.appendChild(el("p", "offer-line", "ينتهي العرض في " + formatDate(result.offer_end_date)));
    }
    return box;
  }

  // A purchase abroad can cost more in fees than it returns.
  function returnText(amount) {
    const value = Number(amount);
    if (value < 0) return "تخسر " + money(-value) + " (الرسوم أكثر من الكاش باك)";
    return "تسترجع " + money(amount);
  }

  function renderConditions(result, container) {
    (result.conditions || []).forEach(function (text) {
      container.appendChild(el("p", "notice notice-warning", text));
    });
  }

  // "I paid with this card": adds the purchase to this month's spending on the
  // device, so the next recommendation sees how much of each cap is used.
  function renderPaidButton(result, data) {
    const button = el("button", "button button-quiet button-inline", "دفعت بهذه البطاقة");
    button.type = "button";
    button.addEventListener("click", function () {
      // A foreign purchase counts toward the card's international rule.
      const category = data.is_international ? "international"
        : (data.merchant ? data.merchant.category_code : "other");
      MonthlySpend.add(result.card_id, category, data.amount_sar);
      button.disabled = true;
      button.textContent = "سجّلناها. صرفك بهذه البطاقة هذا الشهر " +
        money(MonthlySpend.cardTotal(result.card_id));
      renderSpendSummary();
    });
    return button;
  }

  function renderSpendSummary() {
    const box = document.getElementById("spend-summary");
    if (!box) return;
    const total = MonthlySpend.grandTotal(cardIds);
    box.replaceChildren();
    if (total <= 0) {
      box.appendChild(el("p", "field-hint",
        "بعد كل عملية اضغط «دفعت بهذه البطاقة» لنحسب المتبقي من السقف الشهري في كل بطاقة."));
      return;
    }
    box.appendChild(el("p", "field-hint", "صرف مسجّل هذا الشهر على بطاقاتك: " + money(total)));
    const reset = el("button", "button button-quiet button-inline", "تصفير صرف هذا الشهر");
    reset.type = "button";
    reset.addEventListener("click", function () {
      MonthlySpend.reset();
      renderSpendSummary();
    });
    box.appendChild(reset);
  }

  // A points card whose bank does not publish a point's value: the engine
  // returns points, not riyals.
  function pointsOnly(result) {
    return result.points_earned != null && Number(result.amount_returned_sar) === 0;
  }

  function amountText(result) {
    if (pointsOnly(result)) return Number(result.points_earned) + " نقطة";
    const amount = Number(result.amount_returned_sar);
    return amount < 0 ? "−" + money(-amount) : money(result.amount_returned_sar);
  }

  function renderBest(result, saving, data) {
    const nothing = Number(result.amount_returned_sar) <= 0;
    const box = el("article", "best-card");
    box.appendChild(el("p", "best-label", nothing ? "لا استرداد من أي بطاقة هنا" : "أفضل بطاقة"));
    if (result.image) {
      const photo = el("img", "best-photo");
      photo.alt = "";
      photo.src = "/img/cards/" + result.image;
      photo.addEventListener("error", function () { photo.remove(); });
      box.appendChild(photo);
    }
    box.appendChild(el("h2", "best-name", result.card_name_ar));
    box.appendChild(Ui.withLogo("p", "best-bank", result.bank_code, result.bank_name_ar));
    box.appendChild(el("p", "best-amount", pointsOnly(result)
      ? Number(result.points_earned) + " نقطة"
      : returnText(result.amount_returned_sar)));
    box.appendChild(el("p", "best-reason", result.reason));
    const details = el("a", "best-details", "تفاصيل البطاقة ومصادرها");
    details.href = "/card.html?id=" + result.card_id;
    box.appendChild(details);
    if (result.applied_offer_id !== null && result.offer_title) {
      box.appendChild(renderOffer(result));
    }
    renderConditions(result, box);
    box.appendChild(renderPaidButton(result, data));
    if (saving !== null && Number(saving) > 0) {
      box.appendChild(
        el("p", "best-saving", "أكثر بـ " + money(saving) + " من متوسط بطاقاتك الأخرى.")
      );
    }
    return box;
  }

  function renderOthers(others, data) {
    const section = el("section", "others");
    section.appendChild(el("h2", "section-title", "بطاقاتك الأخرى"));
    const list = el("ol", "other-list");
    others.forEach(function (result) {
      const item = el("li", "other-item");
      const top = el("div", "other-top");
      top.append(
        Ui.withLogo("span", "other-name", result.bank_code, result.card_name_ar),
        el("span", "other-amount", amountText(result))
      );
      item.append(top, el("p", "other-reason", result.reason));
      if (result.applied_offer_id !== null && result.offer_end_date) {
        item.appendChild(
          el("p", "other-reason", "ينتهي العرض في " + formatDate(result.offer_end_date))
        );
      }
      renderConditions(result, item);
      item.appendChild(renderPaidButton(result, data));
      list.appendChild(item);
    });
    section.appendChild(list);
    return section;
  }

  function renderMerchantLine(data) {
    const box = el("div", "merchant-summary");
    if (data.is_international) {
      const name = data.merchant ? data.merchant.name_ar : "متجر خارج المملكة";
      box.appendChild(el("p", "merchant-line", name + " · مشتريات دولية · " + money(data.amount_sar)));
      box.appendChild(el("p", "notice", "حسبنا نسبة المشتريات الدولية في كل بطاقة. رسوم العمليات الدولية (غالباً 2%) تُضاف على المبلغ ولا تظهر هنا."));
      return box;
    }
    if (data.merchant === null) {
      box.appendChild(el("p", "merchant-line", "متجر غير موجود في قائمتنا · " + money(data.amount_sar)));
      box.appendChild(
        el("p", "notice notice-warning",
          "لا نعرف تصنيف هذا المتجر، فالحساب على النسبة الأساسية لكل بطاقة. قد تحصل على أكثر إن كان المتجر ضمن فئة مميزة في بطاقتك.")
      );
      return box;
    }

    box.appendChild(
      el("p", "merchant-line",
        data.merchant.name_ar + " · " + data.merchant.category_name_ar + " · " + money(data.amount_sar))
    );
    if (data.is_estimated) {
      const notice = el("div", "notice notice-warning");
      notice.appendChild(
        el("p", "", "تصنيف هذا المتجر تقديري، وقد يسجّله بنكك تحت فئة أخرى فيختلف الاسترداد.")
      );
      const button = el("button", "button button-quiet button-inline", "صحّح التصنيف");
      button.type = "button";
      button.addEventListener("click", function () {
        button.hidden = true;
        openCorrection(data.merchant, notice);
      });
      notice.appendChild(button);
      box.appendChild(notice);
    }
    return box;
  }

  function renderResults(data) {
    results.replaceChildren();
    results.appendChild(renderMerchantLine(data));
    if (data.results.length === 0) {
      results.appendChild(el("p", "state-message", "لا توجد نتائج لهذه العملية."));
    } else {
      results.appendChild(renderBest(data.results[0], data.saving_vs_other_cards_sar, data));
      if (data.results.length > 1) {
        results.appendChild(renderOthers(data.results.slice(1), data));
      }
    }
    results.hidden = false;
  }

  function renderResultsLoading() {
    myDeck.hidden = true;
    results.replaceChildren(
      el("div", "skeleton skeleton-block"),
      el("div", "skeleton skeleton-row"),
      el("span", "visually-hidden", "جارٍ حساب أفضل بطاقة")
    );
    results.hidden = false;
  }

  function renderResultsError(message, retry) {
    const box = el("div", "state-message");
    box.setAttribute("role", "alert");
    const title = el("p", "state-title", "تعذّر حساب التوصية");
    title.classList.add("is-danger");
    const button = el("button", "button", "إعادة المحاولة");
    button.type = "button";
    button.addEventListener("click", retry);
    box.append(title, el("p", "state-text", message), button);
    results.replaceChildren(box);
    results.hidden = false;
  }

  async function fetchRecommendation(merchant, amount) {
    lastAmount = amount;
    submitButton.disabled = true;
    renderResultsLoading();
    try {
      const data = await Api.recommend(
        merchant ? merchant.id : null, amount, cardIds, MonthlySpend.forCards(cardIds),
        document.getElementById("international-input").checked
      );
      renderResults(data);
    } catch (error) {
      renderResultsError(error.message, function () { fetchRecommendation(merchant, amount); });
    } finally {
      submitButton.disabled = false;
    }
    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    results.scrollIntoView({ behavior: reduceMotion ? "auto" : "smooth", block: "start" });
  }

  // ------------------------------------------------------------ correction

  // Opens a small form inside the "estimated" notice: pick the category your
  // bank statement showed, and send it as one vote.
  async function openCorrection(merchant, container) {
    const panel = el("div", "correction");
    const status = el("p", "correction-status", "جارٍ تحميل الفئات…");
    panel.appendChild(status);
    container.appendChild(panel);

    let categories;
    try {
      categories = await Api.getCategories();
    } catch (error) {
      status.textContent = "تعذّر تحميل الفئات. " + error.message;
      return;
    }

    const label = el("label", "field-label", "الفئة التي ظهرت في كشف حسابك");
    const select = el("select", "field-input");
    select.id = "correction-category";
    label.htmlFor = select.id;
    categories.forEach(function (category) {
      const option = el("option", "", category.name_ar);
      option.value = category.code;
      option.selected = category.code === merchant.category_code;
      select.appendChild(option);
    });
    const send = el("button", "button", "إرسال التصحيح");
    send.type = "button";
    status.textContent = "";
    panel.replaceChildren(label, select, send, status);

    send.addEventListener("click", async function () {
      send.disabled = true;
      status.textContent = "جارٍ الإرسال…";
      try {
        const answer = await Api.sendCorrection(merchant.id, select.value, DeviceId.get());
        // Votes are reviewed by a person before the category changes.
        panel.replaceChildren(el("p", "correction-status", answer.message));
      } catch (error) {
        status.textContent = error.message;
        send.disabled = false;
      }
    });
  }

  // ---------------------------------------------------------------- submit

  form.addEventListener("submit", async function (event) {
    event.preventDefault(); // stay on the page instead of reloading it
    clearFormError();
    clearTimeout(searchTimer);
    searchNumber++;

    const name = merchantInput.value.trim();
    let amount = Ui.parseAmount(amountInput.value);
    if (amount !== null && Number(amount) <= 0) amount = null;
    if (name.length === 0) {
      showFormError("اكتب اسم المتجر.");
      merchantInput.focus();
      return;
    }
    if (amount === null) {
      showFormError("اكتب مبلغاً صحيحاً أكبر من صفر، مثل 250 أو 99.50.");
      amountInput.focus();
      return;
    }

    let merchant = selectedMerchant;
    if (merchant === null) {
      // The user typed a name but did not pick from the list. Search once
      // more: if we know similar merchants they must choose, so we never
      // guess a merchant on their behalf.
      let matches = [];
      if (name.length >= MIN_QUERY_LENGTH) {
        submitButton.disabled = true;
        try {
          matches = await Api.searchMerchants(name);
        } catch (error) {
          showFormError("تعذّر البحث عن المتجر. " + error.message);
          return;
        } finally {
          submitButton.disabled = false;
        }
      }
      if (matches.length > 0) {
        renderSuggestions(matches);
        merchantHint.hidden = true;
        showFormError("اختر المتجر من القائمة.");
        return;
      }
    }

    hideSuggestions();
    merchantHint.hidden = true;
    fetchRecommendation(merchant, amount);
  });

  // ------------------------------------------------------------------ load

  // The cards we choose from, shown until there is an answer to show.
  function renderDeck(cards) {
    const deck = document.getElementById("deck");
    document.getElementById("deck-title").textContent =
      cards.length === 1 ? "عندك بطاقة واحدة مسجّلة" : "نختار لك من بطاقاتك (" + cards.length + ")";
    deck.replaceChildren.apply(deck, cards.map(CardFace.thumb));
  }

  async function loadPage() {
    show("loading");
    try {
      const cards = await Ui.loadMyCards();
      cardIds = cards.map(function (entry) { return entry.card.id; });
      renderDeck(cards);
    } catch (error) {
      states.error.querySelector(".state-text").textContent = error.message;
      show("error");
      return;
    }
    show(cardIds.length === 0 ? "no-cards" : "ready");
    renderSpendSummary();
  }

  document.getElementById("retry-button").addEventListener("click", loadPage);
  loadPage();
})();
