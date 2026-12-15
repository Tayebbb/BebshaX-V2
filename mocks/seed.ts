import type { Language, PersonaPack, StudyCreate, User, Workspace } from '../apps/web/src/api/contract/index.ts'

// ASSUMPTION(A-014, docs/ARCHITECTURE Mock and replay). All fixtures are authored simulation.
export const createdAt = '2026-12-11T09:00:00.000Z'
export const founder = { id: 'usr_Founder', firebase_uid: 'mock-founder', email: 'founder@example.test', created_at: createdAt } satisfies User
export const judge = { id: 'usr_Judge', firebase_uid: 'mock-judge', email: 'judge@example.test', created_at: createdAt } satisfies User
export const personal = {
  id: 'ws_Personal', owner_user_id: founder.id, kind: 'PERSONAL', name: 'Founder sandbox', created_at: createdAt,
} satisfies Workspace
export const demo = { id: 'ws_Demo', owner_user_id: null, kind: 'DEMO', name: 'Demo', created_at: createdAt } satisfies Workspace

export const packs: Record<Language, PersonaPack> = Object.fromEntries(
  (['en', 'bn'] as const).map(lang => [lang, {
    id: 'pk_PrototypeBengali', version: '1', dataset_revision: 'authored-fixture-v1',
    manifest: {
      dataset: lang === 'bn' ? 'প্রোটোটাইপের কল্পিত পারসোনা' : 'Authored prototype personas',
      dataset_url: 'https://example.test/prototype-personas',
      license: 'Project fixture',
      attribution: lang === 'bn' ? 'বেবশাএক্সের জন্য লেখা কল্পিত চরিত্র।' : 'Fictional profiles authored for BebshaX.',
      modification_notice: lang === 'bn' ? 'নমুনাটি কোনো জরিপ বা নিমোট্রন ডেটাসেট থেকে নেওয়া হয়নি।'
        : 'These profiles were authored for the prototype. Live packs carry their own dataset attribution.',
      region_label: lang === 'bn' ? 'ভারতের বাংলাভাষী অঞ্চলের কল্পিত প্রক্সি' : 'Fictional Bengali-speaking India proxy',
      proxy_for: lang === 'bn' ? 'বাংলাদেশ' : 'Bangladesh',
      manifest_hash: 'prototype-v1',
    },
    uri: 'mock://persona-packs/prototype-bengali', active: true, created_at: createdAt,
  } satisfies PersonaPack]),
) as Record<Language, PersonaPack>

export const studyInputs = {
  en: {
    lang: 'en', title: 'Mirpur office lunch pickup',
    decision_question: 'Should a Mirpur lunch service test a pay-per-pickup price before offering a five-day lunch pass?',
    context: 'Fictional founder scenario. One pickup counter in Mirpur 10, open during a 45-minute lunch break.',
    market: { region: 'Bangladesh', age_min: 23, age_max: 45, occupation_keywords: ['office worker', 'shop assistant'] },
    scenarios: [
      { label: 'Single pickup', description: 'Reserve a rice-and-dal lunch for BDT 130 and pay on pickup.' },
      { label: 'Five-day pass', description: 'Prepay BDT 600 for five weekday lunches at the same counter.' },
    ],
  },
  bn: {
    lang: 'bn', title: 'রাজশাহীতে আমের বাক্স সংগ্রহ',
    decision_question: 'রাজশাহীর আমের বাক্সের জন্য নির্দিষ্ট সংগ্রহের সময়, নাকি দুই ঘণ্টার সময়সীমা আগে পরীক্ষা করা উচিত?',
    context: 'কাল্পনিক উদ্যোগ। উপশহরের একটি দোকান থেকে শুক্রবার চার কেজির আমের বাক্স সংগ্রহ করা যাবে।',
    market: { region: 'Bangladesh', age_min: 25, age_max: 55, occupation_keywords: ['শিক্ষক', 'দোকানকর্মী'] },
    scenarios: [
      { label: 'নির্দিষ্ট সময়', description: 'শুক্রবার দুপুর বারোটায় বাক্স সংগ্রহ।' },
      { label: 'দুই ঘণ্টার সময়সীমা', description: 'শুক্রবার বারোটা থেকে দুইটার মধ্যে বাক্স সংগ্রহ।' },
    ],
  },
} satisfies Record<Language, StudyCreate>

