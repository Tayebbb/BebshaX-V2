/**
 * The Bangla strings for the application chrome.
 *
 * The English counterpart is `app-messages-en.ts`. The two tables carry the
 * same key set; `scripts/check-i18n-keys.py` proves it, so a reader never
 * sees a raw key.
 *
 * These strings are fetched on demand, alongside the other Bangla modules.
 */

export const appMessagesBn = {
  // Brand.
  'brand.name': 'বেবশাX',
  'brand.tagline': 'উদ্ধৃত উৎসসহ সিদ্ধান্তে সহায়তা',
  'brand.mark': 'ব',

  // Shell navigation.
  'nav.product': 'প্রোডাক্ট',
  'nav.method': 'পদ্ধতি',
  'nav.skipToContent': 'মূল অংশে যান',
  'nav.menu': 'নেভিগেশন মেনু খুলুন',
  'nav.closeMenu': 'নেভিগেশন মেনু বন্ধ করুন',

  // Application navigation.
  'app.primaryNav': 'প্রধান নেভিগেশন',
  'app.today': 'আজ',
  'app.decisions': 'সিদ্ধান্ত',
  'app.analysis': 'এই বিশ্লেষণ',
  'app.runs': 'বিশ্লেষণ',
  'app.evidence': 'উৎস',
  'app.howItWorks': 'কীভাবে কাজ করে',
  'app.documentTitle': 'বেবশাX — সিদ্ধান্তে সহায়তা',

  // Shell footer and breadcrumbs.
  'marketing.footer': 'সিদ্ধান্তে সহায়তা, চাহিদা মাপা নয়।',
  'marketing.footerNav': 'আরও তথ্য',
  'breadcrumbs.workspace': 'ওয়ার্কস্পেস',

  // Workspaces.
  'workspace.mock.personal': 'প্রতিষ্ঠাতার স্যান্ডবক্স',
  'workspace.mock.demo': 'ডেমো',

  // Actions.
  'action.newStudy': 'নতুন সিদ্ধান্ত',

  // Role switcher.
  'role.label': 'ভূমিকা',
  'role.visitor': 'দর্শক',
  'role.founder': 'প্রতিষ্ঠাতা',
  'role.judge': 'বিচারক',

  // Appearance and language.
  'theme.toggle': 'থিম বদলান',
  'language.toggle': 'ভাষা বদলান',
  'language.short.en': 'EN',
  'language.short.bn': 'বাং',

  // Prototype disclosure.
  'prototype.label': 'প্রোটোটাইপ ডেটা',

  // Claim stamps.
  'claim.evidence': 'উৎস',
  'claim.synthetic': 'সিন্থেটিক',
  'claim.alarm': 'সতর্কতা',
  'claim.assumption': 'অনুমান',

  // Today.
  'today.title': 'আজ',
  'today.subtitle': 'যেখানে ছিলেন সেখান থেকে শুরু করুন, অথবা নতুন কিছু শুরু করুন।',
  'today.continue.title': 'চালিয়ে যান',
  'today.continue.help': 'এই সিদ্ধান্তটি শেষ হতে আর একটি ধাপ বাকি।',
  'today.recent.title': 'সাম্প্রতিক সিদ্ধান্ত',
  'today.recent.help': 'আপনি সাম্প্রতিকতম যে তিনটি সিদ্ধান্ত নিয়ে কাজ করেছেন।',
  'today.empty.title': 'আপনার প্রথম সিদ্ধান্ত শুরু করুন',
  'today.empty.help': 'একটি ব্যবসায়িক পছন্দের নাম দিন, সর্বোচ্চ তিনটি বিকল্প তুলনা করুন, তারপর সারসংক্ষেপ পড়ুন।',
  'today.sample.label': 'একটি নমুনা সিদ্ধান্ত দেখুন',
  'today.sample.help': 'প্রকাশিত সারসংক্ষেপসহ প্রি-ফিল করা একটি প্রোটোটাইপ সিদ্ধান্ত খুলুন।',

  // Decisions.
  'decisions.title': 'সিদ্ধান্ত',
  'decisions.subtitle': 'এই ওয়ার্কস্পেসের সব সিদ্ধান্ত, নতুনগুলো আগে।',
  'decisions.count': 'এই ওয়ার্কস্পেসের সিদ্ধান্ত',
  'decisions.viewAll': 'সব সিদ্ধান্ত দেখুন',
  'decisions.empty.title': 'এখনো কোনো সিদ্ধান্ত নেই',
  'decisions.empty.help': 'আজ থেকে শুরু করুন, অথবা প্রবাহ দেখতে নমুনাটি খুলুন।',
} as const
