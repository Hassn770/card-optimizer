/*
  Signing in: an email or a mobile number, then the code sent to it. There is
  no password and no separate sign-up: the first time makes the account.

  The same form is in the window that opens from the header and on the account
  page. Which of the two ways work depends on the server (see
  backend/code_senders.py) and is written on <html> as data-ways.
*/

import { ask, said } from "./data.js";
import { crossSign } from "./icons.js";
import { signIn } from "./store.js";
import { draw, html, link, say } from "./words.js";

const root = document.documentElement;
const ways = () => (root.dataset.ways ?? "").split(" ").filter(Boolean);

const FIELD = {
  both: { label: say("رقم الجوال أو البريد الإلكتروني", "Your mobile number or email"), example: "05XXXXXXXX", keys: "email" },
  phone: { label: say("رقم الجوال", "Your mobile number"), example: "05XXXXXXXX", keys: "tel" },
  email: { label: say("البريد الإلكتروني", "Your email"), example: "name@example.com", keys: "email" },
};

/* The code that was asked for, until it is used. Reading the message takes a
   person out of the browser, and a phone may drop the page meanwhile: they come
   back to the place where the code goes, not to the start. */
const PENDING = "bc.code";
const pending = {
  get() {
    try {
      const sent = JSON.parse(sessionStorage.getItem(PENDING));
      return sent?.at + sent?.expires_in_seconds * 1000 > Date.now() ? sent : null;
    } catch (error) {
      return null;
    }
  },
  set(sent) {
    try {
      if (sent) sessionStorage.setItem(PENDING, JSON.stringify(sent));
      else sessionStorage.removeItem(PENDING);
    } catch (error) {
      // blocked: the code works as long as the page stays open
    }
  },
};

/* Runs the two steps inside node, and calls done() once they are signed in. */
export function signInForm(node, done) {
  const [first, second] = ways();
  const field = FIELD[second ? "both" : first ?? "email"];
  const waiting = pending.get();
  let contact = waiting?.contact ?? "", timer;

  function trouble(text) {
    const place = node.querySelector(".trouble");
    place.textContent = text;
    place.hidden = !text;
    node.querySelector("input")?.setAttribute("aria-invalid", String(Boolean(text)));
  }

  async function during(button, work) {
    button.disabled = true;
    trouble("");
    try {
      await work();
    } catch (error) {
      if (error.code === "code_closed") pending.set(null);
      trouble(said(error));
      node.querySelector("input")?.focus();
    } finally {
      button.disabled = false;
    }
  }

  function askContact() {
    clearInterval(timer);
    draw(node, html`<form novalidate>
      <h2 id="sign-in-title">${say("تسجيل الدخول", "Sign in")}</h2>
      <p>${say("بدون كلمة مرور. نرسل لك رمزاً من 6 أرقام، وبعد الدخول تجد بطاقاتك وسجلك على أي جهاز.", "No password. We send you a 6 digit code, and then your cards and history are there on any device.")}</p>
      <label for="contact">${field.label}</label>
      <input class="field" id="contact" dir="ltr" inputmode="${field.keys}" autocomplete="${field === FIELD.phone ? "tel" : "username"}"
        autocapitalize="none" spellcheck="false" placeholder="${field.example}" value="${contact}" aria-describedby="sign-in-trouble">
      <p class="trouble" id="sign-in-trouble" role="alert" hidden></p>
      <button class="button" type="submit">${say("إرسال الرمز", "Send me a code")}</button>
      <p class="fine">${say("إذا لم يكن لديك حساب، فسيُنشأ لك حساب بهذه الخطوة نفسها.", "If you have no account yet, this same step makes one.")}
        <a href="${link("/privacy")}">${say("ماذا نحفظ عنك", "What we keep about you")}</a></p>
    </form>`);
    const form = node.querySelector("form"), input = form.querySelector("input");
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      contact = input.value.trim();
      if (!contact) { trouble(say("اكتب ", "Enter ") + field.label.toLowerCase() + "."); input.focus(); return; }
      during(form.querySelector("[type=submit]"), async () => askCode(await sendCode()));
    });
  }

  async function sendCode() {
    const sent = await ask("POST", "/api/auth/code", { contact, language: root.lang });
    sent.contact = contact;
    sent.at = Date.now();
    pending.set(sent);
    return sent;
  }

  function askCode(sent) {
    draw(node, html`<form novalidate>
      <h2 id="sign-in-title">${say("اكتب الرمز", "Enter the code")}</h2>
      <p>${say("أرسلناه إلى", "We sent it to")} <bdi dir="ltr">${sent.sent_to}</bdi>${sent.kind === "email" ? say("، وقد تجده في مجلد الرسائل غير المرغوب فيها.", ". Look in the spam folder too.") : "."}</p>
      <label class="sr" for="code">${say("الرمز، 6 أرقام", "The code, 6 digits")}</label>
      <input class="field code" id="code" dir="ltr" inputmode="numeric" autocomplete="one-time-code" maxlength="6" placeholder="000000" aria-describedby="sign-in-trouble">
      <p class="trouble" id="sign-in-trouble" role="alert" hidden></p>
      <button class="button" type="submit">${say("دخول", "Sign in")}</button>
      <p class="fine links"><button class="quiet" type="button" id="again" disabled></button>
        <button class="quiet" type="button" id="change">${say("تغيير الرقم أو البريد", "Change it")}</button></p>
    </form>`);
    const form = node.querySelector("form"), input = form.querySelector("input");
    const submit = form.querySelector("[type=submit]"), again = form.querySelector("#again");

    const digits = () => input.value.replace(/[٠-٩]/g, (d) => d.charCodeAt(0) - 0x660).replace(/\D/g, "");
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      if (submit.disabled) return;
      if (digits().length !== 6) { trouble(say("الرمز مكوّن من 6 أرقام.", "The code has 6 digits.")); input.focus(); return; }
      during(submit, async () => {
        await signIn(sent.challenge, digits());
        clearInterval(timer);
        pending.set(null);
        done();
      });
    });
    // The sixth digit is enough: no need to look for the button.
    input.addEventListener("input", () => { if (digits().length === 6) form.requestSubmit(); });

    form.querySelector("#change").addEventListener("click", () => {
      pending.set(null);
      askContact();
      node.querySelector("input").focus();
    });
    again.addEventListener("click", () => during(again, async () => askCode(await sendCode())));
    const tick = () => { // by the clock: timers stop while they read the message
      const left = Math.ceil(sent.resend_in_seconds - (Date.now() - sent.at) / 1000);
      again.disabled = left > 0;
      again.textContent = left > 0 ? say(`إرسال رمز جديد بعد ${left} ثانية`, `Send another in ${left} seconds`) : say("إرسال رمز جديد", "Send another code");
      if (left <= 0) clearInterval(timer);
    };
    clearInterval(timer);
    timer = setInterval(tick, 1000);
    tick();
    input.focus();
  }

  if (waiting) askCode(waiting);
  else askContact();
}

/* ---------- the window ---------- */

export function openSignIn() {
  const dialog = document.getElementById("sign-in");
  draw(dialog, html`<button class="tool close" type="button" aria-label="${say("إغلاق", "Close")}">${crossSign}</button><div class="sheet-body"></div>`);
  dialog.querySelector(".close").addEventListener("click", () => dialog.close());
  signInForm(dialog.querySelector(".sheet-body"), () => dialog.close());
  dialog.showModal();
  dialog.querySelector("input").focus();
}

// A tap outside the window closes it.
document.getElementById("sign-in").addEventListener("click", (event) => {
  if (event.target === event.currentTarget) event.currentTarget.close();
});
