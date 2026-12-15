/**
 * The English strings for the application chrome.
 *
 * These are the labels that appear around the workspace rather than inside a
 * decision: the brand mark, the primary navigation, the role switcher, the
 * theme and language controls, and the shell headings.
 *
 * They live in their own module, separate from the landing copy, so that the
 * entry bundle carries only the strings a signed-in reader can see. The
 * landing strings sit in `landing-messages-en.ts`, which is fetched by the
 * marketing routes.
 *
 * The Bangla counterpart is `app-messages-bn.ts`; the two tables carry the
 * same key set, and `scripts/check-i18n-keys.py` proves it.
 */

export const appMessagesEn = {
  // Brand.
  'brand.name': 'BebshaX',
  'brand.tagline': 'Decision support, with cited sources',
  'brand.mark': 'ব',

  // Shell navigation.
  'nav.product': 'Product',
  'nav.method': 'Method',
  'nav.skipToContent': 'Skip to content',
  'nav.menu': 'Open navigation menu',
  'nav.closeMenu': 'Close navigation menu',

  // Application navigation.
  'app.primaryNav': 'Main navigation',
  'app.today': 'Today',
  'app.decisions': 'Decisions',
  'app.analysis': 'This analysis',
  'app.runs': 'Analysis',
  'app.evidence': 'Sources',
  'app.howItWorks': 'How it works',
  'app.documentTitle': 'BebshaX — Decision support',

  // Shell footer and breadcrumbs.
  'marketing.footer': 'Decision support, not demand measurement.',
  'marketing.footerNav': 'More information',
  'breadcrumbs.workspace': 'Workspace',

  // Workspaces.
  'workspace.mock.personal': 'Founder sandbox',
  'workspace.mock.demo': 'Demo',

  // Actions.
  'action.newStudy': 'New decision',

  // Role switcher.
  'role.label': 'Role',
  'role.visitor': 'Visitor',
  'role.founder': 'Founder',
  'role.judge': 'Judge',

  // Appearance and language.
  'theme.toggle': 'Toggle theme',
  'language.toggle': 'Change language',
  'language.short.en': 'EN',
  'language.short.bn': 'বাং',

  // Prototype disclosure.
  'prototype.label': 'Prototype data',

  // Claim stamps.
  'claim.evidence': 'Sources',
  'claim.synthetic': 'Synthetic',
  'claim.alarm': 'Alarm',
  'claim.assumption': 'Assumption',

  // Today.
  'today.title': 'Today',
  'today.subtitle': 'Pick up where you left off, or start something new.',
  'today.continue.title': 'Continue',
  'today.continue.help': 'This decision is one step away from finishing.',
  'today.recent.title': 'Recent decisions',
  'today.recent.help': 'The three decisions you touched most recently.',
  'today.empty.title': 'Start your first decision',
  'today.empty.help': 'Name a business choice, compare up to three options, and read the brief.',
  'today.sample.label': 'Try a sample decision',
  'today.sample.help': 'Open a pre-filled prototype decision with a published brief.',

  // Decisions.
  'decisions.title': 'Decisions',
  'decisions.subtitle': 'Every decision in this workspace, newest first.',
  'decisions.count': 'Decisions in this workspace',
  'decisions.viewAll': 'See all decisions',
  'decisions.empty.title': 'No decisions yet',
  'decisions.empty.help': 'Start one from Today, or open the sample to see the flow.',
} as const
