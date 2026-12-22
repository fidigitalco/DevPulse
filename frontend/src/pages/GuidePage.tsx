import { clsx } from 'clsx'
import { AppWindow, ArrowRight, Check, Globe, Server, Smartphone } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { Logo } from '@/components/layout/Sidebar'
import { Badge } from '@/components/ui/Badge'
import { Card } from '@/components/ui/Card'
import { CodeBlock } from '@/components/ui/CodeBlock'
import { useAuth } from '@/context/AuthContext'
import { GUIDE_CODE, guideFor } from '@/guide/content'
import type { GuideMoment } from '@/guide/content'
import { useT } from '@/i18n/I18nProvider'

const primaryCta =
  'inline-flex h-10 items-center justify-center gap-2 rounded-md bg-accent px-5 text-sm font-medium text-accent-fg transition-colors hover:bg-accent/90'

/** This server's ingest address, so the samples can be copied as they are. */
function ingestEndpoint(): string {
  return `${window.location.origin}/api/ingest/v1`
}

function Section({ id, title, desc, children }: { id: string; title: string; desc?: string; children: React.ReactNode }) {
  return (
    <section id={id} className="scroll-mt-20 pt-10 first:pt-0">
      <h2 className="text-lg font-semibold tracking-tight text-fg">{title}</h2>
      {desc && <p className="mt-1 max-w-3xl text-[13px] leading-relaxed text-subtle">{desc}</p>}
      <div className="mt-4">{children}</div>
    </section>
  )
}

const WHERE_TONE: Record<GuideMoment['where'], 'info' | 'pos' | 'neutral'> = { server: 'info', app: 'pos', both: 'neutral' }

