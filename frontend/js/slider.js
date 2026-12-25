/*
  The sliders: the part before the thumb is darker, which a browser does not
  draw by itself, and a screen reader hears riyals instead of a bare number.
*/

import { spokenSar } from "./words.js";

export function paintSlider(slider, amount) {
  const { value, min, max } = slider;
  slider.style.setProperty("--p", ((value - min) / (max - min)) * 100 + "%");
  slider.setAttribute("aria-valuetext", spokenSar(amount));
}

/* Tells the logos of the sections inside "place" how full to be. The smallest
   amount is half full: a small month is still a month of shopping. */
export function fillLogos(place, { value, min, max }) {
  place.style.setProperty("--amount", 0.5 + (value - min) / (max - min) / 2);
}
