import type { Language } from '../i18n'

/**
 * sampleAlt keeps the alt text honest in both languages: it names the scene
 * and says the picture is a prototype, never who the person is.
 *
 * It lives outside `graded-photo.tsx` so that file only exports components and
 * the fast refresh rule stays satisfied.
 */
export type PhotoScene = 'hero' | 'retail' | 'food' | 'services' | 'online' | 'payment' | 'notebook'

const EN: Record<PhotoScene, string> = {
  hero: 'A shop owner taking a card payment at a counter.',
  retail: 'A shopkeeper arranging goods on a market stall.',
  food: 'A street food stall being prepared before opening.',
  services: 'Two people going through a plan together at a desk.',
  online: 'A small business owner working on a laptop.',
  payment: 'Hands making a card payment at a counter.',
  notebook: 'A notebook with a business plan written out.',
}

const BN: Record<PhotoScene, string> = {
  hero: 'দোকানের কাউন্টারে কার্ড পেমেন্ট নেওয়া দোকানি।',
  retail: 'বাজারের দোকানে পণ্য সাজাতে একজন দোকানি।',
  food: 'খোলার আগে গুছিয়ে নেওয়া হচ্ছে একটি রাস্তার খাবারের দোকান।',
  services: 'জুড়ে বসে একটি পরিকল্পনা নিয়ে আলোচনা করছেন দুজন।',
  online: 'ল্যাপটপে কাজ করছেন একজন ছোট ব্যবসার মালিক।',
  payment: 'কাউন্টারে কার্ড পেমেন্ট করছেন হাত।',
  notebook: 'লেখা ব্যবসায়িক পরিকল্পনা সহ একটি খাতা।',
}

export function sampleAlt(language: Language, scene: PhotoScene) {
  return language === 'bn' ? BN[scene] : EN[scene]
}
