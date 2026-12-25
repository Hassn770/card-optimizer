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
  draw(node, html`<div class="lost"><p>${say("لم نتمكن من تحميل البطاقات. تأكد من اتصالك بالإنترنت.", "We could not load the cards. Check your internet connection.")}</p>
    <button class="button" type="button">${say("حاول مرة أخرى", "Try again")}</button></div>`);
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
  offline: () => say("لا يوجد اتصال بالإنترنت. تأكد من الاتصال وحاول مرة أخرى.", "No internet connection. Check it and try again."),
  failed: () => say("حدث خطأ في الموقع. حاول مرة أخرى بعد قليل.", "Something went wrong on our side. Try again in a moment."),
  too_many: () => say("محاولات كثيرة في وقت قصير. حاول مرة أخرى بعد ساعة.", "Too many tries in a short time. Try again in an hour."),
  bad_email: () => say("البريد الإلكتروني غير صحيح.", "That email address is not valid."),
  bad_contact: () => say("اكتب بريداً إلكترونياً صحيحاً، أو رقم جوال يبدأ بـ 05.", "Enter a valid email, or a Saudi mobile number that starts with 05."),
  email_off: () => say("الدخول بالبريد الإلكتروني متوقف الآن. استخدم رقم جوالك.", "Signing in by email is off right now. Try your mobile number."),
  phone_off: () => say("الدخول برقم الجوال متوقف الآن. استخدم بريدك الإلكتروني.", "Signing in by mobile is off right now. Try your email."),
  wait: ({ seconds }) => say(`أرسلنا لك رمزاً قبل قليل. يمكنك طلب رمز جديد بعد ${seconds} ثانية.`, `We just sent you a code. You can ask for another in ${seconds} seconds.`),
  too_many_codes: () => say("طلبت رموزاً كثيرة. حاول مرة أخرى بعد ساعة.", "You asked for too many codes. Try again in an hour."),
  site_limit: () => say("وصلنا إلى الحد اليومي للرسائل. حاول غداً.", "We have reached today's limit of messages. Try again tomorrow."),
  not_sent: () => say("لم نتمكن من إرسال الرسالة. تأكد من رقم الجوال أو البريد الإلكتروني وحاول مرة أخرى.", "The message did not go out. Check the number or email and try again."),
  not_checked: () => say("لم نتمكن من التحقق من الرمز. حاول مرة أخرى.", "We could not check the code. Try again."),
  wrong_code: ({ tries_left }) => say(`الرمز غير صحيح. بقيت لك ${tries_left === 1 ? "محاولة واحدة" : tries_left === 2 ? "محاولتان" : tries_left + " محاولات"}.`, `Wrong code. You have ${tries_left} ${tries_left === 1 ? "try" : "tries"} left.`),
  code_closed: () => say("انتهت صلاحية الرمز. اطلب رمزاً جديداً.", "That code has expired. Ask for a new one."),
  signed_out: () => say("تم تسجيل خروجك. سجّل الدخول مرة أخرى.", "You are signed out. Sign in again."),
  history_full: () => say("سجلك ممتلئ. احذف منه مشتريات قديمة أولاً.", "Your history is full. Remove some old purchases first."),
  future_date: () => say("تاريخ الشراء في المستقبل.", "That date is in the future."),
};

/* The words for an error, whatever it was. */
export function said(error) {
  return (SAID[error?.code] ?? SAID.failed)(error?.details ?? {});
}

