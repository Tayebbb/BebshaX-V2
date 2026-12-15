/**
 * The two faces that the first paint does not need.
 *
 * The body face is the one the paragraphs are set in, and it is the largest
 * contentful paint of every measured route, so it is preloaded and it is
 * declared in the stylesheet that every route loads.
 *
 * The monospace face sets the identifiers and the numerals, and the brand
 * face sets the single letter of the wordmark. Neither is ever the largest
 * contentful paint, and both are declared `font-display: optional`, which
 * means the browser keeps the fallback when the face is not ready in time
 * and does not swap it in afterwards.
 *
 * A declaration is also a request. The browser asked for the monospace face
 * as soon as it found an element that used it, which was while the screen
 * was still being painted, and the file was twenty-four kilobytes on a
 * connection that was already carrying the whole bundle. The face arrived
 * after the paint, so `optional` skipped it, and the connection had carried
 * the bytes for nothing.
 *
 * So the two declarations are made here, after the first paint. On a fast
 * connection the face is still there in time — the browser's block period
 * for an optional face is a hundred milliseconds, and the file is a small
 * part of a fast download — and on a slow connection the request never
 * competes with the content the reader is waiting for.
 */

const optionalFaces = `
@font-face {
  font-family: "Hind Siliguri Brand";
  src: url("/fonts/hind-siliguri-brand.woff2") format("woff2");
  font-style: normal;
  font-weight: 700;
  font-display: optional;
  unicode-range: U+0980-09FF, U+200C-200D, U+25CC, U+25F9-25FF;
}

@font-face {
  font-family: "JetBrains Mono";
  src: url("/fonts/jetbrains-mono-latin.woff2") format("woff2");
  font-style: normal;
  font-weight: 400 700;
  font-display: optional;
}
`

let declared = false

/**
 * Declares the optional faces, once the screen has been painted.
 *
 * The call is made after the first frame, so the request for the faces does
 * not share the connection with the bytes that carry the content.
 */
export function declareOptionalFaces() {
  if (declared) return
  declared = true
  if (typeof document === 'undefined') return
  const style = document.createElement('style')
  style.dataset.faces = 'optional'
  style.textContent = optionalFaces
  document.head.append(style)
}
