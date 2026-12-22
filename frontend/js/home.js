/*
  Home page: the three best cards on their stacks of coins, the check of
  whether a card's fee is worth paying, and every card in a scrollable row.
*/

(function () {
  const el = Ui.el;
  const loading = document.getElementById("state-loading");
  const errorBox = document.getElementById("state-error");
  const carousel = document.getElementById("carousel");
  const tabs = document.querySelectorAll(".tab");

  let allCards = []; // [{ card, bank }]

  // The compare answers name a card by id; its picture comes from this list.
  // Without the list the numbers still show, only the pictures are missing.
  let banksLoading = Api.getBanks();
  async function entryOf(cardId) {
    try { await banksLoading; } catch (error) { return undefined; }
    return allCards.find(function (entry) { return entry.card.id === cardId; });
  }

  function show(name) {
    loading.hidden = name !== "loading";
    errorBox.hidden = name !== "error";
    carousel.hidden = name !== "ready";
  }

  // "أعلى نسبة على وقود", "أعلى قيمة نقاط على كل المشتريات"
  function rateText(card) {
    if (card.reward_type === "none") return "بدون كاش باك أو نقاط";
    if (CardFace.isUnvalued(card)) return CardFace.unitOf(card) + " لكل ريال";
    const where = card.best_rate_category_ar ? arabicShopNames(card.best_rate_category_ar) : "كل المشتريات";
    return (card.reward_type === "points" ? "أعلى قيمة نقاط على " : "أعلى نسبة على ") + where;
  }

  // The number set large: the one thing people compare first.
  function rateNumber(card) {
    if (card.reward_type === "none") return "";
    if (CardFace.isUnvalued(card)) return String(Math.round(card.best_points_per_sar * 100) / 100);
    return Number(card.best_rate_percent) + "%";
  }

  function tile(entry) {
    const card = entry.card;
    const item = el("li", "offer-tile");
    const link = el("a", "offer-link");
    link.href = cardHref(card.id);
    const picture = el("span", "offer-picture");
    picture.appendChild(CardFace.face(card, entry.bank.code, entry.bank.name_ar));
    const fee = Number(card.annual_fee_sar);
    link.append(picture,
      el("p", "offer-rate", rateNumber(card)),
      el("p", "offer-text", rateText(card)),
      el("h3", "offer-name", card.name_ar),
      el("p", "offer-text", entry.bank.name_ar + " · " + (fee ? "رسومها " + Ui.money(fee) : "بدون رسوم")));
    item.appendChild(link);
    return item;
  }

  // Shop names come in English from the bank's terms; mixed with Arabic they
  // render out of order, so the few we show get their Arabic names.
  const SHOP_NAMES_AR = { Noon: "نون", Namshi: "نمشي" };
  function arabicShopNames(text) {
    return text.replace(/[A-Za-z]+/g, function (word) { return SHOP_NAMES_AR[word] || word; });
  }

  function render(filter) {
    const list = allCards.filter(function (entry) { return CardFace.matches(filter, entry.card); });
    carousel.replaceChildren.apply(carousel, list.map(tile));
    carousel.scrollTo({ left: 0 });
  }

  // Best headline rate first, so the row opens with the strongest offers.
  function sortCards(banks) {
    const list = [];
    banks.forEach(function (bank) {
      bank.cards.forEach(function (card) { list.push({ card: card, bank: bank }); });
    });
    list.sort(function (a, b) {
      return Number(b.card.best_rate_percent) - Number(a.card.best_rate_percent) ||
        Number(a.card.annual_fee_sar) - Number(b.card.annual_fee_sar);
    });
    return list;
  }

  function showCards(banks) {
    allCards = sortCards(banks);
    render("all");
  }

  async function load() {
    show("loading");
    try {
      await banksLoading;
      show("ready");
    } catch (error) {
      show("error");
    }
  }

  // The list is filled as part of the request itself, so whoever waits for
  // the request finds the cards ready.
  function track(request) {
    banksLoading = request.then(showCards);
    banksLoading.catch(function () {}); // load() shows the error
  }
  track(banksLoading);

  tabs.forEach(function (tab) {
    tab.addEventListener("click", function () {
      tabs.forEach(function (other) { other.setAttribute("aria-pressed", String(other === tab)); });
      render(tab.dataset.filter);
    });
  });

  // One "page" of tiles per press. In RTL the row scrolls toward negative
  // left values, so "next" moves left.
  function scrollPage(direction) {
    carousel.scrollBy({ left: direction * carousel.clientWidth * 0.9, behavior: "smooth" });
  }
  document.getElementById("carousel-prev").addEventListener("click", function () { scrollPage(1); });
  document.getElementById("carousel-next").addEventListener("click", function () { scrollPage(-1); });
  document.getElementById("retry-button").addEventListener("click", function () {
    track(Api.getBanks());
    load();
  });

  load();

  // ------------------------------------------- shared by both calculators

  function cardHref(cardId) {
    return "/card.html?id=" + encodeURIComponent(cardId);
  }

  // Each answer covers every card, so it is worth keeping: moving the slider
  // back, or choosing another card, then needs no new request.
  const answers = {};
  function compare(category, amount) {
    const key = category + "/" + amount;
    if (!answers[key]) {
      answers[key] = Api.compare(category, amount);
      answers[key].catch(function () { delete answers[key]; });
    }
    return answers[key];
  }

  function paintRange(range, output) {
    output.textContent = Number(range.value).toLocaleString("en-US");
    range.style.setProperty("--fill", ((range.value - range.min) / (range.max - range.min)) * 100 + "%");
  }

  // Count from the old number to the new one, so a change can be seen.
  const calm = window.matchMedia("(prefers-reduced-motion: reduce)");
  function countTo(place, target) {
    const from = place.shown;
    place.shown = target;
    if (calm.matches || from === target) { Ui.setText(place.net, Ui.money(target)); return; }
    const start = performance.now();
    function step(now) {
      if (place.shown !== target) return; // a newer number took over
      const part = Math.min((now - start) / 350, 1);
      const eased = 1 - Math.pow(1 - part, 3);
      Ui.setText(place.net, Ui.money(Math.round(from + (target - from) * eased)));
      if (part < 1) requestAnimationFrame(step);
    }
    requestAnimationFrame(step);
  }

  // Coins are worth more as amounts grow, so a pile stays countable.
  const COIN_VALUES = [10, 25, 50, 100, 150, 200, 250, 500, 1000];
  function coinFor(amount, most) {
    return COIN_VALUES.find(function (value) { return amount / value <= most; }) || 1000;
  }

  // Yearly figures are estimates, so the big ones are shown without halalas.
  function riyals(value) {
    return Ui.money(Math.round(value));
  }

  // ------------------------------------------------- the three best cards

  const calcRange = document.getElementById("calc-range");
  const calcAmount = document.getElementById("calc-amount");
  const calcMore = document.getElementById("calc-more");
  const kinds = document.querySelectorAll(".kind");
  const podium = document.getElementById("podium");
  const podiumNone = document.getElementById("podium-none");
  const podiumStatus = document.getElementById("podium-status");
  const coinValue = document.getElementById("coin-value");
  const MOST_COINS = 15; // the tallest stack that fits under the numbers
  let calcCategory = "groceries";
  let calcTimer = null;
  let calcNumber = 0; // ignore answers that arrive after a newer request
  let stackKey = "";  // what the coins on the page stand for

  // The three places stay on the page, so coins are added and taken away.
  const places = [0, 1, 2].map(function () {
    const place = { item: el("li"), link: el("a"), net: el("span", "podium-net"), card: el("span", "podium-card"),
      stack: el("span", "stack"), name: el("span", "podium-name"), cardId: null, shown: 0 };
    place.stack.setAttribute("aria-hidden", "true");
    place.item.hidden = true;
    place.link.append(place.net, place.card, place.stack, place.name);
    place.item.appendChild(place.link);
    podium.appendChild(place.item);
    return place;
  });

  function setStack(stack, count) {
    while (stack.children.length > count) stack.lastChild.remove();
    for (let order = 0; stack.children.length < count; order++) {
      const coin = el("span");
      coin.style.animationDelay = order * 28 + "ms"; // they land one after another
      stack.appendChild(coin);
    }
  }

  function fillPlace(place, result, entry, value) {
    const net = Number(result.yearly_net_sar);
    const cost = Number(result.annual_fee_sar);
    place.link.href = cardHref(result.card_id);
    countTo(place, Math.round(net));
    if (place.cardId !== result.card_id) {
      place.cardId = result.card_id;
      place.card.replaceChildren();
      if (entry) {
        place.card.appendChild(CardFace.face(entry.card, entry.bank.code, entry.bank.name_ar));
        const image = place.card.querySelector("img");
        if (image) image.loading = "eager"; // it is the first thing on the page
      }
    }
    const sums = el("span", "podium-sums");
    sums.append(el("span", "", "ترجّع " + whole(net + cost)), " ",
      el("span", "", cost ? "ورسومها " + whole(cost) : "وبدون رسوم"));
    place.name.replaceChildren(shortName(result.card_name_ar), sums);
    setStack(place.stack, Math.max(1, Math.round(net / value)));
  }

  function whole(value) {
    return Math.round(value).toLocaleString("en-US");
  }

  // Under a card there is room for its name, not for what every name repeats.
  function shortName(name) {
    return name.replace(/ ?(الائتمانية|للاسترداد النقدي|الاسترداد النقدي)/g, "").trim();
  }

  function showNone(message) {
    places.forEach(function (place) { place.item.hidden = true; });
    podiumNone.hidden = false;
    podiumNone.textContent = message;
    podiumStatus.textContent = message;
  }

  function showTop(top, entries) {
    const value = coinFor(Number(top[0].yearly_net_sar), MOST_COINS);
    // Another kind of spending or another coin: build the stacks from the ground.
    if (stackKey !== calcCategory + value) {
      stackKey = calcCategory + value;
      places.forEach(function (place) { place.stack.replaceChildren(); });
    }
    podiumNone.hidden = true;
    Ui.setText(coinValue, "القطعة الواحدة " + Ui.money(value));
    places.forEach(function (place, index) {
      place.item.hidden = !top[index];
      if (top[index]) fillPlace(place, top[index], entries[index], value);
    });
    podiumStatus.textContent = "الأفضل " + top[0].card_name_ar + "، " + riyals(top[0].yearly_net_sar) + " صافي في السنة";
  }

  async function runCalc() {
    const amount = calcRange.value;
    calcMore.href = "/compare.html?category=" + calcCategory + "&monthly=" + amount;
    const number = ++calcNumber;
    podium.setAttribute("aria-busy", "true");
    try {
      const data = await compare(calcCategory, amount);
      const top = data.results.slice(0, 3).filter(function (r) { return Number(r.yearly_net_sar) > 0; });
      const entries = await Promise.all(top.map(function (r) { return entryOf(r.card_id); }));
      if (number !== calcNumber) return;
      if (top.length === 0) showNone("ولا بطاقة تربّحك هنا بعد رسومها.");
      else showTop(top, entries);
    } catch (error) {
      if (number !== calcNumber) return;
      showNone(error.message);
    }
    podium.removeAttribute("aria-busy");
  }

  calcRange.addEventListener("input", function () {
    paintRange(calcRange, calcAmount);
    clearTimeout(calcTimer);
    calcTimer = setTimeout(runCalc, 90);
  });
  kinds.forEach(function (kind) {
    kind.addEventListener("click", function () {
      kinds.forEach(function (other) { other.setAttribute("aria-pressed", String(other === kind)); });
      calcCategory = kind.dataset.kind;
      clearTimeout(calcTimer);
      runCalc();
    });
  });
  paintRange(calcRange, calcAmount);
  runCalc();

  // ------------------------------------------------- is the fee worth it?

  const feeCard = document.getElementById("fee-card");
  const feeCategory = document.getElementById("fee-category");
  const feeRange = document.getElementById("fee-range");
  const feeAmount = document.getElementById("fee-amount");
  const feeFind = document.getElementById("fee-find");
  const feeAnswer = document.getElementById("fee-answer");
  const feeVerdict = document.getElementById("fee-verdict");
  const feeCoins = document.getElementById("fee-coins");
  const feeKey = document.getElementById("fee-key");
  let feeTimer = null;
  let feeNumber = 0;

  function resultOf(data, cardId) {
    return data.results.find(function (r) { return String(r.card_id) === String(cardId); });
  }

  // Only cards with a fee, and only if their return can be counted in riyals:
  // a miles card with no published value would look like it returns nothing.
  function fillFeeCards() {
    const groups = {};
    allCards.forEach(function (entry) {
      if (!Number(entry.card.annual_fee_sar) || CardFace.isUnvalued(entry.card) || entry.card.reward_type === "none") return;
      const name = entry.bank.name_ar;
      if (!groups[name]) {
        groups[name] = el("optgroup");
        groups[name].label = name;
      }
      const option = el("option", "", entry.card.name_ar);
      option.value = entry.card.id;
      groups[name].appendChild(option);
    });
    feeCard.replaceChildren.apply(feeCard, Object.keys(groups).map(function (name) { return groups[name]; }));
  }

  function verdict(back, cost) {
    if (!back) return "ما ترجّع لك شي هنا، ورسومها " + riyals(cost);
    if (back > cost) return "تكسب " + riyals(back - cost) + " في السنة بعد الرسوم";
    if (back < cost) return "تخسر " + riyals(cost - back) + " في السنة بعد الرسوم";
    return "ترجّع لك قد رسومها بالضبط";
  }

  // The coins stay on the page between answers, so each one can change colour.
  function showCoins(back, cost, value) {
    const returned = Math.round(back / value);
    const taken = Math.round(cost / value);
    const count = Math.max(returned, taken);
    while (feeCoins.children.length > count) feeCoins.lastChild.remove();
    while (feeCoins.children.length < count) feeCoins.appendChild(el("span", "coin", "\u20c1"));
    Array.from(feeCoins.children).forEach(function (coin, index) {
      coin.className = "coin" + (index >= returned ? " is-owed" : index < taken ? " is-taken" : "");
    });
  }

  function showKey(back, cost, value) {
    const lines = [
      ["", "يبقى لك ", back - cost],
      [" is-taken", "راح للرسوم ", Math.min(back, cost)],
      [" is-owed", "تدفعه من جيبك ", cost - back],
    ].filter(function (line) { return line[2] > 0; }).map(function (line) {
      const box = el("span");
      box.append(el("span", "coin is-key" + line[0]), el("span", "", line[1] + riyals(line[2])));
      return box;
    });
    const coin = el("span");
    coin.appendChild(el("span", "", "القطعة الواحدة " + Ui.money(value)));
    lines.push(coin);
    feeKey.replaceChildren.apply(feeKey, lines);
  }

  // message: shown instead of the usual verdict, as the answer to the button.
  async function runFee(message) {
    const number = ++feeNumber;
    const cardId = feeCard.value;
    feeAnswer.setAttribute("aria-busy", "true");
    try {
      const result = resultOf(await compare(feeCategory.value, feeRange.value), cardId);
      if (number !== feeNumber) return;
      const cost = Number(result.annual_fee_sar);
      const back = Number(result.yearly_net_sar) + cost;
      const value = coinFor(Math.max(back, cost), 20);
      Ui.setText(feeVerdict, message || verdict(back, cost));
      showCoins(back, cost, value);
      showKey(back, cost, value);
    } catch (error) {
      if (number !== feeNumber) return;
      feeVerdict.textContent = error.message;
    }
    feeAnswer.removeAttribute("aria-busy");
  }

  function changeFee(delay) {
    paintRange(feeRange, feeAmount);
    clearTimeout(feeTimer);
    feeTimer = setTimeout(runFee, delay);
  }

  // The smallest amount on the slider that pays the fee back. A bigger spend
  // never returns less, so halving the range finds it in a few steps.
  async function findBreakEven() {
    const cardId = feeCard.value;
    const category = feeCategory.value;
    const step = Number(feeRange.step);
    async function pays(steps) {
      return Number(resultOf(await compare(category, steps * step), cardId).yearly_net_sar) >= 0;
    }
    let low = Number(feeRange.min) / step;
    let high = Number(feeRange.max) / step;
    if (!(await pays(high))) return null;
    while (low < high) {
      const middle = Math.floor((low + high) / 2);
      if (await pays(middle)) high = middle; else low = middle + 1;
    }
    return low * step;
  }

  feeRange.addEventListener("input", function () { changeFee(90); });
  feeCard.addEventListener("change", function () { changeFee(0); });
  feeCategory.addEventListener("change", function () { changeFee(0); });
  feeFind.addEventListener("click", async function () {
    const asked = feeCard.value + "/" + feeCategory.value;
    feeFind.disabled = true;
    try {
      const amount = await findBreakEven();
      if (asked !== feeCard.value + "/" + feeCategory.value) return; // the question changed meanwhile
      clearTimeout(feeTimer);
      feeRange.value = amount === null ? feeRange.max : amount;
      paintRange(feeRange, feeAmount);
      await runFee(amount === null
        ? "حتى لو صرفت " + Ui.money(feeRange.max) + " شهرياً، ما تغطي رسومها"
        : "اصرف " + Ui.money(amount) + " شهرياً وتغطي رسومها");
    } catch (error) {
      feeVerdict.textContent = error.message;
    } finally {
      feeFind.disabled = false;
    }
  });

  // Opens on the dearest card that still pays for itself: both kinds of coin
  // show, the fee's and the user's.
  async function startFee() {
    paintRange(feeRange, feeAmount);
    try {
      const data = await compare(feeCategory.value, feeRange.value);
      await banksLoading;
      fillFeeCards();
      const start = data.results
        .filter(function (r) { return Number(r.yearly_net_sar) > 0; })
        .sort(function (a, b) { return Number(b.annual_fee_sar) - Number(a.annual_fee_sar); })
        .find(function (r) { return feeCard.querySelector('option[value="' + r.card_id + '"]'); });
      if (start) feeCard.value = start.card_id;
      runFee();
    } catch (error) {
      document.getElementById("fee-section").hidden = true; // no numbers, no section
    }
  }
  startFee();
})();
