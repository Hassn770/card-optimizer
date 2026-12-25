/*
  One card's page: what the card would bring this person in a year. The card's
  own facts are already in the page (templates/card.html).
*/

import "./mine-button.js";
import { loadCatalog } from "./data.js";
import { choiceNote, inWhole, limitNote } from "./explain.js";
import { my, onChange, USUAL_MONTH } from "./store.js";
import { cardLink, at, draw, html, link, number, sar, say } from "./words.js";

const place = document.getElementById("year");
const id = Number(document.querySelector("[data-card]").dataset.card);

function drawYear(catalog) {
  const card = catalog.byId.get(id), month = my.month ?? USUAL_MONTH;
  const results = catalog.engine.rank(catalog.cards, month, my.limit);
  const total = Object.values(month).reduce((sum, amount) => sum + amount, 0);
  const best = results[0], rank = results.findIndex((result) => result.card.id === id) + 1;
  const change = html`<a href="${link("/compare")}">${say("غيّر المبالغ وقارن", "Change the amounts and compare")}</a>`;

  if (!card || !results.length) return draw(place, "");
  if (!rank) {
    return draw(place, html`<p>${say("هذه البطاقة لا ترجع لك شيئاً. إذا صرفت", "This card pays nothing back. If you spend")} ${sar(total)} ${say("في الشهر، فأفضل بطاقة هي", "a month, the best card is")} <a href="${cardLink(best.card)}">${best.card.name[at]}</a>${say("، والصافي لك منها", ", which leaves you")} ${sar(inWhole(best).net)} ${say("في السنة.", "a year.")}</p><p class="fine">${change}</p>`);
  }
  const result = results[rank - 1], { back, fee, net } = inWhole(result);
  const notes = [choiceNote(catalog, result.month.chosen), result.month.overLimit && limitNote(card, my.limit, result.month)];
  return draw(place, html`<p>${say("في السنة، إذا صرفت", "In a year, if you spend")} ${sar(total)} ${say("في الشهر:", "a month:")}</p>
    <dl class="sum"><div><dt>${say("يرجع لك", "Pays back")}</dt><dd>${sar(back)}</dd></div>
      <div><dt>${say("الرسوم السنوية", "Yearly fee")}</dt><dd>${fee === null ? say("غير منشورة", "not published") : fee ? sar(-fee) : say("بدون رسوم", "none")}</dd></div>
      <div class="net"><dt>${say("الصافي لك", "You keep")}</dt><dd class="${net < 0 ? "loss" : ""}">${sar(net)}</dd></div></dl>
    ${notes.filter(Boolean).map((note) => html`<p class="fine">${note}</p>`)}
    <p class="fine">${fee === null
      ? say("لا ندخلها في الترتيب لأن رسومها السنوية غير منشورة.", "Not ranked, because its yearly fee is not published.")
      : say(`ترتيبها ${number(rank)} من ${number(results.length)} بطاقة حسب هذا الصرف.`, `Number ${number(rank)} of ${number(results.length)} cards for this spending.`)} ${change}</p>`);
}

loadCatalog().then((catalog) => {
  drawYear(catalog);
  onChange(() => drawYear(catalog));
}).catch(() => { place.hidden = true; }); // the rest of the page stands without it
