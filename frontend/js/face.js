/*
  A card's picture. The pictures are the banks' own; a card without one gets a
  plain face with its name. A few cards are printed upright (card.upright): in
  the wallet they lie on their side, elsewhere they stand.
*/

import { at, html } from "./words.js";

const file = (card, isSmall) =>
  // The drawings of one bank are vectors: they need no small copy.
  "/img/cards/" + (isSmall && !card.image.endsWith(".svg") ? "small/" : "") + card.image;

export function face(card, bankName, { small = false, lazy = false } = {}) {
  if (!card.image) return html`<span class="plain"><b>${bankName}</b><span>${card.name[at]}</span></span>`;
  return html`<img alt="" draggable="false" decoding="async" width="640" height="404"
    class="${card.upright ? "upright" : "wide"}" ${lazy ? html`loading="lazy"` : ""} src="${file(card, small)}">`;
}

export const picture = (card, bankName, options) =>
  html`<span class="picture">${face(card, bankName, { small: true, ...options })}</span>`;
