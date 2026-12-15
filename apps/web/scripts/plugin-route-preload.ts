import type { Plugin } from 'vite'
import {
  NOT_FOUND_PAGE, PRIVATE_PAGE, PUBLIC_PAGES, SIGN_IN_PAGE, SIGN_UP_PAGE, seoHead, type PageSeo, type SeoLanguage,
} from '../src/seo/metadata.ts'

/**
 * Gives each route its own document, with that route's chunks preloaded.
 *
 * The application asks for a route's chunks in JavaScript, when the module
 * graph has been walked. On a slow connection that is late: the entry chunk
 * had to be downloaded and parsed first, and the entry chunk is the largest
 * file the browser fetches. The route's chunks were therefore requested
 * several hundred milliseconds after the document had arrived, even though
 * the browser's preload scanner could have asked for them while the document
 * was still being parsed.
 *
 * The preload scanner only reads the links that are in the document when it
 * is parsed. A link written by a script afterwards is an ordinary fetch hint,
 * and the module loader asks for the same file again, so the file is fetched
 * twice and the application's request is the one that waits.
 *
 * So the links are in the document itself. The document is written per route,
 * because the set of chunks a route needs is not known when the build runs.
 * Each route's document names only that route's chunks, which keeps the
 * landing page from paying for the app screens.
 *
 * The host serves the route's document for that route. A host that cannot do
 * that falls back to the root document, and the application still works: the
 * router asks for the chunks when it is created, as it always did.
 */

/**
 * The documents that are written, and the path each one answers.
 *
 * The first is the root document. The rest are named after the route they
 * answer, with the wildcard segment written out, because a file name cannot
 * hold a slash.
 */
const DOCUMENTS: { file: string; route: string; language?: SeoLanguage }[] = [
  { file: 'index.html', route: '/' },
  { file: 'index.bn.html', route: '/', language: 'bn' },
  { file: 'about.html', route: '/about' },
  { file: 'about.bn.html', route: '/about', language: 'bn' },
  // The workspace routes that have no document of their own (the study form
  // and the plan screen) and unknown addresses. Both carry `noindex`, and
  // neither preloads a route chunk.
  { file: 'app.html', route: '/app' },
  { file: '404.html', route: '/404' },
  { file: 'signin.html', route: '/signin' },
  { file: 'signup.html', route: '/signup' },
  { file: 'studies.html', route: '/studies' },
  { file: 'decisions.html', route: '/decisions' },
  { file: 'run-overview.html', route: '/runs/:runId' },
  { file: 'run-brief.html', route: '/runs/:runId/brief' },
  { file: 'run-evidence.html', route: '/runs/:runId/evidence' },
  { file: 'run-persona.html', route: '/runs/:runId/personas/:personaId' },
]