export const copy = {
  en: {
    sourceTitle: 'Prototype pickup-counter operating note',
    sourceText: 'Fictional operating note. The counter holds reservations for 15 minutes before releasing them to walk-ins.',
    hypothesis: 'A smaller initial commitment may reduce scheduling concerns.',
    question: 'How practical would this pickup arrangement be for you?',
    paraphrase: 'How easily could you fit this pickup arrangement into your day?',
    query: 'pickup reservation and weekday scheduling',
    probe: 'What would make it difficult to reach the pickup counter?',
    disclaimer: 'Prototype data. Fictional evidence and simulated personas. Bengali-speaking India is a proxy for Bangladesh. Decision support only.',
    assumption: 'Customers can reach the collection point during the advertised hours.',
    validation: 'Ask five prospective customers to describe their actual trip to the collection point.',
    notes: 'My shift ends at one. I would need someone else to collect it if my shift runs late.',
    failure: 'The simulation reached its configured budget before verification.',
    occupations: ['Office assistant', 'Shop supervisor', 'School clerk', 'Courier dispatcher', 'Retail cashier', 'Print technician', 'Field coordinator', 'Receptionist'],
  },
  bn: {
    sourceTitle: 'প্রোটোটাইপ সংগ্রহকেন্দ্রের পরিচালনা নোট',
    sourceText: 'কাল্পনিক পরিচালনা নোট। বুকিংয়ের বাক্স পনেরো মিনিট অপেক্ষার পর অন্য ক্রেতার জন্য ছেড়ে দেওয়া হয়।',
    hypothesis: 'সময়ের নমনীয়তা সংগ্রহের ঝামেলা কমাতে পারে।',
    question: 'এই ব্যবস্থায় বাক্স সংগ্রহ করা আপনার জন্য কতটা সুবিধাজনক?',
    paraphrase: 'আপনার দিনের কাজের মধ্যে এই সংগ্রহের ব্যবস্থা কতটা মানিয়ে যাবে?',
    query: 'আমের বাক্স বুকিং ও সংগ্রহের সময়',
    probe: 'দোকানে এসে বাক্স সংগ্রহ করতে কী বাধা হতে পারে?',
    disclaimer: 'প্রোটোটাইপ ডেটা। প্রমাণ কাল্পনিক এবং পারসোনা অনুকরণভিত্তিক। ভারতের বাংলাভাষী অঞ্চল বাংলাদেশের প্রক্সি। শুধু সিদ্ধান্তে সহায়তার জন্য।',
    assumption: 'ক্রেতারা ঘোষিত সময়ের মধ্যে সংগ্রহকেন্দ্রে পৌঁছাতে পারবেন।',
    validation: 'পাঁচজন সম্ভাব্য ক্রেতাকে সংগ্রহকেন্দ্রে পৌঁছানোর বাস্তব পরিকল্পনা বলতে বলুন।',
    notes: 'আমার কাজ একটা পর্যন্ত। দেরি হলে অন্য কাউকে বাক্সটি আনতে বলতে হবে।',
    failure: 'যাচাইয়ের আগে অনুকরণের নির্ধারিত বাজেট শেষ হয়েছে।',
    occupations: ['অফিস সহকারী', 'দোকান তত্ত্বাবধায়ক', 'বিদ্যালয়ের কেরানি', 'কুরিয়ার সমন্বয়কারী', 'দোকানের হিসাবরক্ষক', 'মুদ্রণ কর্মী', 'মাঠ সমন্বয়কারী', 'অভ্যর্থনা কর্মী'],
  },
} as const
