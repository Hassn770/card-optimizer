/*
  The drawings: one for each kind of spending, and a few signs for buttons.
  They are drawn with one line and one gold dot, in tokens of style.css, so they
  follow dark mode.

  Six of them are the logos of the sections, and each answers in its own way
  when it is chosen: the basket fills, the burger gets a second layer, the route
  is drawn, the box opens, the tank fills and the cards come out (.drawn in
  style.css).
*/

import { html } from "./words.js";

const KINDS = {
  groceries: html`<svg width="72" height="26"><g class="loaf"><path d="M7.5 30V13.5a4.75 4.75 0 0 1 9.5 0V30M10 16l4.5-2.5M10 22l4.5-2.5"/></g><g class="bottle"><path d="M55 30V17.5q0-2.5 2-4V7.5h5v6q2 1.5 2 4V30"/></g><circle class="dot" cx="36" cy="20" r="5"/></svg><path d="M18.5 27L27.3 6.9a2.7 2.7 0 0 1 5 2.2L24.5 27M53.5 27L44.7 6.9a2.7 2.7 0 0 0-5 2.2L47.5 27"/><rect x="4" y="27" width="64" height="8" rx="4"/><path d="M8 39.5l4.3 22.5a5 5 0 0 0 5 4h37.4a5 5 0 0 0 5-4L64 39.5M14.5 47h43M16.5 56.5h39M25 40.5l2 20M36 40.5v20M47 40.5l-2 20"/>`,
  dining: html`<g class="bun"><path d="M9 21.5C9 9.5 22 4 36 4s27 5.5 27 17.5q0 3-3 3H12q-3 0-3-3zM6 29.5q3.75 4 7.5 0t7.5 0 7.5 0 7.5 0 7.5 0 7.5 0 7.5 0 7.5 0M11 34h27c4.5 0 5 4 9 4s4.5-4 8.5-4H61a4 4 0 0 1 0 8H11a4 4 0 0 1 0-8z"/><circle class="dot" cx="47" cy="14.5" r="3.4"/></g><rect class="patty" x="7" y="46" width="58" height="8" rx="4"/><path d="M11 58h50q2 0 2 2a8 8 0 0 1-8 8H17a8 8 0 0 1-8-8q0-2 2-2z"/>`,
  fuel: html`<svg x="12.5" y="29.5" width="31" height="31" viewBox="12.5 29.5 31 31"><g class="tank"><path d="M8 32q3.5-3 7 0t7 0 7 0 7 0 7 0 7 0V64H8z"/></g></svg><path d="M10 61.5V10a5 5 0 0 1 5-5h26a5 5 0 0 1 5 5v51.5M4.5 67v-2.5a3 3 0 0 1 3-3h41a3 3 0 0 1 3 3V67z"/><rect x="15" y="10" width="26" height="16" rx="3"/><path class="needle" d="M28 23v-9.5"/><circle class="dot" cx="28" cy="22.5" r="2.8"/><path d="M46 36h3a4 4 0 0 1 4 4v11.5a5 5 0 0 0 10 0V27.5M59.5 27.5V19.5l-5-7.5 3-2.5 8 7.5q1.5 1.5 1.5 3.5v7z"/>`,
  online_shopping: html`<path d="M9 45.5v8q0 1.5 1.5 2.2L36 67.5l25.5-11.8q1.5-.7 1.5-2.2V35M36 47v20.5M9 35l27-12 27 12-27 12z"/><path class="side" d="M9 35v10.5"/><path class="tape" d="M19.8 30.2l27 12v8.2l3-3 3 .3v-8.2L25.2 27.8"/><path class="flap-left" d="M9 35l-7 6.5 27 12 7-6.5"/><path class="flap-right" d="M63 35l6.5-8-27-12L36 23"/><circle class="dot" cx="36" cy="35" r="4.2"/>`,
  travel: html`<path class="route-all" d="M65 61C57 71 45 69 41 63.5C37 57 45 54 46 60C47 68 23 71 12 63C6 58 13 50 21 47"/><path class="route-done" pathLength="1" d="M65 61C57 71 45 69 41 63.5C37 57 45 54 46 60C47 68 23 71 12 63C6 58 13 50 21 47"/><circle class="dot" cx="65" cy="61" r="3.6"/><path d="M59.2 7.3Q60.4 6.2 61.8 5.4L65.4 3.6Q66.8 2.8 68 3.8L68.2 3.9Q69.4 4.9 69 6.4L68.1 9.5Q67.7 11 66.7 12.3L64.4 15.3Q63.4 16.6 62.3 17.7L57.6 22.4Q56.5 23.5 56.6 25.1L56.8 28.1Q56.9 29.7 58.3 28.8L58.5 28.7Q59.9 27.8 60.9 29L61.5 29.6Q62.5 30.8 61.4 32L59.8 33.9Q58.7 35.1 58.9 36.7L60 46.4Q60.2 48 59.1 49.2L57.8 50.5Q56.7 51.7 56.1 50.2L50.6 37.5Q50 36 49 34.8L48 33.5Q47 32.3 45.8 33.3L37.9 39.7Q36.7 40.7 36.7 42.3L36.7 47.7Q36.7 49.3 35.6 50.5L35.4 50.7Q34.3 51.9 33.7 50.4L31.2 45Q30.6 43.5 29.1 44.1L28 44.6Q26.5 45.2 26.9 43.7L27.7 40.9Q28.1 39.4 26.5 39.1L21 37.8Q19.4 37.5 20.4 36.2L21.5 34.9Q22.5 33.6 24.1 33.8L29.9 34.5Q31.5 34.7 32.5 33.5L39.1 26Q40.1 24.8 38.8 23.8L38 23.2Q36.7 22.2 35.2 21.6L21.4 16.3Q19.9 15.7 21 14.5L22.2 13Q23.3 11.8 24.9 12.1L35.3 14.3Q36.9 14.6 38 13.4L40.5 10.9Q41.6 9.7 42.7 10.8L43.1 11.2Q44.2 12.3 43.5 13.7L43.4 13.9Q42.7 15.3 44.3 15.5L48 15.9Q49.6 16.1 50.8 15z"/><path d="M53.5 25.6 L47.4 31.7"/>`,
  food_delivery: html`<path d="M22 58h25M10 58H8a3 3 0 0 1-3-3V24a4 4 0 0 1 4-4h33a4 4 0 0 1 4 4v34M46 32h9q2 0 3.2 1.7l7.8 11.3q1.2 1.8 1.2 4V55a3 3 0 0 1-3 3h-1M52 38h5l5 7.5H52zM13 28h14M13 35h8"/><circle cx="16" cy="59" r="6"/><circle cx="55" cy="59" r="6"/><circle class="dot" cx="35" cy="38" r="3.4"/>`,
  pharmacy: html`<path d="M20 20v3q0 2-2 3.5-5 3-5 9V61a6 6 0 0 0 6 6h34a6 6 0 0 0 6-6V35.5q0-6-5-9-2-1.5-2-3.5v-3M13 38h46M13 58h46M36 42v12M30 48h12"/><rect x="17" y="6" width="38" height="14" rx="4"/><circle class="dot" cx="50" cy="30" r="3.4"/>`,
  fashion: html`<path d="M26 8q10 9 20 0l18 9q2 1 1.2 3l-5 12q-.8 2-2.8 1.2L52 31v30a4 4 0 0 1-4 4H24a4 4 0 0 1-4-4V31l-5.4 2.2q-2 .8-2.8-1.2l-5-12q-.8-2 1.2-3zM24 11q12 12 24 0"/><circle class="dot" cx="43" cy="34" r="3.4"/>`,
  telecom: html`<rect x="18" y="4" width="36" height="64" rx="7"/><path d="M31 11h10M27 35q9-8 18 0M31.5 41q4.5-4 9 0M30 61h12"/><circle class="dot" cx="36" cy="47" r="3.4"/>`,
  education: html`<path d="M36 12L5 26.5 36 41l31-14.5zM17 33v15q0 3 3 4.8 16 8.4 32 0 3-1.8 3-4.8V33M36 26.5l27 5V49"/><circle class="dot" cx="63" cy="53" r="3.4"/>`,
  international: html`<circle cx="36" cy="36" r="30"/><path d="M6 36h60M36 6q-14 13-14 30t14 30q14-13 14-30T36 6M11.5 19h49M11.5 53h49"/><circle class="dot" cx="50" cy="36" r="4"/>`,
  electronics: html`<rect x="11" y="12" width="50" height="36" rx="5"/><path d="M4 54h64l-2.3 5.5a4 4 0 0 1-3.7 2.5H10a4 4 0 0 1-3.7-2.5zM20 39l8-9 7 6 9-11"/><circle class="dot" cx="47" cy="22" r="3.4"/>`,
  ride_hailing: html`<path d="M17 57h-5a3 3 0 0 1-3-3V43q0-3 2.5-4l3-1.5 5-13Q20.6 21 24 21h24q3.4 0 4.5 3.5l5 13 3 1.5q2.5 1 2.5 4v11a3 3 0 0 1-3 3h-5M22 57h28M14.5 37.5h43M28 21v-6a3 3 0 0 1 3-3h10a3 3 0 0 1 3 3v6M15 47h8M49 47h8M14 57v5a2.5 2.5 0 0 0 2.5 2.5h3A2.5 2.5 0 0 0 22 62v-5M50 57v5a2.5 2.5 0 0 0 2.5 2.5h3A2.5 2.5 0 0 0 58 62v-5"/><circle class="dot" cx="36" cy="47" r="3.4"/>`,
  entertainment: html`<path d="M9 19h54a4 4 0 0 1 4 4v7a6 6 0 0 0 0 12v7a4 4 0 0 1-4 4H9a4 4 0 0 1-4-4v-7a6 6 0 0 0 0-12v-7a4 4 0 0 1 4-4zM47 20v5M47 30v4M47 39v4M47 48v4M26 25.5l3.2 6.7 7.3 1-5.3 5.1 1.3 7.3L26 42.1l-6.5 3.5 1.3-7.3-5.3-5.1 7.3-1z"/><circle class="dot" cx="54" cy="36" r="3"/>`,
  cars: html`<path d="M17 55h-6a3 3 0 0 1-3-3V41q0-3 2.5-4l3.5-1.5 5-12Q20.3 20 24 20h24q3.7 0 5 3.5l5 12 3.5 1.5q2.5 1 2.5 4v11a3 3 0 0 1-3 3h-6M22 55h28M14 35.5h44M14 55v5.5a2.5 2.5 0 0 0 2.5 2.5h3a2.5 2.5 0 0 0 2.5-2.5V55M50 55v5.5a2.5 2.5 0 0 0 2.5 2.5h3a2.5 2.5 0 0 0 2.5-2.5V55M29 46h14"/><circle class="dot" cx="18.5" cy="45" r="3.4"/><circle class="dot" cx="53.5" cy="45" r="3.4"/>`,
  gaming: html`<path d="M23 20h26c9 0 14.5 6 16 15l2 13c1.3 9-8.5 12.5-13.5 6L48 47H24l-5.5 7C13.5 60.5 3.7 57 5 48l2-13c1.5-9 7-15 16-15zM23 27.5v12M17 33.5h12"/><circle cx="44" cy="37" r="2.6"/><circle class="dot" cx="52" cy="30" r="3.4"/>`,
  public_transport: html`<rect x="13" y="6" width="46" height="52" rx="9"/><path d="M13 36h46M30 12h12M36 18v18M13 18h46M21 58v6M51 58v6M31 47h10"/><circle class="dot" cx="22" cy="47" r="3.4"/><circle class="dot" cx="50" cy="47" r="3.4"/>`,
  real_estate: html`<path d="M5 35L33.4 9.3q2.6-2.3 5.2 0L67 35M13 29v33a4 4 0 0 0 4 4h38a4 4 0 0 0 4-4V29M28 66V48a4 4 0 0 1 4-4h8a4 4 0 0 1 4 4v18M30 32h12"/><circle class="dot" cx="39.5" cy="56" r="2.8"/>`,
  other: html`<svg width="72" height="25"><g transform="rotate(-13 32 30)"><g class="card-1"><rect x="12" y="13" width="38" height="34" rx="3"/><path d="M12 19.5h38"/><rect class="card-2" x="15.5" y="8.5" width="31" height="4.5" rx="2"/><rect class="card-3" x="19" y="4" width="24" height="4.5" rx="2"/></g></g></svg><path d="M59 38v-7a5 5 0 0 0-5-5H10a5 5 0 0 0-5 5v30a5 5 0 0 0 5 5h44a5 5 0 0 0 5-5v-9"/><path d="M51.5 38H64a3 3 0 0 1 3 3v8a3 3 0 0 1-3 3H51.5a7 7 0 0 1 0-14z"/><circle class="dot" cx="51.5" cy="45" r="3.2"/>`,
};

export const kindIcon = (kind) =>
  html`<svg class="kind-icon" viewBox="0 0 72 72" aria-hidden="true"><g class="drawn">${KINDS[kind] ?? KINDS.other}</g></svg>`;

const sign = (path) => html`<svg class="sign" viewBox="0 0 24 24" aria-hidden="true"><path d="${path}"/></svg>`;
export const crossSign = sign("M6 6l12 12M18 6L6 18");
export const checkSign = sign("M5 12.5l4.5 4.5L19 7.5");
export const plusSign = sign("M12 5v14M5 12h14");
