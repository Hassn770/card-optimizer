/*
  Words, numbers and markup, in the language of the page.

  say("عربي", "English") keeps both languages next to each other, so nobody
  changes one and forgets the other.
*/

export const lang = document.documentElement.lang === "en" ? "en" : "ar";
export const at = lang === "ar" ? 0 : 1; // names come as [Arabic, English]
export const say = (ar, en) => (at ? en : ar);

/* ---------- markup ---------- */

/*
  html`<b>${name}</b>` escapes every value it is given, so a name that comes
  from the server or from the visitor can never run as HTML. Only what another
  html`...` made goes in as it is. draw() is the one way onto the page.
*/
class Markup {
  constructor(text) { this.text = text; }
}
const ENTITIES = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };

function piece(value) {
  if (value instanceof Markup) return value.text;
  if (Array.isArray(value)) return value.map(piece).join("");
  if (value === null || value === undefined || value === false) return "";
  return String(value).replace(/[&<>"']/g, (sign) => ENTITIES[sign]);
}

export const html = (strings, ...values) =>
  new Markup(strings.reduce((all, text, i) => all + piece(values[i - 1]) + text));

export function draw(node, content) {
  node.innerHTML = piece(content);
}

/* "مطاعم، بنزين" from words or markup. Leaves out what is empty. */
export function listed(items) {
  const given = items.filter(Boolean);
  return given.some((item) => item instanceof Markup)
    ? html`${given.map((item, i) => [i > 0 && say("، ", ", "), item])}`
    : given.join(say("، ", ", "));
}

/* ---------- numbers ---------- */

export const number = (value, digits = 0) =>
  (value < 0 ? "\u2212" : "") +
  Math.abs(value).toLocaleString("en-US", { maximumFractionDigits: digits });
const withPlus = (value, digits) => (value > 0 ? "+" : "") + number(value, digits);

/* The central bank's rule: the sign stands to the left of the number. A screen
   reader does not know the sign yet (Unicode added it in 2025), so it gets the
   word. /fonts/riyal.woff2 draws it. */
export const sar = (value, digits = 0, write = number) => html`<bdi class="sar" dir="ltr"
  ><i aria-hidden="true">\u20c1</i>${write(value, digits)}<span class="sr"> ${riyal()}</span></bdi>`;
export const sarChange = (value, digits = 0) => sar(value, digits, withPlus); // +200

const riyal = () => say("ريال", "riyals");
export const spokenSar = (value) => number(value) + " " + riyal(); // for labels only heard

/* A number with the thing counted. Arabic counts one, two, 3 to 10 and above
   each in its own way:
   count(3, ["بطاقة وحدة", "بطاقتين", "بطاقات", "بطاقة"], ["card", "cards"]) */
export function count(n, [one, two, few, many], [single, plural]) {
  if (at) return `${number(n, 2)} ${n === 1 ? single : plural}`;
  if (n === 1) return one;
  if (n === 2) return two;
  const isFew = Number.isInteger(n) && n % 100 >= 3 && n % 100 <= 10;
  return `${number(n, 2)} ${isFew ? few : many}`;
}

export const pct = (rate) => html`<bdi dir="ltr">${number(rate, 2)}%</bdi>`;

/* What a person typed, as a number: with Arabic digits, with "1,250" or with
   "99,5". null when it is not a number. */
export function readNumber(text) {
  const western = text
    .replace(/[٠-٩]/g, (digit) => digit.charCodeAt(0) - 0x660)
    .replace(/[۰-۹]/g, (digit) => digit.charCodeAt(0) - 0x6f0)
    .replace(/[\s٬]/g, "")
    .replace(/,(?=\d{3}(\D|$))/g, "") // a thousands comma
    .replace(/[٫,]/g, ".");
  return /^\d+(\.\d*)?$|^\.\d+$/.test(western) ? Number(western) : null;
}

export function longDate(iso) {
  const [year, month, day] = iso.split("-").map(Number);
  return new Date(year, month - 1, day).toLocaleDateString(
    say("ar-u-ca-gregory-nu-latn", "en-GB"), { day: "numeric", month: "long", year: "numeric" });
}

/* "2026-12" -> "December 2026" */
export function monthName(iso) {
  const [year, month] = iso.split("-").map(Number);
  return new Date(year, month - 1).toLocaleDateString(
    say("ar-u-ca-gregory-nu-latn", "en-GB"), { month: "long", year: "numeric" });
}

/* ---------- addresses ---------- */

export const link = (path) => (at ? "/en" + path : path);

/* Also in backend/names.py: the server knows these addresses by the same names. */
const slug = (name) => name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
export const cardLink = (card) => link(`/card/${card.id}-${slug(card.name[1])}`);
