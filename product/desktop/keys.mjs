// X11 Unicode keysyms; newline/tab/control characters must never submit forms.
export function textKeysyms(text) {
  if (!text || [...text].length > 4096) throw new Error('Enter 1–4096 characters.');
  return [...text].map(character => {
    const cp = character.codePointAt(0);
    if (cp < 32 || (cp >= 127 && cp <= 159) || (cp >= 0xd800 && cp <= 0xdfff)) {
      throw new Error('Type into field accepts a single line without control characters.');
    }
    return cp <= 255 ? cp : 0x01000000 + cp;
  });
}
