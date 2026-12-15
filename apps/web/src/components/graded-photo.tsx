/**
 * GradedPhoto renders one of the licensed landing photographs.
 *
 * The files live in `apps/web/public/images` as an optimised `.avif` and
 * `.webp` pair. The grade (dark overlay, desaturation, mint rim light) is
 * CSS, so the same file serves both themes. Photographs never carry a name,
 * a quote or a metric, and every photo's photographer, source and licence are
 * recorded in `apps/web/public/images/CREDITS.md`.
 */

const SIZES = {
  hero: { width: 1200, height: 900 },
  card: { width: 900, height: 700 },
  wide: { width: 1200, height: 800 },
} as const

/**
 * The widths of the files the build writes for each photograph.
 *
 * A photograph is written at three widths: 600, 900 and its full width. The
 * 600px file serves a phone at one device pixel per CSS pixel, the 900px
 * file serves a phone at two, and the full width file serves a desktop
 * browser.
 *
 * The widths in the `srcset` have to be the widths of the files themselves.
 * A `srcset` that names a file with a width it does not have makes the
 * browser pick the wrong candidate: it worked out that a phone at two device
 * pixels needed about 720 pixels, found no candidate between 600 and 1200,
 * and took the 1200px file. That file is two and a half times the size of
 * the 900px one, and it took the photograph off the first paint.
 */
const CANDIDATE_WIDTHS = [600, 900] as const

export type PhotoSize = keyof typeof SIZES

// The layout size of each photograph, used to tell the browser which
// candidate it needs. The hero sits in a grid column that is about 450 pixels
// wide on a desktop browser and fills the phone screen below that. The card
// and wide photographs sit in the same column. A wrong `sizes` makes the
// browser pick a larger file than it needs, and makes a preload disagree
// with the picture element, which costs the photograph twice.
const LAYOUT_SIZES: Record<PhotoSize, string> = {
  hero: '(max-width: 768px) 92vw, 450px',
  card: '(max-width: 768px) 92vw, 450px',
  wide: '(max-width: 768px) 92vw, 1200px',
}

export function GradedPhoto({
  name,
  alt,
  size = 'card',
  className = '',
  priority = false,
}: {
  name: string
  alt: string
  size?: PhotoSize
  className?: string
  priority?: boolean
}) {
  const { width, height } = SIZES[size]
  // The hero photograph is the largest contentful paint on the landing page,
  // so it loads eagerly and at high priority. Every other photograph is
  // part of the page's argument but sits below the fold, so it loads lazily
  // and never competes with the hero for bandwidth.
  //
  // The candidates are the two smaller files and the original, each named
  // with the width it really has.
  const avifSet = [
    ...CANDIDATE_WIDTHS.map(w => `/images/${name}${suffixFor(w, width)}.avif ${w}w`),
    `/images/${name}.avif ${width}w`,
  ].join(', ')
  const webpSet = [
    ...CANDIDATE_WIDTHS.map(w => `/images/${name}${suffixFor(w, width)}.webp ${w}w`),
    `/images/${name}.webp ${width}w`,
  ].join(', ')
  const sizes = LAYOUT_SIZES[size]
  // The `src` of the image element names the same file the preload on the
  // landing page names. The preload is started before the application has
  // rendered, and the browser can only reuse it if the element that asks for
  // the file later asks for the same one. A different `src` here made the
  // browser download the photograph a second time.
  return <picture className={`graded-photo ${className}`} data-photo={name}>
    <source type="image/avif" srcSet={avifSet} width={width} height={height} sizes={sizes} />
    <source type="image/webp" srcSet={webpSet} width={width} height={height} sizes={sizes} />
    <img
      src={`/images/${name}-sm.avif`}
      srcSet={avifSet}
      sizes={sizes}
      alt={alt}
      width={width}
      height={height}
      loading={priority ? 'eager' : 'lazy'}
      decoding="async"
      fetchPriority={priority ? 'high' : 'auto'}
      data-photo-loaded="pending"
    />
  </picture>
}

/**
 * The name suffix of the file written at the given width.
 *
 * A photograph whose original is already narrower than the candidate width
 * has no separate file for it: the build writes a copy under the candidate
 * name, so the `srcset` can name the same width twice without the browser
 * fetching two different files.
 */
function suffixFor(candidateWidth: number, originalWidth: number): string {
  if (candidateWidth >= originalWidth) return ''
  return candidateWidth === 600 ? '-sm' : '-md'
}
