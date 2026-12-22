import { clsx } from 'clsx'
import {
  ArrowRight,
  BadgeDollarSign,
  Bug,
  Check,
  Globe,
  Lightbulb,
  Megaphone,
  Repeat,
  ShieldCheck,
  Send,
  Star,
  Target,
  Users,
  type LucideIcon,
} from 'lucide-react'
import { useMemo } from 'react'
import { Link } from 'react-router-dom'
import { Logo } from '@/components/layout/Sidebar'
import { useT } from '@/i18n/I18nProvider'
import { landingFor } from '@/landing/content'

// Neutral monograms, as on the Integrations page: DevPulse does not use third-party logos.
const SOURCES = [
  { name: 'App Store Connect', text: 'AS', color: '#3b82f6' },
  { name: 'Google Play', text: 'GP', color: '#10b981' },
  { name: 'AdMob', text: 'AM', color: '#f59e0b' },
  { name: 'RevenueCat', text: 'RC', color: '#ef4444' },
  { name: 'Stripe', text: 'ST', color: '#8b5cf6' },
  { name: 'Paddle', text: 'PD', color: '#0ea5e9' },
  { name: 'Lemon Squeezy', text: 'LS', color: '#eab308' },
  { name: 'Apple Ads', text: 'AA', color: '#3b82f6' },
  { name: 'Google Ads', text: 'GA', color: '#10b981' },
  { name: 'Meta Ads', text: 'ME', color: '#6366f1' },
  { name: 'AppLovin MAX', text: 'MX', color: '#ec4899' },
  { name: 'Unity LevelPlay', text: 'LP', color: '#14b8a6' },
]

const FEATURE_ICONS: LucideIcon[] = [BadgeDollarSign, Repeat, Target, Megaphone, Star, Send, Lightbulb, Users, Bug]

const primaryCta =
  'inline-flex h-10 items-center justify-center gap-2 rounded-md bg-accent px-5 text-sm font-medium text-accent-fg transition-colors hover:bg-accent/90'
const secondaryCta =
  'inline-flex h-10 items-center justify-center gap-2 rounded-md border border-border-strong bg-surface-2 px-5 text-sm text-fg transition-colors hover:bg-surface-3'

/** Deterministic, gently rising series for the illustrative chart (not real data). */
function series(n: number, seed: number, base: number, growth: number) {
  let x = seed
  return Array.from({ length: n }, (_, i) => {
    x = (x * 9301 + 49297) % 233280
    const noise = (x / 233280 - 0.5) * 0.18
    const weekly = Math.sin((i / 7) * Math.PI * 2) * 0.06
    return base * (1 + growth * (i / n) + noise + weekly)
  })
}

function path(values: number[], w: number, h: number, max: number) {
  return values.map((v, i) => `${i === 0 ? 'M' : 'L'}${((i / (values.length - 1)) * w).toFixed(1)},${(h - (v / max) * h).toFixed(1)}`).join(' ')
}

