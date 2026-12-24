/*
  Everything the pages ask the server for.
*/

import { createEngine } from "./engine.js";
import { at, draw, html, say } from "./words.js";

let catalog = null;

/* Every card, bank, kind of spending and points programme (see
   backend/catalog.py). The address on <html> changes when the cards do, so the
   browser keeps the file between pages. */
export function loadCatalog() {
  catalog ??= fetch(document.documentElement.dataset.catalog ?? "/api/catalog")
    .then((response) => {
      if (!response.ok) throw new Error("catalog " + response.status);
      return response.json();
    })
    .then(prepare)
    .catch((error) => {
      catalog = null; // so that trying again asks again
      throw error;
    });
  return catalog;
}

function prepare(data) {
  const named = (items) => Object.fromEntries(items.map((item) => [item.code, item.name[at]]));
  return {
    ...data,
    engine: createEngine(data),
    byId: new Map(data.cards.map((card) => [card.id, card])),
    bank: named(data.banks),
    kind: named(data.categories),
    program: Object.fromEntries(data.programs.map((program) => [program.code, program])),
  };
}

/* What stands in the place that needed the cards, when they did not come. */
export function sayNoCards(node) {
  draw(node, html`<div class="lost"><p>${say("ما قدرنا نحمّل البطاقات. تأكد من النت.", "We could not load the cards. Check your connection.")}</p>
    <button class="button" type="button">${say("جرّب مرة ثانية", "Try again")}</button></div>`);
  node.querySelector("button").addEventListener("click", () => location.reload());
}

/* ---------- the API ---------- */

/* Something the person has to be told. code names it: see SAID below. */
export class ApiError extends Error {
  constructor(code, details = {}) {
    super(code);
    this.code = code;
    this.details = details;
  }
}

export async function ask(method, path, body) {
  let response;
  try {
    response = await fetch(path, {
      method,
      headers: body === undefined ? {} : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
      keepalive: method !== "GET" && JSON.stringify(body ?? "").length < 60000, // finishes even if the page is left
    });
  } catch (error) {
    throw new ApiError("offline");
  }
  if (response.status === 204) return null;
  const answer = await response.json().catch(() => null);
  if (response.ok) return answer;
  throw new ApiError(answer?.code ?? (response.status === 429 ? "too_many" : "failed"), answer ?? {});
}

const SAID = {
  offline: () => say("ما فيه اتصال. تأكد من النت وجرّب مرة ثانية.", "No connection. Check your internet and try again."),
  failed: () => say("صار خطأ عندنا. جرّب بعد شوي.", "Something went wrong on our side. Try again in a moment."),
  too_many: () => say("محاولات كثيرة ورا بعض. جرّب بعد ساعة.", "Too many tries in a row. Try again in an hour."),
  bad_email: () => say("الإيميل ناقص أو فيه خطأ.", "That email is missing something."),
  bad_contact: () => say("اكتب إيميل صحيح، أو رقم جوال يبدأ بـ 05.", "Enter a valid email, or a Saudi mobile number that starts with 05."),
  email_off: () => say("الدخول بالإيميل متوقف الحين. جرّب برقم جوالك.", "Signing in by email is off right now. Try your mobile number."),
  phone_off: () => say("الدخول بالجوال متوقف الحين. جرّب بإيميلك.", "Signing in by mobile is off right now. Try your email."),
  wait: ({ seconds }) => say(`أرسلنا لك رمز قبل شوي. تقدر تطلب غيره بعد ${seconds} ثانية.`, `We just sent you a code. You can ask for another in ${seconds} seconds.`),
  too_many_codes: () => say("طلبت رموز كثيرة. جرّب بعد ساعة.", "You asked for too many codes. Try again in an hour."),
  site_limit: () => say("وصلنا حد الرسايل لليوم. جرّب بكرة.", "We have reached today's limit of messages. Try again tomorrow."),
  not_sent: () => say("ما وصلت الرسالة. تأكد من الرقم أو الإيميل وجرّب مرة ثانية.", "The message did not go out. Check the number or email and try again."),
  not_checked: () => say("ما قدرنا نتأكد من الرمز. جرّب مرة ثانية.", "We could not check the code. Try again."),
  wrong_code: ({ tries_left }) => say(`الرمز غلط. باقي لك ${tries_left === 1 ? "محاولة وحدة" : tries_left === 2 ? "محاولتين" : tries_left + " محاولات"}.`, `Wrong code. You have ${tries_left} ${tries_left === 1 ? "try" : "tries"} left.`),
  code_closed: () => say("الرمز انتهى. اطلب رمز جديد.", "That code has expired. Ask for a new one."),
  signed_out: () => say("طلعت من حسابك. ادخل مرة ثانية.", "You are signed out. Sign in again."),
  history_full: () => say("سجلك امتلأ. احذف منه مشتريات قديمة أول.", "Your history is full. Remove some old purchases first."),
  future_date: () => say("تاريخ الشراء لسا ما جا.", "That date has not come yet."),
};

/* The words for an error, whatever it was. */
export function said(error) {
  return (SAID[error?.code] ?? SAID.failed)(error?.details ?? {});
}