export function routeModulePreload(): Plugin {
  return {
    name: 'bebshax-route-module-preload',
    apply: 'build',
    enforce: 'post',
    generateBundle(_options, bundle) {
      // The file each module ended up in.
      //
      // The module ids in the bundle are absolute paths, and they differ
      // between machines and between Windows and Unix. The routes are
      // therefore matched on the part of the path that is the same
      // everywhere: the source file's path inside the project.
      const fileOf = new Map<string, string>()
      for (const [fileName, chunk] of Object.entries(bundle)) {
        if (chunk.type !== 'chunk') continue
        for (const moduleId of Object.keys(chunk.modules)) {
          const key = moduleId.replace(/\\/g, '/')
          const marker = key.lastIndexOf('/src/')
          const relative = marker >= 0 ? key.slice(marker + 1) : key
          if (!fileOf.has(relative)) fileOf.set(relative, fileName)
        }
      }

      const urlOf = (moduleId: string): string | undefined => {
        const fileName = fileOf.get(moduleId)
        if (!fileName) return undefined
        const chunk = bundle[fileName]
        if (chunk.type !== 'chunk') return undefined
        return chunk.fileName
      }

      // The chunks a file imports, from the import statements at the top of
      // the built file.
      //
      // A module preload fetches the file it names and nothing else. The
      // browser does not walk that file's own imports, so a chunk that
      // depends on the schema layer was fetched on its own, and the schema
      // layer arrived only after the application had run and asked for it.
      // The dependencies are therefore named in the preload list too.
      //
      // Both the static imports and the dynamic ones are read. A dynamic
      // import is a file the application asks for when it needs it, and the
      // dialog primitive is one of those: the app shell opens a dialog on
      // the first tap of the role switcher, and the file was still on the
      // wire at that moment.
      const dependenciesOf = (fileName: string): string[] => {
        const chunk = bundle[fileName]
        if (chunk.type !== 'chunk') return []
        const found: string[] = []
        const pattern = /(?:\bfrom|import)\(?["']\.\/([^"']+\.js)["']/g
        let match: RegExpExecArray | null
        while ((match = pattern.exec(chunk.code)) !== null) {
          // The import names a file beside the importing one. The url of
          // that file is the directory of the importing file plus the name.
          const directory = fileName.includes('/') ? fileName.slice(0, fileName.lastIndexOf('/')) : ''
          const url = directory ? `${directory}/${match[1]}` : match[1]
          if (!found.includes(url)) found.push(url)
        }
        return found
      }

      /** The chunks a route needs, with the dependencies of each. */
      const chunksFor = (route: string): string[] => {
        // The entry chunk is the document's own script. It is loaded already,
        // and preloading it asks for the same file twice.
        const entryFile = Object.entries(bundle).find(([, chunk]) =>
          chunk.type === 'chunk' && chunk.isEntry)?.[0]
        // The list is kept in three parts, and the parts are joined at the
        // end. The order of the list matters more than the order of the
        // graph.
        //
        // A browser holds six connections per host over HTTP/1.1, so only the
        // first handful of the links in the document are asked for at once.
        // Everything after them waits for a slot.
        //
        // The first part is the entry chunk's own imports. The entry chunk
        // cannot be evaluated until they have arrived, so they are the files
        // that decide when the application starts running at all. They used to
        // be named last, because the bundler had already named them and the
        // route's own links were written next to the script tag. The result
        // was that the router's own chunk, which is thirty-three kilobytes,
        // waited behind eleven other files, and the entry chunk sat on the
        // connection doing nothing for a hundred and forty milliseconds.
        //
        // The adapter is what the app screens cannot do without: they cannot
        // ask for the session, the run record or the brief until the adapter
        // has arrived and been evaluated. The schema library sits behind the
        // adapter, and the contract layer sits behind the schema library. So
        // those three are named first, and the route's own chunk follows.
        //
        // The result is the same set of files, asked for in the order that
        // gets the page painted soonest.
        const api: string[] = []
        const routeChunk: string[] = []
        const entryImports: string[] = []
        const seen = new Set<string>()
        const addTo = (list: string[], moduleId: string) => {
          const url = urlOf(moduleId)
          if (!url || url === entryFile) return
          const walk = (file: string) => {
            if (file === entryFile || seen.has(file)) return
            seen.add(file)
            list.push(file)
            // The walk is recursive. The schema layer sits behind the
            // adapter, and the schema library sits behind the schema layer,
            // so a walk that stopped after one step left both of them to be
            // asked for at run time, after the application had already
            // rendered.
            for (const dependency of dependenciesOf(file)) walk(dependency)
          }
          walk(url)
        }
        // The entry chunk's own imports.
        //
        // The entry chunk cannot be evaluated until these have arrived, so
        // they decide when the application starts running. They are added
        // without the entry chunk itself, which the document names already.
        const addEntryImports = (list: string[]) => {
          if (!entryFile) return
          const walk = (file: string) => {
            if (file === entryFile || seen.has(file)) return
            seen.add(file)
            list.push(file)
            for (const dependency of dependenciesOf(file)) walk(dependency)
          }
          for (const dependency of dependenciesOf(entryFile)) walk(dependency)
        }
        // The entry chunk's own imports come first on every route.
        //
        // The walk claims every file it reaches, so this has to run before
        // the route's own chunks are walked. The route's chunks depend on the
        // same shared files, and a walk that ran first would claim them for
        // the route and leave the entry chunk's list empty.
        addEntryImports(entryImports)
        if (route === '/studies') addTo(routeChunk, 'src/pages/studies.tsx')
        else if (route === '/decisions') addTo(routeChunk, 'src/pages/decisions.tsx')
        // The marketing pages are their own module, so that the app screens
        // do not carry the landing page's photographs, its typeface or its
        // long-form copy.
        else if (route === '/' || route === '/about') addTo(routeChunk, 'src/pages-marketing.tsx')
        else if (route === '/signin' || route === '/signup') addTo(routeChunk, 'src/pages/auth.tsx')
        else if (route.startsWith('/runs')) {
          addTo(routeChunk, 'src/pages/run-layout.tsx')
          if (route.endsWith('/brief')) addTo(routeChunk, 'src/pages/run-brief.tsx')
          else if (route.endsWith('/evidence')) addTo(routeChunk, 'src/pages/run-evidence.tsx')
          else if (route.includes('/personas/')) addTo(routeChunk, 'src/pages/run-persona.tsx')
          else addTo(routeChunk, 'src/pages/run-overview.tsx')
        } else return []
        // The marketing pages never call the API. Asking for the adapter
        // there spends the first seconds of a slow connection on bytes the
        // page never uses, and those bytes are taken from the photograph that
        // is the landing page's largest contentful paint.
        if (['/', '/about', '/signin', '/signup'].includes(route)) return [...entryImports, ...routeChunk]
        // The app screens cannot ask for anything until the adapter has
        // arrived, and the adapter needs the schema layer.
        addTo(api, 'src/api/adapters.ts')
        addTo(routeChunk, 'src/pages/route-skeleton.tsx')
        return [...entryImports, ...api, ...routeChunk]
      }

      const htmlChunk = bundle['index.html']
      if (!htmlChunk || htmlChunk.type !== 'asset') return
      const rootHtml = String(htmlChunk.source)

      /**
       * The images and typefaces a route needs before it can paint.
       *
       * A link written into the document is read by the parser, so the
       * request starts while the document is still arriving. A link added by
       * a script starts only when the script has run, which is after the
       * browser has already spent the first part of a slow connection on
       * the document and the bundle.
       *
       * The photograph carries an `imagesrcset` so the browser picks the
       * candidate that covers the screen it is drawing on: the 600 pixel
       * file for a phone at one device pixel per CSS pixel, the 900 pixel
       * file for a phone at two, and the full file for a desktop browser.
       * The `href` names the middle candidate, because a preload with only
       * an `imagesrcset` and no `href` is started but cannot be matched to
       * the picture element that asks for the file later, and the browser
       * then downloads it a second time.
       */
      const assetPreloadsFor = (route: string): string[] => {
        // Every route is set in Geist, and the body text is the largest
        // contentful paint on all four measured routes. Only that face is
        // preloaded.
        //
        // The two faces that are not preloaded are declared `font-display:
        // optional` in the stylesheet, which means the browser keeps the
        // fallback if the face is not ready within its short block period.
        // JetBrains Mono sets numerals and identifiers, and the brand face
        // sets the single letter of the wordmark. Neither is ever the largest
        // contentful paint, so a preload for either only spends the first
        // second of the connection on bytes the page will not show. A preload
        // for a face that is declared `optional` is worse than useless: it
        // delays the bundle that the page actually needs, and the face still
        // loses the race it was preloaded for.
        const body = '<link rel="preload" as="font" type="font/woff2" crossorigin href="/fonts/geist-latin.woff2">'
        if (route !== '/' && route !== '/about') return [body]
        return [
          body,
          '<link rel="preload" as="image" type="image/avif" href="/images/shop-counter-md.avif"'
            + ' imagesrcset="/images/shop-counter-sm.avif 600w, /images/shop-counter-md.avif 900w,'
            + ' /images/shop-counter.avif 1200w" imagesizes="(max-width: 768px) 92vw, 450px">',
          '<link rel="preload" as="font" type="font/woff2" crossorigin href="/fonts/instrument-serif-italic-latin.woff2">',
        ]
      }

      /** The search metadata of a document: public pages are indexable, the rest are not. */
      const seoFor = (route: string): PageSeo => {
        if (route === '/' || route === '/about') return PUBLIC_PAGES[route]
        if (route === '/signin') return SIGN_IN_PAGE
        if (route === '/signup') return SIGN_UP_PAGE
        if (route === '/404') return NOT_FOUND_PAGE
        return PRIVATE_PAGE
      }

      for (const document of DOCUMENTS) {
        const files = chunksFor(document.route)
        // Every route gets a document, even the ones whose chunks are all in
        // the entry chunk. The host serves the document for the route, and a
        // route without one is a route that the host answers with a missing
        // file.
        // The links carry the same `crossorigin` attribute as the ones the
        // bundler writes for the entry chunk's own imports. A preload and a
        // module request are only the same fetch when their credentials
        // modes match, and the bundler's mode is the anonymous one.
        //
        // A chunk can be reached by more than one path, so the list is made
        // unique and no file is named twice.
        const unique = [...new Set(files)]
        const links = unique.map(file => `<link rel="modulepreload" crossorigin href="/${file}">`).join('')

        // The bundler's own links for the entry chunk's imports are taken out
        // of the document.
        //
        // The bundler writes them after the script tag, and the links this
        // plugin writes go in between. The order of the links in the document
        // is the order the browser asks for them, and only the first handful
        // are asked for at once, so a file named in both places is asked for
        // twice and the second copy waits for a slot that the first copy has
        // already used.
        const named = new Set(unique.map(file => `/${file.replace(/^\/+/, '')}`))
        for (const file of unique) named.add(`/assets/${file.replace(/^\/+/, '').replace(/^assets\//, '')}`)
        const withoutBundlerLinks = rootHtml.replace(
          /<link rel="modulepreload"[^>]*href="\/assets\/[^"]+">/g,
          (tag) => {
            const href = /href="([^"]+)"/.exec(tag)?.[1]
            return href && named.has(href) ? '' : tag
          },
        )
        const assets = assetPreloadsFor(document.route).join('')
        // The route's own links are written before the bundler's links for the
        // entry chunk.
        //
        // A browser holds six connections per host over HTTP/1.1, so the
        // first six requests in the document are the ones that travel at
        // once and the rest wait for a slot. The bundler's links name the
        // entry chunk's own dependencies: the runtime, the query client, the
        // icons and the shared vendor chunks. Those are needed before the
        // entry chunk can run at all, so they are worth a slot, but they are
        // not needed before the *route* can ask for its data.
        //
        // The route's links name the adapter, the contract and the schema
        // library, and the route's own chunk. The app screens cannot ask for
        // the session, the run record or the brief until the adapter has
        // arrived and been evaluated, so those links are the ones that decide
        // when the first request leaves.
        //
        // Writing them first gives them the first slots. The set of files is
        // the same as before; only the order changed.
        const language = document.language ?? 'en'
        const html = withoutBundlerLinks
          .replace(/<!-- seo:start -->[\s\S]*?<!-- seo:end -->/, seoHead(seoFor(document.route), language))
          .replace('<html lang="en">', `<html lang="${language}">`)
          .replace('</head>', `${assets}</head>`)
          .replace(/(<script type="module"[^>]*src="\/assets\/[^"]+"><\/script>)/, `$1${links}`)
        if (document.file === htmlChunk.fileName) {
          htmlChunk.source = html
        } else {
          this.emitFile({ type: 'asset', fileName: document.file, source: html })
        }
      }
    },
  }
}
