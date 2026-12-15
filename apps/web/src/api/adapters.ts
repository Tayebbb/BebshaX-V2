/**
 * The API adapters, in one module.
 *
 * The mock adapter and the HTTP adapter used to be two separate modules, and
 * each was imported on demand. That meant the download of the adapter could
 * not start until the module graph had been walked to the importer, which on
 * a throttled processor put the adapter's arrival four hundred milliseconds
 * after the entry chunk had finished downloading. The app screens were
 * waiting for the adapter before they could ask for anything, so that time
 * was on their critical path.
 *
 * The two adapters are now reachable from one module, so a single import
 * starts the download of both. Only the one that matches the configured mode
 * is built; the other is never run.
 */
export { createMockAdapter } from './mock-adapter.ts'
export { createHttpAdapter } from './http-adapter.ts'
