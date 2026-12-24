/**
 * Splits an answer into sentences for speaking one at a time (docs/calling-kit.md, Speak):
 * the first sentence starts playing while the next is being made.
 */

/** Long sentences are fine; this only stops a run-on paragraph being one huge request. */
const MAX_SENTENCE_CHARACTERS = 400;

export function sentences(text: string): string[] {
  const parts: string[] = [];
  for (const line of text.split(/\n+/)) {
    // A sentence ends at . ! or ? followed by a space; decimals ("3.3 V") have no space.
    let pending = "";
    for (const piece of line.split(/(?<=[.!?])\s+/)) {
      pending = pending ? `${pending} ${piece}` : piece;
      // "e.g." and friends end in a full stop but don't end the sentence.
      if (!ABBREVIATION_AT_END.test(pending)) {
        parts.push(pending.trim());
        pending = "";
      }
    }
    if (pending.trim()) parts.push(pending.trim());
  }
  return parts.flatMap((part) => chunk(part)).filter((part) => /[A-Za-z0-9]/.test(part));
}

const ABBREVIATION_AT_END = /\b(e\.g|i\.e|etc|vs|approx)\.$/i;

function chunk(sentence: string): string[] {
  if (sentence.length <= MAX_SENTENCE_CHARACTERS) return [sentence];
  const pieces: string[] = [];
  let rest = sentence;
  while (rest.length > MAX_SENTENCE_CHARACTERS) {
    const cut = rest.lastIndexOf(",", MAX_SENTENCE_CHARACTERS);
    const at = cut > 0 ? cut + 1 : MAX_SENTENCE_CHARACTERS;
    pieces.push(rest.slice(0, at).trim());
    rest = rest.slice(at);
  }
  if (rest.trim()) pieces.push(rest.trim());
  return pieces;
}

/**
 * The part of an answer to speak when Sam has turned off "speak the why" (M4-04): everything
 * before the "Why:" line. The whole answer is still shown.
 */
export function withoutWhy(text: string): string {
  const at = text.search(/(^|\s)Why:/);
  return at === -1 ? text : text.slice(0, at).trim();
}