/** Public guide for app developers: what to send to DevPulse, from where and when. */
export default function GuidePage() {
  const { lang, languages, setLanguage } = useT()
  const { state } = useAuth()
  const { hash } = useLocation()
  const c = guideFor(lang.code)
  const endpoint = ingestEndpoint()
  const [tab, setTab] = useState(GUIDE_CODE[0].id)
  const sample = GUIDE_CODE.find((s) => s.id === tab) ?? GUIDE_CODE[0]
  const signedIn = state.status === 'signed-in'

  useEffect(() => {
    if (!hash) return
    document.getElementById(hash.slice(1))?.scrollIntoView()
  }, [hash])

  const toc: [string, string][] = [
    ['overview', c.toc.overview],
    ['key', c.toc.key],
    ['where', c.toc.where],
    ['moments', c.toc.moments],
    ['existing', c.toc.existing],
    ['code', c.toc.code],
    ['rules', c.toc.rules],
    ['check', c.toc.check],
    ['faq', c.toc.faq],
  ]
  const whereLabel = { server: c.moments.server, app: c.moments.app, both: c.moments.both }

  return (
    <div className="min-h-screen bg-bg text-fg">
      <header className="sticky top-0 z-30 border-b border-border bg-bg/85 backdrop-blur">
        <div className="mx-auto flex h-14 max-w-6xl items-center gap-4 px-4 sm:px-6">
          <Link to="/" aria-label="DevPulse">
            <Logo />
          </Link>
          <div className="ms-auto flex items-center gap-2">
            {signedIn ? (
              <>
                <Link to="/help" className="hidden h-8 items-center rounded-md px-3 text-[13px] text-muted hover:bg-surface-2 hover:text-fg sm:inline-flex">
                  {c.nav.help}
                </Link>
                <Link to="/" className="inline-flex h-8 items-center rounded-md bg-accent px-3 text-[13px] font-medium text-accent-fg hover:bg-accent/90">
                  {c.nav.dashboard}
                </Link>
              </>
            ) : (
              <>
                <Link to="/login" className="hidden h-8 items-center rounded-md px-3 text-[13px] text-muted hover:bg-surface-2 hover:text-fg sm:inline-flex">
                  {c.nav.signIn}
                </Link>
                <Link to="/register" className="inline-flex h-8 items-center rounded-md bg-accent px-3 text-[13px] font-medium text-accent-fg hover:bg-accent/90">
                  {c.nav.start}
                </Link>
              </>
            )}
          </div>
        </div>
      </header>

      <div className="mx-auto max-w-6xl px-4 pb-16 pt-10 sm:px-6">
        <p className="text-xs font-medium uppercase tracking-wide text-accent">{c.hero.eyebrow}</p>
        <h1 className="mt-2 max-w-3xl text-2xl font-semibold tracking-tight sm:text-3xl">{c.hero.title}</h1>
        <p className="mt-3 max-w-3xl text-sm leading-relaxed text-muted">{c.hero.body}</p>

        <div className="mt-10 grid gap-10 lg:grid-cols-[200px_minmax(0,1fr)]">
          <nav aria-label={c.hero.eyebrow} className="hidden lg:block">
            <ul className="sticky top-20 space-y-1 text-[13px]">
              {toc.map(([id, label]) => (
                <li key={id}>
                  <a href={`#${id}`} className="block rounded px-2 py-1 text-muted hover:bg-surface-2 hover:text-fg">
                    {label}
                  </a>
                </li>
              ))}
            </ul>
          </nav>

          <main className="min-w-0">
            <Section id="overview" title={c.overview.title} desc={c.overview.desc}>
              <Card className="overflow-x-auto">
                <table className="w-full min-w-[640px] text-left text-[13px]">
                  <thead className="border-b border-border text-xs text-subtle">
                    <tr>
                      <th className="px-4 py-2.5 font-medium">{c.overview.colPages}</th>
                      <th className="px-4 py-2.5 font-medium">{c.overview.colFrom}</th>
                      <th className="px-4 py-2.5 font-medium">{c.overview.colYou}</th>
                      <th className="px-4 py-2.5" />
                    </tr>
                  </thead>
                  <tbody>
                    {c.overview.rows.map((r) => (
                      <tr key={r.pages} className="border-b border-border last:border-0 align-top">
                        <td className="px-4 py-3 font-medium text-fg">{r.pages}</td>
                        <td className="px-4 py-3 text-muted">{r.from}</td>
                        <td className="px-4 py-3 text-muted">{r.you}</td>
                        <td className="px-4 py-3 text-end">
                          <Badge tone={r.code ? 'info' : 'pos'}>{r.code ? c.overview.code : c.overview.noCode}</Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </Card>
            </Section>

            <Section id="key" title={c.key.title}>
              <Card className="p-4">
                <ol className="list-decimal space-y-1.5 ps-5 text-[13px] leading-relaxed text-muted marker:text-subtle">
                  {c.key.steps.map((s) => (
                    <li key={s}>{s}</li>
                  ))}
                </ol>
                <dl className="mt-4 grid gap-2 text-[13px] sm:grid-cols-[110px_minmax(0,1fr)]">
                  <dt className="text-subtle">{c.key.endpointLabel}</dt>
                  <dd dir="ltr" className="break-all font-mono text-xs text-fg">
                    POST {endpoint}/&lt;identify|events|…&gt;
                  </dd>
                  <dt className="text-subtle">{c.key.keyLabel}</dt>
                  <dd dir="ltr" className="font-mono text-xs text-fg">
                    X-DevPulse-Key: dpk_…
                  </dd>
                </dl>
                <p className="mt-4 text-xs leading-relaxed text-subtle">{c.key.keyNote}</p>
              </Card>
            </Section>

            <Section id="where" title={c.where.title} desc={c.where.desc}>
              <div className="grid gap-3 md:grid-cols-2">
                {[
                  { k: 'server', icon: Server, d: c.where.server, rec: true },
                  { k: 'app', icon: Smartphone, d: c.where.app, rec: false },
                ].map(({ k, icon: Icon, d, rec }) => (
                  <Card key={k} className="flex flex-col p-4">
                    <div className="flex items-center gap-2">
                      <Icon className="h-4 w-4 text-accent" aria-hidden />
                      <h3 className="text-sm font-semibold">{d.title}</h3>
                      {rec && <Badge tone="pos">{c.where.recommended}</Badge>}
                    </div>
                    <p className="mt-2 text-[13px] leading-relaxed text-muted">{d.when}</p>
                    <ul className="mt-3 space-y-1.5 text-[13px] text-muted">
                      {d.pros.map((p) => (
                        <li key={p} className="flex gap-2">
                          <Check className="mt-0.5 h-3.5 w-3.5 shrink-0 text-pos" aria-hidden />
                          <span>{p}</span>
                        </li>
                      ))}
                    </ul>
                    <p className="mt-auto pt-3 text-xs text-subtle">{d.sends}</p>
                  </Card>
                ))}
              </div>
              <p className="mt-3 flex gap-2 text-[13px] leading-relaxed text-muted">
                <AppWindow className="mt-0.5 h-4 w-4 shrink-0 text-subtle" aria-hidden />
                {c.where.both}
              </p>
            </Section>

            <Section id="moments" title={c.moments.title} desc={c.moments.desc}>
              <Card className="overflow-x-auto">
                <table className="w-full min-w-[720px] text-left text-[13px]">
                  <thead className="border-b border-border text-xs text-subtle">
                    <tr>
                      <th className="px-4 py-2.5 font-medium">{c.moments.colWhen}</th>
                      <th className="px-4 py-2.5 font-medium">{c.moments.colCall}</th>
                      <th className="px-4 py-2.5 font-medium">{c.moments.colSend}</th>
                      <th className="px-4 py-2.5 font-medium">{c.moments.colFills}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {c.moments.rows.map((r) => (
                      <tr key={r.when} className="border-b border-border last:border-0 align-top">
                        <td className="px-4 py-3 text-fg">
                          {r.when}
                          <div className="mt-1">
                            <Badge tone={WHERE_TONE[r.where]}>{whereLabel[r.where]}</Badge>
                          </div>
                        </td>
                        <td dir="ltr" className="whitespace-nowrap px-4 py-3 font-mono text-xs text-accent">
                          {r.call}
                        </td>
                        <td className="px-4 py-3 font-mono text-2xs leading-relaxed text-muted">{r.send}</td>
                        <td className="px-4 py-3 text-muted">{r.fills}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </Card>
            </Section>

            <Section id="existing" title={c.existing.title}>
              <Card className="space-y-2 p-4 text-[13px] leading-relaxed text-muted">
                {c.existing.body.map((p) => (
                  <p key={p}>{p}</p>
                ))}
              </Card>
            </Section>

            <Section id="code" title={c.code.title} desc={c.code.desc}>
              <div role="tablist" aria-label={c.code.title} className="mb-2 flex flex-wrap gap-1">
                {GUIDE_CODE.map((s) => (
                  <button
                    key={s.id}
                    type="button"
                    role="tab"
                    aria-selected={s.id === tab}
                    onClick={() => setTab(s.id)}
                    className={clsx(
                      'h-7 rounded-md px-2.5 text-xs font-medium transition-colors',
                      s.id === tab ? 'bg-surface-3 text-fg' : 'text-subtle hover:bg-surface-2 hover:text-fg',
                    )}
                  >
                    {s.label}
                  </button>
                ))}
              </div>
              <div role="tabpanel">
                <CodeBlock code={sample.code.replaceAll('{endpoint}', endpoint)} copyLabel={c.code.copy} copiedLabel={c.code.copied} />
              </div>
              <p className="mt-2 text-xs text-subtle">{c.code.more}</p>
            </Section>

            <Section id="rules" title={c.rules.title}>
              <div className="grid gap-3 md:grid-cols-2">
                {c.rules.items.map((r) => (
                  <Card key={r.title} className="p-4">
                    <h3 className="text-[13px] font-semibold text-fg">{r.title}</h3>
                    <p className="mt-1 text-[13px] leading-relaxed text-muted">{r.body}</p>
                  </Card>
                ))}
              </div>
            </Section>

            <Section id="check" title={c.check.title}>
              <Card className="p-4">
                <ol className="list-decimal space-y-1.5 ps-5 text-[13px] leading-relaxed text-muted marker:text-subtle">
                  {c.check.steps.map((s) => (
                    <li key={s}>{s}</li>
                  ))}
                </ol>
              </Card>
            </Section>

            <Section id="faq" title={c.faq.title}>
              <div className="space-y-2">
                {c.faq.items.map((f) => (
                  <details key={f.q} className="group rounded-lg border border-border bg-surface px-4 py-3">
                    <summary className="cursor-pointer list-none text-[13px] font-medium text-fg">{f.q}</summary>
                    <p className="mt-2 text-[13px] leading-relaxed text-muted">{f.a}</p>
                  </details>
                ))}
              </div>
            </Section>

            {!signedIn && (
              <section className="mt-12 rounded-lg border border-border bg-surface p-6 text-center">
                <h2 className="text-lg font-semibold">{c.final.title}</h2>
                <p className="mt-1 text-[13px] text-muted">{c.final.body}</p>
                <Link to="/register" className={clsx(primaryCta, 'mt-4')}>
                  {c.final.cta}
                  <ArrowRight className="h-4 w-4" aria-hidden />
                </Link>
              </section>
            )}
          </main>
        </div>
      </div>

      <footer className="border-t border-border">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-4 py-6 sm:px-6">
          <Link to="/" className="text-xs text-muted hover:text-fg">
            {c.nav.back}
          </Link>
          <label className="flex items-center gap-2 text-xs text-muted">
            <Globe className="h-3.5 w-3.5" aria-hidden />
            <select
              value={lang.code}
              onChange={(e) => setLanguage(e.target.value)}
              className="h-8 rounded-md border border-border bg-surface px-2 text-xs text-fg"
              aria-label="Language"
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
