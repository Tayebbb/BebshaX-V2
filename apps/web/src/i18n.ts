import { integrationEn } from './integration-messages-en'
import { studyMessagesEn } from './study-messages-en'
import { runMessagesEn } from './run-messages-en'
import { journeyMessagesEn } from './journey-messages-en'
import { landingMessagesEn } from './landing-messages-en'
import { appMessagesEn } from './app-messages-en'

export type Language = 'en' | 'bn'

/**
 * The English strings are in the main bundle, because every route is set in
 * English until the reader asks for another language.
 */
export const englishMessages = {
  ...integrationEn,
  ...studyMessagesEn,
  ...runMessagesEn,
  ...journeyMessagesEn,
  ...landingMessagesEn,
  ...appMessagesEn,
} as const

export type MessageKey = keyof typeof englishMessages

/**
 * A key the translator accepts.
 *
 * The known keys are offered first, so a caller that types a key gets the
 * completion. The rest is accepted for the marketing keys, which live in a
 * module the main bundle does not name.
 */

/**
 * The Bangla strings are loaded on demand.
 *
 * They used to sit in the main bundle next to the English ones, and they are
 * about half the size of the English set. A reader who never asks for Bangla
 * never needed them, and on a slow connection those bytes are taken from the
 * code that paints the page.
 *
 * The import is static inside the function so that the bundler can put the
 * strings in their own chunk and fetch it in one request.
 */
/**
 * The Bangla strings.
 *
 * They are a plain record rather than one keyed by the known keys, because
 * the set has the marketing keys as well and the main bundle does not name
 * the module they come from.
 */
export type BanglaMessages = Record<MessageKey, string>
let bangla: BanglaMessages | undefined

export async function loadBangla(): Promise<BanglaMessages> {
  if (bangla) return bangla
  const [integration, studyMessages, runMessages, journeyMessages, landingMessages, appMessages] = await Promise.all([
    import('./integration-messages-bn'),
    import('./study-messages-bn'),
    import('./run-messages-bn'),
    import('./journey-messages-bn'),
    import('./landing-messages-bn'),
    import('./app-messages-bn'),
  ])
  bangla = {
    ...integration.integrationBn,
    ...studyMessages.studyMessagesBn,
    ...runMessages.runMessagesBn,
    ...journeyMessages.journeyMessagesBn,
    ...landingMessages.landingMessagesBn,
    ...appMessages.appMessagesBn,
  } as unknown as BanglaMessages
  return bangla
}

/**
 * The translator falls back to English for any string the Bangla set does not
 * carry. That keeps the page readable while the Bangla strings are still on
 * the wire, and it keeps the two sets from drifting apart silently.
 */
export function createTranslator(language: Language, banglaMessages?: BanglaMessages) {
  return (key: MessageKey) =>
    language === 'bn' && banglaMessages
      ? banglaMessages[key] ?? englishMessages[key]
      : englishMessages[key]
}

/** The messages for a language, for the rare caller that needs the whole set. */
export function messagesFor(language: Language, banglaMessages?: BanglaMessages) {
  return language === 'bn' && banglaMessages ? banglaMessages : englishMessages
}
