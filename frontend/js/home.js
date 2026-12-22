/*
  Home page: the calculator with the three best cards beside it, every card
  as a scrollable row, and the check of whether a card's fee is worth paying.
*/

(function () {
  const el = Ui.el;
  const loading = document.getElementById("state-loading");
  const errorBox = document.getElementById("state-error");
  const carousel = document.getElementById("carousel");
  const chips = document.querySelectorAll(".chip[data-filter]");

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

  function tile(entry) {
    const card = entry.card;
    const bank = entry.bank;
    const item = el("li", "offer-tile");
    const link = el("a", "offer-link");
    link.href = "/card.html?id=" + encodeURIComponent(card.id);

    link.appendChild(CardFace.face(card, bank.code, bank.name_ar));

    // The headline number, set large: the one thing people compare first.
    const rate = Number(card.best_rate_percent);
    const points = card.best_points_per_sar != null && !rate ? Number(card.best_points_per_sar) : null;
    const headline = el("div", "offer-rate");
    if (card.reward_type === "none") {
      headline.append(el("span", "offer-rate-label", "بدون كاش باك أو نقاط"));
    } else {
      headline.append(
        el("span", "offer-rate-upto", "حتى "),
        el("span", "offer-rate-num", points !== null ? String(Math.round(points * 100) / 100) : (rate ? rate + "%" : "0%")),
        el("span", "offer-rate-label", points !== null ? CardFace.unitOf(card) + " لكل ريال" : rewardWhere(card))
      );
    }
    link.appendChild(headline);

    link.appendChild(el("h3", "offer-name", card.name_ar));
    link.appendChild(el("p", "offer-bank", bank.name_ar + " · " + CardFace.typeLabel(card)));

    const free = !Number(card.annual_fee_sar);
    link.appendChild(el("span", "fee-pill" + (free ? " is-free" : ""), CardFace.feeText(card.annual_fee_sar)));

    item.appendChild(link);
    return item;
  }

  // Shop names come in English from the bank's terms; mixed with Arabic they
  // render out of order, so the few we show get their Arabic names.
  const SHOP_NAMES_AR = { Noon: "نون", Namshi: "نمشي" };
  function arabicShopNames(text) {
    return text.replace(/[A-Za-z]+/g, function (word) { return SHOP_NAMES_AR[word] || word; });
  }

  // "كاش باك على وقود", "نقاط على مشتريات دولية"
  function rewardWhere(card) {
    const kind = card.reward_type === "points" ? "قيمة نقاط" : "كاش باك";
    const where = card.best_rate_category_ar
      ? "على " + arabicShopNames(card.best_rate_category_ar)
      : "على كل المشتريات";
    return kind + " " + where;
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
    const bankCount = banks.filter(function (b) { return b.cards.length > 0; }).length;
    document.getElementById("cards-count").textContent =
      allCards.length + " بطاقة من " + bankCount + " بنكاً، مرتبة من أعلى نسبة معلنة. اضغط أي بطاقة لتشوف شروطها ومصادرها.";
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

  chips.forEach(function (chip) {
    chip.addEventListener("click", function () {
      chips.forEach(function (other) { other.setAttribute("aria-pressed", String(other === chip)); });
      render(chip.dataset.filter);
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
  function countTo(node, from, to) {
    if (calm.matches || from === to) { Ui.setText(node, Ui.money(to)); return; }
    const start = performance.now();
    function step(now) {
      if (!node.isConnected && now > start + 50) return; // replaced by a newer answer
      const part = Math.min((now - start) / 350, 1);
      const eased = 1 - Math.pow(1 - part, 3);
      Ui.setText(node, Ui.money(part < 1 ? Math.round(from + (to - from) * eased) : to));
      if (part < 1) requestAnimationFrame(step);
    }
    Ui.setText(node, Ui.money(from));
    requestAnimationFrame(step);
  }

  // ------------------------------------------------- hero calculator

  const calcRange = document.getElementById("calc-range");
  const calcAmount = document.getElementById("calc-amount");
  const calcMore = document.getElementById("calc-more");
  const calcChips = document.querySelectorAll(".chip[data-calc]");
  const stageBody = document.getElementById("stage-body");
  const stageStatus = document.getElementById("stage-status");
  let calcCategory = "groceries";
  let calcTimer = null;
  let calcNumber = 0; // ignore answers that arrive after a newer request
  let stageCard = null; // the card on the stage, and the number it shows
  let stageNet = 0;

  // The card on the stage: its picture, what it returns in a year, its name.
  function stageLink(result, entry) {
    const link = el("a", "stage-link");
    link.href = cardHref(result.card_id);
    const photo = el("div", "stage-photo" + (result.card_id !== stageCard ? " is-new" : ""));
    if (entry) {
      photo.appendChild(CardFace.face(entry.card, entry.bank.code, entry.bank.name_ar));
      const image = photo.querySelector("img");
      if (image) image.loading = "eager"; // it is the first thing on the page
    }
    const net = el("span", "stage-net");
    const target = Number(result.yearly_net_sar);
    countTo(net, stageNet, target);
    // Said once, not on every step of the count.
    stageStatus.textContent = result.card_name_ar + "، " + Ui.money(target) + " صافي في السنة";
    stageCard = result.card_id;
    stageNet = target;
    link.append(photo, net,
      el("span", "stage-caption", "صافي في السنة بعد الرسوم"),
      el("span", "stage-name", result.card_name_ar),
      el("span", "stage-bank", result.bank_name_ar));
    return link;
  }

  function showTop(top, entries) {
    const picks = el("ol", "picks");
    const buttons = top.map(function (result, index) {
      const item = el("li");
      const button = el("button", "pick");
      button.type = "button";
      button.setAttribute("aria-pressed", String(index === 0));
      button.append(CardFace.thumb(entries[index]), el("span", "pick-name", result.card_name_ar),
        el("span", "pick-net", Ui.money(result.yearly_net_sar)));
      button.addEventListener("click", function () {
        buttons.forEach(function (other) { other.setAttribute("aria-pressed", String(other === button)); });
        stageBody.firstElementChild.replaceWith(stageLink(result, entries[index]));
      });
      item.appendChild(button);
      picks.appendChild(item);
      return button;
    });
    stageBody.replaceChildren(stageLink(top[0], entries[0]), picks);
  }

  function showNone(message) {
    stageCard = null;
    stageNet = 0;
    stageStatus.textContent = message;
    stageBody.replaceChildren(el("p", "stage-none", message));
  }

  async function runCalc() {
    const amount = calcRange.value;
    calcMore.href = "/compare.html?category=" + calcCategory + "&monthly=" + amount;
    const number = ++calcNumber;
    stageBody.setAttribute("aria-busy", "true");
    try {
      const data = await compare(calcCategory, amount);
      const top = data.results.slice(0, 3).filter(function (r) { return Number(r.yearly_net_sar) > 0; });
      const entries = await Promise.all(top.map(function (r) { return entryOf(r.card_id); }));
      if (number !== calcNumber) return;
      if (top.length === 0) showNone("ولا بطاقة تربّحك هنا بعد رسومها ورسوم العملة.");
      else showTop(top, entries);
    } catch (error) {
      if (number !== calcNumber) return;
      showNone(error.message);
    }
    stageBody.removeAttribute("aria-busy");
  }

  calcRange.addEventListener("input", function () {
    paintRange(calcRange, calcAmount);
    stageBody.setAttribute("aria-busy", "true");
    clearTimeout(calcTimer);
    calcTimer = setTimeout(runCalc, 180);
  });
  calcChips.forEach(function (chip) {
    chip.addEventListener("click", function () {
      calcChips.forEach(function (other) { other.setAttribute("aria-pressed", String(other === chip)); });
      calcCategory = chip.dataset.calc;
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
  const feeResult = document.getElementById("fee-result");
  const feeAnswer = document.getElementById("fee-answer");
  let feeTimer = null;
  let feeNumber = 0;

  // The answer keeps its elements between amounts, so the bars can move.
  const fee = {
    head: el("div", "fee-head"),
    picture: el("span", "thumb"),
    verdict: el("p", "fee-verdict"),
    link: el("a", "fee-card-link", "شروط البطاقة ومصادرها"),
    back: bar("ترجّع لك في السنة", ""),
    cost: bar("رسومها السنوية", " is-fee"),
  };
  (function () {
    const words = el("div");
    words.append(fee.verdict, fee.link);
    fee.head.append(fee.picture, words);
    const bars = el("div", "bars");
    bars.append(fee.back.box, fee.cost.box);
    feeAnswer.append(fee.head, bars,
      el("p", "fee-note", "نحسب الكاش باك والنقاط فقط. مزاياها الأخرى مثل صالات المطارات والتأمين مو داخلة في الرقم."));
  })();

  function bar(label, kind) {
    const box = el("div");
    const value = el("span", "bar-value");
    const fill = el("div", "bar-fill" + kind);
    const line = el("div", "bar-label");
    const track = el("div", "bar-track");
    line.append(el("span", "", label), value);
    track.appendChild(fill);
    box.append(line, track);
    return { box: box, value: value, fill: fill };
  }

  function paintBar(part, amount, scale) {
    Ui.setText(part.value, Ui.money(amount));
    part.fill.style.width = Math.max(0, Math.min(100, (amount / scale) * 100)) + "%";
  }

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
      const option = el("option");
      option.textContent = entry.card.name_ar;
      option.value = entry.card.id;
      groups[name].appendChild(option);
    });
    feeCard.replaceChildren.apply(feeCard, Object.keys(groups).map(function (name) { return groups[name]; }));
  }

  async function runFee() {
    const number = ++feeNumber;
    const cardId = feeCard.value;
    feeAnswer.setAttribute("aria-busy", "true");
    try {
      const data = await compare(feeCategory.value, feeRange.value);
      const entry = await entryOf(Number(cardId));
      if (number !== feeNumber) return;
      const result = resultOf(data, cardId);
      const cost = Number(result.annual_fee_sar);
      const back = Number(result.monthly_return_sar) * 12;
      const net = Number(result.yearly_net_sar);
      if (fee.link.dataset.card !== cardId) {
        fee.link.dataset.card = cardId;
        fee.link.href = cardHref(cardId);
        const picture = CardFace.thumb(entry);
        picture.classList.add("is-new");
        fee.picture.replaceWith(picture);
        fee.picture = picture;
      }
      Ui.setText(fee.verdict, net > 0 ? "تستاهل، تكسب " + Ui.money(net) + " في السنة"
        : net < 0 ? "تخسّرك " + Ui.money(-net) + " في السنة" : "تغطي رسومها بالضبط");
      fee.verdict.classList.toggle("is-loss", net < 0);
      const scale = Math.max(cost * 1.5, back);
      paintBar(fee.back, back, scale);
      paintBar(fee.cost, cost, scale);
    } catch (error) {
      if (number !== feeNumber) return;
      fee.verdict.textContent = error.message;
    }
    feeAnswer.removeAttribute("aria-busy");
  }

  function changeFee(delay) {
    feeResult.textContent = "";
    paintRange(feeRange, feeAmount);
    feeAnswer.setAttribute("aria-busy", "true");
    clearTimeout(feeTimer);
    feeTimer = setTimeout(runFee, delay);
  }

  // The smallest amount on the slider that pays the fee back. A bigger spend
  // never returns less, so halving the range finds it in six steps.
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

  feeRange.addEventListener("input", function () { changeFee(180); });
  feeCard.addEventListener("change", function () { changeFee(0); });
  feeCategory.addEventListener("change", function () { changeFee(0); });
  feeFind.addEventListener("click", async function () {
    const asked = feeCard.value + feeCategory.value;
    feeFind.disabled = true;
    try {
      const amount = await findBreakEven();
      if (asked !== feeCard.value + feeCategory.value) return; // the question changed meanwhile
      feeRange.value = amount === null ? feeRange.max : amount;
      changeFee(0);
      Ui.setText(feeResult, amount === null
        ? "حتى لو صرفت " + Ui.money(feeRange.max) + " بالشهر هنا، ما تغطي رسومها."
        : "تغطي رسومها من " + Ui.money(amount) + " بالشهر تقريباً.");
    } catch (error) {
      feeResult.textContent = error.message;
    } finally {
      feeFind.disabled = false;
    }
  });

  // Opens on the card that loses the most at this amount: the clearest example.
  async function startFee() {
    try {
      const data = await compare(feeCategory.value, feeRange.value);
      await banksLoading;
      fillFeeCards();
      const worst = data.results
        .filter(function (r) { return Number(r.monthly_return_sar) > 0; })
        .sort(function (a, b) { return Number(a.yearly_net_sar) - Number(b.yearly_net_sar); })
        .find(function (r) { return feeCard.querySelector('option[value="' + r.card_id + '"]'); });
      if (!worst) return;
      feeCard.value = worst.card_id;
      document.getElementById("fee-section").hidden = false;
      changeFee(0);
    } catch (error) {
      // the section stays hidden without its numbers
    }
  }
  startFee();
})();
