/*
  The drawings: one for each kind of spending, and a few signs for buttons.
  Their colours are tokens in style.css, so they follow dark mode.

  Six of them are the logos of the sections, drawn with one line and one gold
  dot. Each answers the amount in its own way: the basket fills, the burger
  grows, the trip gets longer, the box opens, the tank fills and the cards come
  out (.drawn in style.css). Anywhere else they are drawn full.
*/

import { html } from "./words.js";

const NAVY = "var(--i-navy)", STEEL = "var(--i-steel)", LIGHT = "var(--i-light)", PALE = "var(--i-pale)";
const GOLD = "var(--gold)", GOLD_LOW = "var(--gold-lo)", GOLD_HIGH = "var(--gold-hi)";

const KINDS = {
  groceries: html`<g class="drawn"><svg width="72" height="26"><g class="loaf"><path d="M7.5 30V13.5a4.75 4.75 0 0 1 9.5 0V30M10 16l4.5-2.5M10 22l4.5-2.5"/></g><g class="bottle"><path d="M55 30V17.5q0-2.5 2-4V7.5h5v6q2 1.5 2 4V30"/></g><g class="orange"><circle class="dot" cx="36" cy="20" r="5"/></g></svg><path d="M18.5 27L27.3 6.9a2.7 2.7 0 0 1 5 2.2L24.5 27M53.5 27L44.7 6.9a2.7 2.7 0 0 0-5 2.2L47.5 27"/><rect x="4" y="27" width="64" height="8" rx="4"/><path d="M8 39.5l4.3 22.5a5 5 0 0 0 5 4h37.4a5 5 0 0 0 5-4L64 39.5M14.5 47h43M16.5 56.5h39M25 40.5l2 20M36 40.5v20M47 40.5l-2 20"/></g>`,
  dining: html`<g class="drawn"><g class="bun"><path d="M9 21.5C9 9.5 22 4 36 4s27 5.5 27 17.5q0 3-3 3H12q-3 0-3-3zM6 29.5q3.75 4 7.5 0t7.5 0 7.5 0 7.5 0 7.5 0 7.5 0 7.5 0 7.5 0M11 34h27c4.5 0 5 4 9 4s4.5-4 8.5-4H61a4 4 0 0 1 0 8H11a4 4 0 0 1 0-8z"/><circle class="dot" cx="47" cy="14.5" r="3.4"/></g><rect class="patty" x="7" y="46" width="58" height="8" rx="4"/><path d="M11 58h50q2 0 2 2a8 8 0 0 1-8 8H17a8 8 0 0 1-8-8q0-2 2-2z"/></g>`,
  fuel: html`<g class="drawn"><svg x="12.5" y="29.5" width="31" height="31" viewBox="12.5 29.5 31 31"><g class="tank"><path d="M8 32q3.5-3 7 0t7 0 7 0 7 0 7 0 7 0V64H8z"/></g></svg><path d="M10 61.5V10a5 5 0 0 1 5-5h26a5 5 0 0 1 5 5v51.5M4.5 67v-2.5a3 3 0 0 1 3-3h41a3 3 0 0 1 3 3V67z"/><rect x="15" y="10" width="26" height="16" rx="3"/><path class="needle" d="M28 23v-9.5"/><circle class="dot" cx="28" cy="22.5" r="2.8"/><path d="M46 36h3a4 4 0 0 1 4 4v11.5a5 5 0 0 0 10 0V27.5M59.5 27.5V19.5l-5-7.5 3-2.5 8 7.5q1.5 1.5 1.5 3.5v7z"/></g>`,
  online_shopping: html`<g class="drawn"><path d="M36 47L9 35v18.5q0 1.5 1.5 2.2L36 67.5l25.5-11.8q1.5-.7 1.5-2.2V35zv20.5M46.5 42.3v8.2l3-3 3 .3v-8.2"/><g class="lid"><path d="M36 6L9 18l27 12 27-12zM19.8 13.2l27 12M25.2 10.8l27 12"/></g><g class="gift"><circle class="dot" cx="36" cy="38.5" r="4.2"/></g></g>`,
  travel: html`<g class="drawn"><path class="route-all" d="M65 61C57 71 45 69 41 63.5C37 57 45 54 46 60C47 68 23 71 12 63C6 58 13 50 21 47"/><path class="route-done" pathLength="1" d="M65 61C57 71 45 69 41 63.5C37 57 45 54 46 60C47 68 23 71 12 63C6 58 13 50 21 47"/><circle class="dot" cx="65" cy="61" r="3.6"/><path d="M59.2 7.3Q60.4 6.2 61.8 5.4L65.4 3.6Q66.8 2.8 68 3.8L68.2 3.9Q69.4 4.9 69 6.4L68.1 9.5Q67.7 11 66.7 12.3L64.4 15.3Q63.4 16.6 62.3 17.7L57.6 22.4Q56.5 23.5 56.6 25.1L56.8 28.1Q56.9 29.7 58.3 28.8L58.5 28.7Q59.9 27.8 60.9 29L61.5 29.6Q62.5 30.8 61.4 32L59.8 33.9Q58.7 35.1 58.9 36.7L60 46.4Q60.2 48 59.1 49.2L57.8 50.5Q56.7 51.7 56.1 50.2L50.6 37.5Q50 36 49 34.8L48 33.5Q47 32.3 45.8 33.3L37.9 39.7Q36.7 40.7 36.7 42.3L36.7 47.7Q36.7 49.3 35.6 50.5L35.4 50.7Q34.3 51.9 33.7 50.4L31.2 45Q30.6 43.5 29.1 44.1L28 44.6Q26.5 45.2 26.9 43.7L27.7 40.9Q28.1 39.4 26.5 39.1L21 37.8Q19.4 37.5 20.4 36.2L21.5 34.9Q22.5 33.6 24.1 33.8L29.9 34.5Q31.5 34.7 32.5 33.5L39.1 26Q40.1 24.8 38.8 23.8L38 23.2Q36.7 22.2 35.2 21.6L21.4 16.3Q19.9 15.7 21 14.5L22.2 13Q23.3 11.8 24.9 12.1L35.3 14.3Q36.9 14.6 38 13.4L40.5 10.9Q41.6 9.7 42.7 10.8L43.1 11.2Q44.2 12.3 43.5 13.7L43.4 13.9Q42.7 15.3 44.3 15.5L48 15.9Q49.6 16.1 50.8 15z"/><path d="M53.5 25.6 L47.4 31.7"/></g>`,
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
  other: html`<g class="drawn"><svg width="72" height="25"><g transform="rotate(-13 32 30)"><g class="card-1"><rect x="12" y="13" width="38" height="34" rx="3"/><path d="M12 19.5h38"/><rect class="card-2" x="15.5" y="8.5" width="31" height="4.5" rx="2"/><rect class="card-3" x="19" y="4" width="24" height="4.5" rx="2"/></g></g></svg><path d="M59 38v-7a5 5 0 0 0-5-5H10a5 5 0 0 0-5 5v30a5 5 0 0 0 5 5h44a5 5 0 0 0 5-5v-9"/><path d="M51.5 38H64a3 3 0 0 1 3 3v8a3 3 0 0 1-3 3H51.5a7 7 0 0 1 0-14z"/><circle class="dot" cx="51.5" cy="45" r="3.2"/></g>`,
};

export const kindIcon = (kind) =>
  html`<svg class="kind-icon" viewBox="0 0 72 72" aria-hidden="true">${KINDS[kind] ?? KINDS.other}</svg>`;

const sign = (path) => html`<svg class="sign" viewBox="0 0 24 24" aria-hidden="true"><path d="${path}"/></svg>`;
export const crossSign = sign("M6 6l12 12M18 6L6 18");
export const checkSign = sign("M5 12.5l4.5 4.5L19 7.5");
export const plusSign = sign("M12 5v14M5 12h14");
