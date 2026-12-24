/*
  The drawings: one for each kind of spending, and a few signs for buttons.
  Their colours are tokens in style.css, so they follow dark mode.
*/

import { html } from "./words.js";

const NAVY = "var(--i-navy)", STEEL = "var(--i-steel)", LIGHT = "var(--i-light)", PALE = "var(--i-pale)";
const GOLD = "var(--gold)", GOLD_LOW = "var(--gold-lo)", GOLD_HIGH = "var(--gold-hi)";

const KINDS = {
  groceries: html`<path d="M6 34h60l-7 28a5 5 0 0 1-5 4H18a5 5 0 0 1-5-4z" fill="${STEEL}"/><path d="M24 42v16M36 42v16M48 42v16" stroke="${PALE}" stroke-width="4" stroke-linecap="round" opacity=".75"/><circle cx="25" cy="25" r="11" fill="${LIGHT}"/><path d="M25 14c0-5 3-8 7-8" stroke="${STEEL}" stroke-width="4" fill="none" stroke-linecap="round"/><path d="M40 33l6-27 10 3-5 24z" fill="${GOLD}"/><rect x="3" y="30" width="66" height="8" rx="4" fill="${NAVY}"/>`,
  dining: html`<path d="M14 24h38v22a16 16 0 0 1-16 16h-6a16 16 0 0 1-16-16z" fill="${LIGHT}"/><path d="M52 30h5a8 8 0 0 1 0 17h-6" fill="none" stroke="${STEEL}" stroke-width="6"/><ellipse cx="33" cy="24" rx="19" ry="5" fill="${NAVY}"/><rect x="8" y="61" width="50" height="7" rx="3.5" fill="${GOLD}"/><path d="M26 14c-4-4 4-6 0-10M39 14c-4-4 4-6 0-10" stroke="${STEEL}" stroke-width="4" fill="none" stroke-linecap="round" opacity=".7"/>`,
  fuel: html`<rect x="12" y="8" width="34" height="56" rx="6" fill="${STEEL}"/><rect x="18" y="15" width="22" height="16" rx="3" fill="${PALE}"/><path d="M46 34h6v18a5 5 0 0 0 10 0V26l-9-9" fill="none" stroke="${NAVY}" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/><path d="M29 38c5 6 6 8 6 11a6 6 0 0 1-12 0c0-3 1-5 6-11z" fill="${GOLD}"/><rect x="7" y="61" width="44" height="7" rx="3.5" fill="${NAVY}"/>`,
  online_shopping: html`<path d="M8 24l28-13 28 13-28 13z" fill="${GOLD_HIGH}"/><path d="M8 24l28 13v30L8 54z" fill="${GOLD}"/><path d="M64 24L36 37v30l28-13z" fill="${GOLD_LOW}"/><path d="M22 17.5l28 13v11l-6-3v-5L15 20.5z" fill="${STEEL}"/>`,
  travel: html`<path d="M5 40l58-24c6-2 9 4 4 7L20 50c-4 2-8 1-10-2z" fill="${STEEL}"/><path d="M34 32L18 14l7-3 25 14zM36 41l4 20 6-3 5-25z" fill="${LIGHT}"/><path d="M11 38L4 27l5-2 11 9z" fill="${GOLD}"/><path d="M8 66h54" stroke="${NAVY}" stroke-width="5" stroke-linecap="round" opacity=".35"/>`,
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
  other: html`<path d="M12 26h48l5 38a4 4 0 0 1-4 4H11a4 4 0 0 1-4-4z" fill="${STEEL}"/><path d="M24 32V20a12 12 0 0 1 24 0v12" fill="none" stroke="${NAVY}" stroke-width="5" stroke-linecap="round"/><circle cx="36" cy="48" r="8" fill="${GOLD}"/>`,
};

export const kindIcon = (kind) =>
  html`<svg class="kind-icon" viewBox="0 0 72 72" aria-hidden="true">${KINDS[kind] ?? KINDS.other}</svg>`;

const sign = (path) => html`<svg class="sign" viewBox="0 0 24 24" aria-hidden="true"><path d="${path}"/></svg>`;
export const crossSign = sign("M6 6l12 12M18 6L6 18");
export const checkSign = sign("M5 12.5l4.5 4.5L19 7.5");
export const plusSign = sign("M12 5v14M5 12h14");
