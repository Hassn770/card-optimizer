/*
  Finding a card or a shop by its name, the way people write it.
*/

const plain = (text) => text.toLowerCase()
  .replace(/[\u064b-\u0652\u0640]/g, "") // vowel marks and stretching
  .replace(/[أإآ]/g, "ا").replace(/ة/g, "ه").replace(/ى/g, "ي").replace(/ؤ/g, "و").replace(/ئ/g, "ي")
  .replace(/[٠-٩]/g, (digit) => digit.charCodeAt(0) - 0x660);

/* The banks themselves write "إنفينيت", "إنفينت" and "انفنيت", and people write
   "سيجنتشر" with a ج, a ق or a غ. Without the vowels, and with those three as
   one letter, they are the same. */
const bones = (text) => text.replace(/[اويaeiouy]/g, "").replace(/[غق]/g, "ج");

/* What is searched in, made ready once. */
export function searchable(words) {
  const text = plain(words);
  return { text, bones: bones(text) };
}

/* A test for each of them: as the person wrote it, or if that finds nothing,
   by its bones. */
export function wanted(typed, all) {
  const words = plain(typed).split(/\s+/).filter(Boolean);
  const asWritten = ({ text }) => words.every((word) => text.includes(word));
  if (all.some(asWritten)) return asWritten;
  const bare = words.map(bones).filter((word) => word.length > 2); // two letters fit almost any name
  return (one) => bare.length > 0 && bare.every((word) => one.bones.includes(word));
}