function ProductPreview({ copy }: { copy: ReturnType<typeof landingFor>['preview'] }) {
  const { gross, net } = useMemo(() => ({ gross: series(30, 7, 70, 0.35), net: series(30, 7, 60, 0.35) }), [])
  const max = Math.max(...gross) * 1.1
  const kpis = [
    { label: copy.gross, value: 'US$ 64,261', delta: '+8.4%' },
    { label: copy.net, value: 'US$ 57,104', delta: '+7.9%' },
    { label: copy.mrr, value: 'US$ 35,408', delta: '+2.7%' },
    { label: copy.ads, value: 'US$ 18,389', delta: '+4.1%' },
  ]
  const shares = [
    { name: 'App Store', pct: 43, color: '#3b82f6' },
    { name: 'AdMob', pct: 29, color: '#f59e0b' },
    { name: 'Google Play', pct: 22, color: '#10b981' },
    { name: 'Stripe', pct: 6, color: '#8b5cf6' },
  ]
  return (
    <div aria-hidden className="relative rounded-xl border border-border-strong bg-surface p-3 shadow-2xl shadow-black/30 sm:p-4">
      <div className="mb-3 flex items-center gap-1.5">
        <span className="h-2.5 w-2.5 rounded-full bg-surface-3" />
        <span className="h-2.5 w-2.5 rounded-full bg-surface-3" />
        <span className="h-2.5 w-2.5 rounded-full bg-surface-3" />
        <span className="ms-auto rounded-full border border-warn/25 bg-warn/10 px-2 py-0.5 text-2xs text-warn">{copy.demo}</span>
      </div>
      <div className="grid grid-cols-2 gap-2 lg:grid-cols-4">
        {kpis.map((k) => (
          <div key={k.label} className="rounded-lg border border-border bg-bg/60 p-2.5">
            <div className="truncate text-2xs text-subtle">{k.label}</div>
            <div className="mt-1 text-sm font-semibold tabular text-fg sm:text-base">{k.value}</div>
            <div className="mt-0.5 text-2xs text-pos">{k.delta}</div>
          </div>
        ))}
      </div>
      <div className="mt-2 grid gap-2 lg:grid-cols-3">
        <div className="rounded-lg border border-border bg-bg/60 p-3 lg:col-span-2">
          <div className="mb-2 text-2xs text-subtle">{copy.chart}</div>
          <svg viewBox="0 0 300 100" preserveAspectRatio="none" className="h-28 w-full sm:h-36">
            <defs>
              <linearGradient id="lp-fill" x1="0" x2="0" y1="0" y2="1">
                <stop offset="0" stopColor="rgb(var(--accent))" stopOpacity="0.3" />
                <stop offset="1" stopColor="rgb(var(--accent))" stopOpacity="0" />
              </linearGradient>
            </defs>
            <path d={`${path(gross, 300, 100, max)} L300,100 L0,100 Z`} fill="url(#lp-fill)" />
            <path d={path(gross, 300, 100, max)} fill="none" stroke="rgb(var(--accent))" strokeWidth="2" vectorEffect="non-scaling-stroke" />
            <path d={path(net, 300, 100, max)} fill="none" stroke="#60a5fa" strokeWidth="1.5" vectorEffect="non-scaling-stroke" />
          </svg>
        </div>
        <div className="hidden rounded-lg border border-border bg-bg/60 p-3 lg:block">
          <div className="mb-2 text-2xs text-subtle">{copy.sources}</div>
          <div className="space-y-2.5">
            {shares.map((s) => (
              <div key={s.name}>
                <div className="mb-1 flex justify-between text-2xs">
                  <span className="text-muted">{s.name}</span>
                  <span className="tabular text-subtle">{s.pct}%</span>
                </div>
                <div className="h-1.5 rounded-full bg-surface-3">
                  <div className="h-1.5 rounded-full" style={{ width: `${s.pct}%`, background: s.color }} />
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}

/** Public landing page, shown at / to visitors who are not signed in. */
export default function LandingPage() {
  const { lang, languages, setLanguage } = useT()
  const c = landingFor(lang.code)

  return (
    <div className="min-h-screen bg-bg text-fg">
      <header className="sticky top-0 z-30 border-b border-border bg-bg/85 backdrop-blur">
        <div className="mx-auto flex h-14 max-w-6xl items-center gap-6 px-4 sm:px-6">
          <Link to="/" aria-label="DevPulse">
            <Logo />
          </Link>
          <nav className="hidden items-center gap-5 text-[13px] text-muted md:flex">
            <a href="#features" className="hover:text-fg">
              {c.nav.features}
            </a>
            <a href="#how" className="hover:text-fg">
              {c.nav.how}
            </a>
            <a href="#pricing" className="hover:text-fg">
              {c.nav.pricing}
            </a>
            <a href="#faq" className="hover:text-fg">
              {c.nav.faq}
            </a>
            <Link to="/guide" className="hover:text-fg">
              {c.nav.guide}
            </Link>
          </nav>
          <div className="ms-auto flex items-center gap-2">
            <Link to="/login" className="hidden h-8 items-center rounded-md px-3 text-[13px] text-muted hover:bg-surface-2 hover:text-fg sm:inline-flex">
              {c.nav.signIn}
            </Link>
            <Link to="/register" className="inline-flex h-8 items-center rounded-md bg-accent px-3 text-[13px] font-medium text-accent-fg hover:bg-accent/90">
              {c.nav.start}
            </Link>
          </div>
        </div>
      </header>

      <main>
        <section className="relative overflow-hidden">
          <div
            aria-hidden
            className="pointer-events-none absolute inset-x-0 -top-40 h-[32rem] opacity-60"
            style={{ background: 'radial-gradient(50% 50% at 50% 50%, rgb(var(--accent) / 0.18), transparent 70%)' }}
          />
          <div className="relative mx-auto max-w-6xl px-4 pb-16 pt-14 sm:px-6 sm:pt-20">
            <div className="mx-auto max-w-3xl text-center">
              <p className="mb-4 inline-flex rounded-full border border-border-strong bg-surface px-3 py-1 text-xs text-muted">{c.hero.eyebrow}</p>
              <h1 className="text-balance text-3xl font-semibold tracking-tight sm:text-5xl">
                {c.hero.title} <span className="text-accent">{c.hero.titleAccent}</span>
              </h1>
              <p className="mx-auto mt-5 max-w-2xl text-pretty text-[15px] leading-relaxed text-muted sm:text-base">{c.hero.body}</p>
              <div className="mt-7 flex flex-col justify-center gap-3 sm:flex-row">
                <Link to="/register" className={primaryCta}>
                  {c.hero.primary}
                  <ArrowRight className="h-4 w-4 rtl:rotate-180" aria-hidden />
                </Link>
                <Link to="/login" className={secondaryCta}>
                  {c.hero.secondary}
                </Link>
              </div>
              <p className="mt-3 text-xs text-subtle">{c.hero.note}</p>
            </div>
            <div className="mx-auto mt-12 max-w-5xl">
              <ProductPreview copy={c.preview} />
            </div>
          </div>
        </section>

        <section className="border-y border-border bg-surface/40">
          <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
            <p className="mb-4 text-center text-xs uppercase tracking-wider text-subtle">{c.sourcesTitle}</p>
            <ul className="flex flex-wrap justify-center gap-3">
              {SOURCES.map((s) => (
                <li key={s.name} className="flex items-center gap-2 rounded-full border border-border bg-surface px-3 py-1.5 text-[13px] text-muted">
                  <span className="flex h-5 w-5 items-center justify-center rounded text-[9px] font-bold text-white" style={{ background: s.color }} aria-hidden>
                    {s.text}
                  </span>
                  {s.name}
                </li>
              ))}
            </ul>
          </div>
        </section>

        <section id="features" className="mx-auto max-w-6xl scroll-mt-16 px-4 py-20 sm:px-6">
          <div className="mx-auto mb-10 max-w-2xl text-center">
            <h2 className="text-2xl font-semibold tracking-tight sm:text-3xl">{c.features.title}</h2>
            <p className="mt-3 text-[15px] text-muted">{c.features.desc}</p>
          </div>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {c.features.items.map((f, i) => {
              const Icon = FEATURE_ICONS[i] ?? Lightbulb
              return (
                <div key={f.title} className="rounded-lg border border-border bg-surface p-5">
                  <div className="mb-3 flex h-9 w-9 items-center justify-center rounded-md bg-accent/10 text-accent">
                    <Icon className="h-[18px] w-[18px]" aria-hidden />
                  </div>
                  <h3 className="text-[15px] font-medium">{f.title}</h3>
                  <p className="mt-1.5 text-[13px] leading-relaxed text-muted">{f.body}</p>
                </div>
              )
            })}
          </div>
        </section>

        <section id="how" className="scroll-mt-16 border-y border-border bg-surface/40">
          <div className="mx-auto max-w-6xl px-4 py-20 sm:px-6">
            <div className="mx-auto mb-10 max-w-2xl text-center">
              <h2 className="text-2xl font-semibold tracking-tight sm:text-3xl">{c.how.title}</h2>
              <p className="mt-3 text-[15px] text-muted">{c.how.desc}</p>
            </div>
            <ol className="grid gap-4 md:grid-cols-3">
              {c.how.steps.map((s, i) => (
                <li key={s.title} className="rounded-lg border border-border bg-surface p-5">
                  <div className="mb-3 flex h-7 w-7 items-center justify-center rounded-full bg-accent text-xs font-semibold text-accent-fg">{i + 1}</div>
                  <h3 className="text-[15px] font-medium">{s.title}</h3>
                  <p className="mt-1.5 text-[13px] leading-relaxed text-muted">{s.body}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>

        <section className="mx-auto max-w-6xl px-4 py-20 sm:px-6">
          <div className="grid items-center gap-8 rounded-xl border border-border bg-surface p-6 sm:p-10 lg:grid-cols-2">
            <div>
              <div className="mb-3 flex h-10 w-10 items-center justify-center rounded-md bg-accent/10 text-accent">
                <ShieldCheck className="h-5 w-5" aria-hidden />
              </div>
              <h2 className="text-2xl font-semibold tracking-tight">{c.trust.title}</h2>
              <p className="mt-3 text-[15px] leading-relaxed text-muted">{c.trust.body}</p>
            </div>
            <ul className="space-y-3">
              {c.trust.points.map((p) => (
                <li key={p} className="flex gap-3 text-[13px] leading-relaxed text-muted">
                  <Check className="mt-0.5 h-4 w-4 shrink-0 text-accent" aria-hidden />
                  {p}
                </li>
              ))}
            </ul>
          </div>
        </section>

        <section id="pricing" className="scroll-mt-16 border-y border-border bg-surface/40">
          <div className="mx-auto max-w-6xl px-4 py-20 sm:px-6">
            <div className="mx-auto mb-10 max-w-2xl text-center">
              <h2 className="text-2xl font-semibold tracking-tight sm:text-3xl">{c.pricing.title}</h2>
              <p className="mt-3 text-[15px] text-muted">{c.pricing.desc}</p>
            </div>
            <div className="mx-auto grid max-w-4xl gap-4 md:grid-cols-2">
              {[
                { plan: c.pricing.free, featured: false, badge: null },
                { plan: c.pricing.pro, featured: true, badge: c.pricing.pro.badge },
              ].map(({ plan, featured, badge }) => (
                <div key={plan.name} className={clsx('relative flex flex-col rounded-xl border bg-surface p-6', featured ? 'border-accent/50 shadow-lg shadow-accent/5' : 'border-border')}>
                  {badge && (
                    <span className="absolute -top-2.5 end-5 rounded-full bg-accent px-2.5 py-0.5 text-2xs font-medium text-accent-fg">{badge}</span>
                  )}
                  <h3 className="text-lg font-semibold">{plan.name}</h3>
                  <p className="mt-1 text-[13px] text-muted">{plan.tagline}</p>
                  <ul className="mt-5 flex-1 space-y-2.5">
                    {plan.items.map((it) => (
                      <li key={it} className="flex gap-2.5 text-[13px] text-muted">
                        <Check className="mt-0.5 h-4 w-4 shrink-0 text-accent" aria-hidden />
                        {it}
                      </li>
                    ))}
                  </ul>
                  <Link to="/register" className={clsx('mt-6 w-full', featured ? primaryCta : secondaryCta)}>
                    {plan.cta}
                  </Link>
                </div>
              ))}
            </div>
            <p className="mt-5 text-center text-xs text-subtle">{c.pricing.selfHost}</p>
          </div>
        </section>

        <section id="faq" className="mx-auto max-w-3xl scroll-mt-16 px-4 py-20 sm:px-6">
          <h2 className="mb-6 text-center text-2xl font-semibold tracking-tight sm:text-3xl">{c.faq.title}</h2>
          <div className="divide-y divide-border rounded-lg border border-border bg-surface">
            {c.faq.items.map((f) => (
              <details key={f.q} className="group">
                <summary className="flex cursor-pointer list-none items-center justify-between gap-3 px-5 py-4 text-[14px] font-medium hover:bg-surface-2/50 [&::-webkit-details-marker]:hidden">
                  {f.q}
                  <ArrowRight className="h-4 w-4 shrink-0 text-subtle transition-transform group-open:rotate-90 rtl:rotate-180 rtl:group-open:rotate-90" aria-hidden />
                </summary>
                <p className="px-5 pb-4 text-[13px] leading-relaxed text-muted">{f.a}</p>
              </details>
            ))}
          </div>
        </section>

        <section className="mx-auto max-w-6xl px-4 pb-20 sm:px-6">
          <div className="rounded-xl border border-accent/30 bg-accent/5 px-6 py-12 text-center">
            <h2 className="text-balance text-2xl font-semibold tracking-tight sm:text-3xl">{c.final.title}</h2>
            <p className="mx-auto mt-3 max-w-xl text-[15px] text-muted">{c.final.body}</p>
            <Link to="/register" className={clsx(primaryCta, 'mt-6')}>
              {c.final.cta}
              <ArrowRight className="h-4 w-4 rtl:rotate-180" aria-hidden />
            </Link>
          </div>
        </section>
      </main>

      <footer className="border-t border-border">
        <div className="mx-auto flex max-w-6xl flex-col gap-4 px-4 py-8 sm:flex-row sm:items-center sm:justify-between sm:px-6">
          <div>
            <Logo />
            <p className="mt-1.5 text-xs text-subtle">{c.footer.tagline}</p>
          </div>
          <label className="flex items-center gap-2 text-xs text-muted">
            <Globe className="h-3.5 w-3.5" aria-hidden />
            <span className="sr-only">{c.footer.language}</span>
            <select
              value={lang.code}
              onChange={(e) => setLanguage(e.target.value)}
              className="h-8 rounded-md border border-border bg-surface px-2 text-xs text-fg"
              aria-label={c.footer.language}
            >
              {languages.map((l) => (
                <option key={l.code} value={l.code}>
                  {l.name}
                </option>
              ))}
            </select>
          </label>
        </div>
      </footer>
    </div>
  )
}
