import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'
import { fileURLToPath } from 'node:url'
import { routeModulePreload } from './scripts/plugin-route-preload.ts'

// React Router publishes two builds. Its export map only names the
// development one, so a bundler that follows the map ships the development
// build to production. That build carries the warnings, the invariant
// messages and the readable names that the production build strips out, and
// it is the larger of the two.
//
// The production build is named directly here. The alias is applied to the
// production build only, because the development build is the better one to
// develop against: its messages name the function that failed.
const reactRouterProduction = fileURLToPath(new URL('./node_modules/react-router/dist/production', import.meta.url))

export default defineConfig(({ command }) => ({
  plugins: [react(), ...(command === 'build' ? [routeModulePreload()] : [])],
  resolve: {
    alias: command === 'build'
      ? [
          { find: /^react-router$/, replacement: `${reactRouterProduction}/index.mjs` },
          { find: /^react-router\/dom$/, replacement: `${reactRouterProduction}/dom-export.mjs` },
        ]
      : [],
  },
  build: {
    rolldownOptions: {
      output: {
        codeSplitting: {
          // Zod and TanStack Query are separate vendors with no shared code.
          // Keeping them in one chunk meant that anything touching either
          // pulled in both, so the landing page loaded the whole schema layer
          // with its query client.
          groups: [
            { name: 'zod', test: /[\\/]node_modules[\\/]zod[\\/]/ },
            { name: 'query', test: /[\\/]node_modules[\\/]@tanstack[\\/]/ },
            // Lucide ships one file per icon, and the bundler gave each icon
            // its own chunk. On the brief route twelve of the twenty-two
            // chunks were under five kilobytes, most of them single icons.
            //
            // A browser holds six connections per host, so every tiny chunk
            // took a connection slot away from the chunks that carry real
            // work, and the schema layer waited behind them. One chunk for
            // the icons frees those slots.
            { name: 'icons', test: /[\\/]node_modules[\\/]lucide-react[\\/]/ },
          ],
        },
      },
    },
  },
}))
