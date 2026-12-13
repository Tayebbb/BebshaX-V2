import type { Language } from '../i18n'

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

export type PhotoSize = keyof typeof SIZES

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
  // The use-case photos are part of the page's argument, not decoration, so
  // they load eagerly. A lazy image below the fold never paints in a
  // full-page capture, and a visitor who scrolls fast never sees it.
  return <picture className={`graded-photo ${className}`} data-photo={name}>
    <source type="image/avif" srcSet={`/images/${name}.avif`} width={width} height={height} />
    <source type="image/webp" srcSet={`/images/${name}.webp`} width={width} height={height} />
    <img
      src={`/images/${name}.webp`}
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
 * sampleAlt keeps the alt text honest in both languages: it names the scene
 * and says the picture is a prototype, never who the person is.
 */
export function sampleAlt(language: Language, scene: 'hero' | 'retail' | 'food' | 'services' | 'online' | 'payment' | 'notebook') {
  const en: Record<typeof scene, string> = {
    hero: 'A shop owner taking a card payment at a counter.',
    retail: 'A shopkeeper arranging goods on a market stall.',
    food: 'A street food stall being prepared before opening.',
    services: 'Two people going through a plan together at a desk.',
    online: 'A small business owner working on a laptop.',
    payment: 'Hands making a card payment at a counter.',
    notebook: 'A notebook with a business plan written out.',
  }
  const bn: Record<typeof scene, string> = {
    hero: 'দোকানের কাউন্টারে কার্ড পেমেন্ট নেওয়া দোকানি।',
    retail: 'বাজারের দোকানে পণ্য সাজাতে একজন দোকানি।',
    food: 'খোলার আগে গুছিয়ে নেওয়া হচ্ছে একটি রাস্তার খাবারের দোকান।',
    services: 'জুড়ে বসে একটি পরিকল্পনা নিয়ে আলোচনা করছেন দুজন।',
    online: 'ল্যাপটপে কাজ করছেন একজন ছোট ব্যবসার মালিক।',
    payment: 'কাউন্টারে কার্ড পেমেন্ট করছেন হাত।',
    notebook: 'লেখা ব্যবসায়িক পরিকল্পনা সহ একটি খাতা।',
  }
  return language === 'bn' ? bn[scene] : en[scene]
}
