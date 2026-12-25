/*
  The drawings: one for each kind of spending, and a few signs for buttons.
  Their colours are tokens in style.css, so they follow dark mode.
*/

import { html } from "./words.js";

const NAVY = "var(--i-navy)", STEEL = "var(--i-steel)", LIGHT = "var(--i-light)", PALE = "var(--i-pale)";
const CUT = "var(--i-cut)";
const GOLD = "var(--gold)", GOLD_LOW = "var(--gold-lo)", GOLD_HIGH = "var(--gold-hi)";

// The coin that sits behind a drawing.
const DISC = html`<circle class="k-coin" cx="42" cy="42" r="25" fill="var(--i-coin)"/>`;

const KINDS = {
  groceries: html`${DISC}<g class="k-goods"><rect x="38" y="13" width="11" height="22" rx="2" fill="${STEEL}"/><circle cx="28.5" cy="26" r="7.5" fill="${STEEL}"/><path d="M28.5 19v-4" stroke="${NAVY}" stroke-width="3" stroke-linecap="round"/></g><path d="M18 34a18 18 0 0 1 36 0" fill="none" stroke="${NAVY}" stroke-width="5"/><rect x="7" y="31" width="58" height="10" rx="4" fill="${NAVY}"/><path d="M12 39h48l-4 21a5 5 0 0 1-5 4H21a5 5 0 0 1-5-4z" fill="${NAVY}"/><path d="M27 47v9M36 47v9M45 47v9" stroke="${CUT}" stroke-width="3" stroke-linecap="round"/>`,
  dining: html`${DISC}<g class="k-knife"><path d="M45 7c8 3 11 14 11 28a2 2 0 0 1-2 2h-3v24a3.5 3.5 0 0 1-7 0V8a1 1 0 0 1 1-1z" fill="${NAVY}"/></g><g class="k-fork"><path d="M17 9v13a9 9 0 0 0 18 0V9M26 9v51" fill="none" stroke="${NAVY}" stroke-width="5" stroke-linecap="round"/><path d="M26 34v27" stroke="${NAVY}" stroke-width="7" stroke-linecap="round"/></g>`,
  fuel: html`${DISC}<rect x="12" y="8" width="33" height="54" rx="5" fill="${NAVY}"/><rect x="7" y="58" width="43" height="7" rx="2" fill="${NAVY}"/><rect x="18" y="14" width="21" height="15" rx="2" fill="${CUT}"/><rect class="k-level" x="18" y="14" width="21" height="15" rx="2" fill="${STEEL}"/><path class="k-drop" d="M28.5 36c4.5 5.5 6 7.5 6 10.5a6 6 0 0 1-12 0c0-3 1.5-5 6-10.5z" fill="${CUT}"/><path d="M45 38h3a4 4 0 0 1 4 4v9a5.5 5.5 0 0 0 11 0V27l-9-11" fill="none" stroke="${NAVY}" stroke-width="4.5" stroke-linecap="round" stroke-linejoin="round"/><rect x="58" y="24" width="8" height="12" rx="2.5" fill="${NAVY}"/>`,
  online_shopping: html`${DISC}<g class="k-inside"><rect x="24" y="8" width="24" height="26" rx="4" fill="${STEEL}"/><path d="M36 9v24M25 20h22" stroke="${CUT}" stroke-width="3"/></g><path class="k-flap-left" d="M12 29l6-13h16v13z" fill="${NAVY}"/><path class="k-flap-right" d="M60 29l-6-13H38v13z" fill="${NAVY}"/><path d="M12 31h48v28a4 4 0 0 1-4 4H16a4 4 0 0 1-4-4z" fill="${NAVY}"/><path d="M32 31h8v13l-4-3-4 3z" fill="${CUT}"/>`,
  travel: html`${DISC}<path class="k-wind" d="M8 60h15M15 67h17" stroke="${STEEL}" stroke-width="4" stroke-linecap="round"/><g class="k-plane"><g transform="rotate(-24 36 36)" fill="${NAVY}"><path d="M9 29h43c9 0 15 3 15 7s-6 6-15 6H15c-5 0-8-4-9-9l-4-16h7l8 12z"/><path d="M29 40h15L30 63h-8zM30 27h12L30 13h-7z"/></g></g>`,
  food_delivery: html`<path d="M10 28h40v26H10z" fill="${GOLD}"/><path d="M10 28h40v8H10z" fill="${GOLD_LOW}"/><path d="M50 36h9l7 11v11H50z" fill="${STEEL}"/><circle cx="22" cy="58" r="8" fill="${NAVY}"/><circle cx="55" cy="58" r="8" fill="${NAVY}"/><path d="M22 12v10M30 8v14M38 12v10" stroke="${LIGHT}" stroke-width="4" stroke-linecap="round"/>`,
  pharmacy: html`<rect x="12" y="24" width="48" height="42" rx="7" fill="${STEEL}"/><rect x="22" y="8" width="28" height="14" rx="4" fill="${NAVY}"/><path d="M36 33v24M24 45h24" stroke="${PALE}" stroke-width="8" stroke-linecap="round"/>`,
  fashion: html`<path d="M25 8c2 9 20 9 22 0l20 9-7 17-9-4v36H21V30l-9 4-7-17z" fill="${STEEL}"/><path d="M21 44h30v9H21z" fill="${GOLD}"/>`,
  telecom: html`<rect x="18" y="4" width="36" height="64" rx="8" fill="${NAVY}"/><rect x="23" y="12" width="26" height="42" rx="3" fill="${LIGHT}"/><circle cx="36" cy="61" r="3" fill="${GOLD}"/>`,
  education: html`<path d="M3 27l33-14 33 14-33 14z" fill="${NAVY}"/><path d="M17 36v16c8 8 30 8 38 0V36l-19 8z" fill="${STEEL}"/><path d="M64 29v20" stroke="${GOLD}" stroke-width="5" stroke-linecap="round"/>`,
  international: html`<circle cx="36" cy="36" r="29" fill="${STEEL}"/><path d="M7 36h58M36 7c-16 16-16 42 0 58M36 7c16 16 16 42 0 58" stroke="${PALE}" stroke-width="4" fill="none"/><circle cx="54" cy="54" r="11" fill="${GOLD}"/>`,
  electronics: html`<rect x="10" y="12" width="52" height="36" rx="5" fill="${NAVY}"/><rect x="16" y="18" width="40" height="24" rx="2" fill="${LIGHT}"/><path d="M3 54h66l-5 9H8z" fill="${STEEL}"/>`,
  ride_hailing: html`<path d="M10 40l7-17a6 6 0 0 1 6-4h26a6 6 0 0 1 6 4l7 17v18H10z" fill="${STEEL}"/><path d="M20 38l5-12h22l5 12z" fill="${PALE}"/><circle cx="22" cy="58" r="7" fill="${NAVY}"/><circle cx="50" cy="58" r="7" fill="${NAVY}"/><rect x="29" y="10" width="14" height="8" rx="2" fill="${GOLD}"/>`,
  entertainment: html`<path d="M6 22h60v12a6 6 0 0 0 0 12v12H6V46a6 6 0 0 0 0-12z" fill="${STEEL}"/><path d="M46 24v32" stroke="${PALE}" stroke-width="4" stroke-dasharray="5 5"/><path d="M26 29l3.2 7 7.6.8-5.7 5.1 1.6 7.5L26 45.6l-6.7 3.8 1.6-7.5-5.7-5.1 7.6-.8z" fill="${GOLD}"/>`,
  cars: html`<path d="M8 40l8-15a7 7 0 0 1 6-4h28a7 7 0 0 1 6 4l8 15v16H8z" fill="${STEEL}"/><path d="M19 38l6-10h22l6 10z" fill="${PALE}"/><rect x="11" y="52" width="12" height="13" rx="4" fill="${NAVY}"/><rect x="49" y="52" width="12" height="13" rx="4" fill="${NAVY}"/><circle cx="18" cy="46" r="3.5" fill="${GOLD}"/><circle cx="54" cy="46" r="3.5" fill="${GOLD}"/>`,
  gaming: html`<path d="M22 22h28a18 18 0 0 1 17 14l3 14a9 9 0 0 1-16 7l-6-8H24l-6 8a9 9 0 0 1-16-7l3-14a18 18 0 0 1 17-14z" fill="${STEEL}"/><path d="M23 29v14M16 36h14" stroke="${PALE}" stroke-width="5" stroke-linecap="round"/><circle cx="47" cy="40" r="4" fill="${GOLD}"/><circle cx="55" cy="32" r="4" fill="${GOLD}"/>`,
  public_transport: html`<rect x="13" y="6" width="46" height="52" rx="9" fill="${STEEL}"/><rect x="19" y="15" width="34" height="18" rx="3" fill="${PALE}"/><circle cx="23" cy="46" r="4" fill="${GOLD}"/><circle cx="49" cy="46" r="4" fill="${GOLD}"/><path d="M20 58l-6 9M52 58l6 9" stroke="${NAVY}" stroke-width="5" stroke-linecap="round"/>`,
  real_estate: html`<path d="M12 32v30a4 4 0 0 0 4 4h40a4 4 0 0 0 4-4V32L36 11z" fill="${STEEL}"/><path d="M5 36L36 8l31 28" fill="none" stroke="${NAVY}" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/><rect x="28" y="42" width="16" height="24" rx="3" fill="${GOLD}"/>`,
  other: html`${DISC}<g fill="${NAVY}"><circle class="k-to-right" cx="21" cy="21" r="11"/><rect class="k-to-bottom" x="41" y="11" width="21" height="21" rx="2"/><path class="k-to-left" d="M41 60v-8a10.5 10.5 0 0 1 21 0v8a2 2 0 0 1-2 2H43a2 2 0 0 1-2-2z"/><path class="k-to-top" d="M19.3 42a2 2 0 0 1 3.4 0l9.3 17a2 2 0 0 1-1.7 3H11.7a2 2 0 0 1-1.7-3z"/></g>`,
};

export const kindIcon = (kind) =>
  html`<svg class="kind-icon" viewBox="0 0 72 72" aria-hidden="true">${KINDS[kind] ?? KINDS.other}</svg>`;

const sign = (path) => html`<svg class="sign" viewBox="0 0 24 24" aria-hidden="true"><path d="${path}"/></svg>`;
export const crossSign = sign("M6 6l12 12M18 6L6 18");
export const checkSign = sign("M5 12.5l4.5 4.5L19 7.5");
export const plusSign = sign("M12 5v14M5 12h14");
