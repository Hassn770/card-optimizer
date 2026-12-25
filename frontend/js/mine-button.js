/*
  "Add it to my cards", wherever a card is shown. A page puts mineButton(card)
  in its markup, or a <span data-mine="12"></span> from the server; this file
  draws it, hears the taps and keeps every copy of it up to date.
*/

import { checkSign } from "./icons.js";
import { my, onChange, setCard } from "./store.js";
import { draw, html, say } from "./words.js";

const inside = (id) => (my.has(id)
  ? html`<span class="mine-yes">${checkSign} ${say("من بطاقاتك", "One of your cards")}</span>
      <button class="quiet" type="button">${say("إزالة", "Remove it")}</button>`
  : html`<button class="button" type="button">${say("أضف إلى بطاقاتي", "Add it to my cards")}</button>`);

export const mineButton = (card) => html`<span class="mine-button" data-mine="${card.id}">${inside(card.id)}</span>`;

function paint(place) {
  const wasHere = place.contains(document.activeElement);
  draw(place, inside(Number(place.dataset.mine)));
  if (wasHere) place.querySelector("button").focus();
}
const paintAll = () => document.querySelectorAll("[data-mine]").forEach(paint);

document.addEventListener("click", (event) => {
  const place = event.target.closest("button")?.closest("[data-mine]");
  if (!place) return;
  const id = Number(place.dataset.mine);
  setCard(id, !my.has(id));
});
onChange(paintAll);
paintAll();
