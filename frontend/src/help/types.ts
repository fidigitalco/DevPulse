/**
 * Content of the in-app help: the guided tour, the per-page help and the Help page (setup steps,
 * where every key comes from and where it goes, server settings, FAQ).
 *
 * It lives outside the UI dictionaries because it is long-form text. English is the source;
 * a language without its own help file falls back to English (see `./index.ts`).
 */

/** One place a page's numbers come from, and what it takes to switch it on. */
export interface DataSource {
  /** The provider or mechanism, e.g. "App Store Connect" or "DevPulse SDK". */
  source: string
  /** The keys, IDs or code it needs. */
  needs: string
  /** Where to get them. */
  whereGet: string
  /** Where to put them in DevPulse (or in your app / server). */
  whereAdd: string
}

export interface PageHelp {
  /** Route path, as in App.tsx ('/' for the dashboard). */
  path: string
  title: string
  /** What the page is for, in one or two sentences. */
  what: string
  /** What is on it. */
  contains: string[]
  /** Where its data comes from. */
  data: DataSource[]
  /** The page is part of the Pro plan. */
  pro?: boolean
}

/** A provider key: what it unlocks, what to collect, where to get it and where to paste it. */
export interface Credential {
  id: string
  name: string
  /** Pages it fills. */
  feeds: string
  /** The values the form asks for. */
  needs: string[]
  /** Step by step, where to get them. */
  steps: string[]
  /** Where to paste them in DevPulse. */
  whereAdd: string
  note?: string
  docsUrl?: string
}

export interface EnvVar {
  name: string
  purpose: string
  example?: string
}

export interface FaqItem {
  q: string
  a: string
  /** Optional code or command shown under the answer. */
  code?: string
}

export interface TourStep {
  /** `data-tour` value of the element to highlight. Without one (or when it is hidden), the step is centred. */
  target?: string
  title: string
  body: string
}

export interface SetupStep {
  title: string
  body: string
  /** Route to open. */
  to: string
  action: string
}

export interface HelpUi {
  pageTitle: string
  pageDesc: string
  startTour: string
  videoTitle: string
  videoNone: string
  setupTitle: string
  setupDesc: string
  pagesTitle: string
  pagesDesc: string
  whatIsHere: string
  dataFrom: string
  colSource: string
  colNeeds: string
  colWhereGet: string
  colWhereAdd: string
  proBadge: string
  keysTitle: string
  keysDesc: string
  feeds: string
  youNeed: string
  howToGet: string
  pasteIn: string
  docs: string
  sdkTitle: string
  sdkDesc: string
  /** Link to the integration guide (/guide). */
  guideLink: string
  envTitle: string
  envDesc: string
  colVariable: string
  colPurpose: string
  faqTitle: string
  faqSearch: string
  faqEmpty: string
  pageHelp: string
  openFullHelp: string
  noPageHelp: string
  tourNext: string
  tourBack: string
  tourSkip: string
  tourDone: string
  tourStepOf: string
  onThisPage: string
  copyCode: string
  copied: string
  openPage: string
}

export interface OnboardingStep {
  title: string
  body: string
  action: string
}

export interface OnboardingText {
  title: string
  /** {done} and {total}. */
  progress: string
  hide: string
  done: string
  steps: { app: OnboardingStep; integration: OnboardingStep; sdk: OnboardingStep; alerts: OnboardingStep }
  real: {
    title: string
    /** {providers}. */
    body: string
    /** {n}: records imported by the latest sync. */
    records: string
    demoLeft: string
    memberNote: string
    removeDemo: string
    keep: string
    removed: string
    open: string
  }
}

export interface HelpContent {
  onboarding: OnboardingText
  ui: HelpUi
  tour: TourStep[]
  setup: SetupStep[]
  pages: PageHelp[]
  credentials: Credential[]
  sdk: { steps: string[]; code: string }
  env: EnvVar[]
  faq: FaqItem[]
}
