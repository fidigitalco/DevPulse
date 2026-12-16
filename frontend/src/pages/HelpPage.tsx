import { ArrowRight, ExternalLink, PlayCircle, Search } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { PageHeader } from '@/components/layout/PageHeader'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Card, CardHeader } from '@/components/ui/Card'
import { CodeBlock } from '@/components/ui/CodeBlock'
import { Input } from '@/components/ui/Field'
import { HELP_VIDEO_URL, pageAnchor, useHelpContent } from '@/help'
import { useHelp } from '@/help/HelpContext'
import { PageHelpBody } from '@/help/PageHelp'
import type { HelpUi } from '@/help/types'
import { normalizeSearch } from '@/help/search'
import { isServerSetup, useServerAdmin } from '@/hooks/useServerAdmin'

function HelpCode({ code, ui }: { code: string; ui: HelpUi }) {
  return <CodeBlock code={code} copyLabel={ui.copyCode} copiedLabel={ui.copied} />
}

function SectionTitle({ id, title, desc }: { id: string; title: string; desc?: string }) {
  return (
    <div id={id} className="mb-3 scroll-mt-20 pt-2">
      <h2 className="text-[15px] font-semibold tracking-tight text-fg">{title}</h2>
      {desc && <p className="mt-0.5 max-w-3xl text-[13px] leading-relaxed text-subtle">{desc}</p>}
    </div>
  )
}

export default function HelpPage() {
  const content = useHelpContent()
  const { ui } = content
  const { startTour } = useHelp()
  const navigate = useNavigate()
  const { hash } = useLocation()
  const [query, setQuery] = useState('')

  // Scroll to #anchor (e.g. from a page's "?" dialog), after the shell's scroll-to-top on navigation.
  useEffect(() => {
    if (!hash) return
    const timer = window.setTimeout(() => document.getElementById(decodeURIComponent(hash.slice(1)))?.scrollIntoView({ block: 'start' }), 50)
    return () => window.clearTimeout(timer)
  }, [hash])

  const admin = useServerAdmin()
  const faq = useMemo(() => {
    const q = normalizeSearch(query)
    const all = admin ? content.faq : content.faq.filter((f) => !isServerSetup(`${f.q} ${f.a} ${f.code ?? ''}`))
    if (!q) return all
    return all.filter((f) => normalizeSearch(`${f.q} ${f.a} ${f.code ?? ''}`).includes(q))
  }, [content.faq, query, admin])
  const credentials = admin ? content.credentials : content.credentials.filter((c) => !isServerSetup(c.whereAdd))

  const toc = [
    { id: 'setup', label: ui.setupTitle },
    { id: 'pages', label: ui.pagesTitle },
    { id: 'keys', label: ui.keysTitle },
    { id: 'sdk', label: ui.sdkTitle },
    ...(admin ? [{ id: 'env', label: ui.envTitle }] : []),
    { id: 'faq', label: ui.faqTitle },
  ]

  return (
    <>
      <PageHeader
        title={ui.pageTitle}
        description={ui.pageDesc}
        actions={
          <Button variant="primary" icon={<PlayCircle className="h-4 w-4" aria-hidden />} onClick={startTour}>
            {ui.startTour}
          </Button>
        }
      />

      <nav aria-label={ui.onThisPage} className="mb-5 flex flex-wrap gap-1.5">
        {toc.map((s) => (
          <a
            key={s.id}
            href={`#${s.id}`}
            onClick={(e) => {
              e.preventDefault()
              navigate({ hash: s.id }, { replace: true })
              document.getElementById(s.id)?.scrollIntoView({ block: 'start' })
            }}
            className="rounded-full border border-border bg-surface px-3 py-1 text-xs text-muted transition-colors hover:border-border-strong hover:text-fg"
          >
            {s.label}
          </a>
        ))}
      </nav>

      <div className="grid gap-4 lg:grid-cols-5">
        <Card className="flex flex-col overflow-hidden lg:col-span-3">
          <CardHeader title={ui.videoTitle} />
          <div className="flex flex-1 flex-col p-4">
            {HELP_VIDEO_URL ? (
              <div className="aspect-video overflow-hidden rounded-md border border-border bg-black">
                <iframe
                  src={HELP_VIDEO_URL}
                  title={ui.videoTitle}
                  className="h-full w-full"
                  loading="lazy"
                  allow="autoplay; encrypted-media; picture-in-picture; fullscreen"
                  allowFullScreen
                  referrerPolicy="strict-origin-when-cross-origin"
                />
              </div>
            ) : (
              <div className="flex min-h-[16rem] flex-1 flex-col items-center justify-center gap-3 rounded-md border border-dashed border-border-strong bg-surface-2/40 p-6 text-center">
                <PlayCircle className="h-10 w-10 text-accent" aria-hidden />
                <p className="max-w-sm text-[13px] leading-relaxed text-muted">{ui.videoNone}</p>
                <Button variant="primary" onClick={startTour}>
                  {ui.startTour}
                </Button>
              </div>
            )}
          </div>
        </Card>

        <Card className="lg:col-span-2">
          <div id="setup" className="scroll-mt-20">
            <CardHeader title={ui.setupTitle} description={ui.setupDesc} />
          </div>
          <ol className="space-y-1 p-2.5">
            {content.setup.map((s) => (
              <li key={s.title} className="rounded-md p-2 hover:bg-surface-2/60">
                <div className="text-[13px] font-medium text-fg">{s.title}</div>
                <p className="mt-0.5 text-xs leading-relaxed text-subtle">{s.body}</p>
                <button
                  type="button"
                  onClick={() => navigate(s.to)}
                  className="mt-1.5 inline-flex items-center gap-1 text-xs font-medium text-accent hover:underline"
                >
                  {s.action}
                  <ArrowRight className="h-3 w-3 rtl:rotate-180" aria-hidden />
                </button>
              </li>
            ))}
          </ol>
        </Card>
      </div>

      <section className="mt-8">
        <SectionTitle id="pages" title={ui.pagesTitle} desc={ui.pagesDesc} />
        <div className="grid gap-4 xl:grid-cols-2">
          {content.pages.map((p) => (
            <Card key={p.path} id={pageAnchor(p.path)} className="scroll-mt-20">
              <CardHeader
                title={
                  <span className="flex items-center gap-2">
                    {p.title}
                    {p.pro && <Badge tone="info">{ui.proBadge}</Badge>}
                  </span>
                }
                actions={
                  <Button size="sm" variant="ghost" onClick={() => navigate(p.path)}>
                    {ui.openPage}
                    <ArrowRight className="h-3 w-3 rtl:rotate-180" aria-hidden />
                  </Button>
                }
              />
              <div className="p-4 pt-3">
                <PageHelpBody page={p} ui={ui} />
              </div>
            </Card>
          ))}
        </div>
      </section>

      <section className="mt-8">
        <SectionTitle id="keys" title={ui.keysTitle} desc={ui.keysDesc} />
        <div className="grid gap-4 xl:grid-cols-2">
          {credentials.map((c) => (
            <Card key={c.id} id={`key-${c.id}`} className="scroll-mt-20">
              <CardHeader
                title={c.name}
                description={`${ui.feeds}: ${c.feeds}`}
                actions={
                  c.docsUrl && (
                    <a href={c.docsUrl} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-xs text-muted hover:text-fg">
                      {ui.docs}
                      <ExternalLink className="h-3 w-3" aria-hidden />
                    </a>
                  )
                }
              />
              <div className="space-y-3 p-4 pt-3 text-[13px]">
                <div>
                  <h3 className="mb-1.5 text-xs font-medium uppercase tracking-wider text-subtle">{ui.youNeed}</h3>
                  <div className="flex flex-wrap gap-1.5">
                    {c.needs.map((n) => (
                      <span key={n} className="rounded border border-border bg-surface-2 px-1.5 py-0.5 font-mono text-2xs text-fg">
                        {n}
                      </span>
                    ))}
                  </div>
                </div>
                <div>
                  <h3 className="mb-1.5 text-xs font-medium uppercase tracking-wider text-subtle">{ui.howToGet}</h3>
                  <ol className="list-decimal space-y-1.5 ps-5 text-xs leading-relaxed text-muted marker:text-subtle">
                    {c.steps.map((s) => (
                      <li key={s}>{s}</li>
                    ))}
                  </ol>
                </div>
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-accent/25 bg-accent/5 px-3 py-2">
                  <span className="text-xs">
                    <span className="text-subtle">{ui.pasteIn}: </span>
                    <span className="font-medium text-fg">{c.whereAdd}</span>
                  </span>
                  <Button size="sm" onClick={() => navigate('/integrations')}>
                    {ui.openPage}
                  </Button>
                </div>
                {c.note && <p className="rounded-md border border-warn/25 bg-warn/5 px-3 py-2 text-xs leading-relaxed text-muted">{c.note}</p>}
              </div>
            </Card>
          ))}
        </div>
      </section>

      <section className="mt-8">
        <SectionTitle id="sdk" title={ui.sdkTitle} desc={ui.sdkDesc} />
        <Link to="/guide" className="mb-3 inline-flex items-center gap-1.5 text-[13px] font-medium text-accent hover:underline">
          {ui.guideLink}
          <ArrowRight className="h-3.5 w-3.5" aria-hidden />
        </Link>
        <Card>
          <div className="grid gap-4 p-4 lg:grid-cols-5">
            <ol className="list-decimal space-y-2 ps-5 text-xs leading-relaxed text-muted marker:text-subtle lg:col-span-2">
              {content.sdk.steps.map((s) => (
                <li key={s}>{s}</li>
              ))}
            </ol>
            <div className="min-w-0 lg:col-span-3">
              <HelpCode code={content.sdk.code} ui={ui} />
            </div>
          </div>
        </Card>
      </section>

      {admin && (
      <section className="mt-8">
        <SectionTitle id="env" title={ui.envTitle} desc={ui.envDesc} />
        <Card className="overflow-x-auto">
          <table className="w-full min-w-[640px] text-start text-xs">
            <thead>
              <tr className="border-b border-border text-subtle">
                <th scope="col" className="px-4 py-2.5 text-start font-medium">
                  {ui.colVariable}
                </th>
                <th scope="col" className="px-4 py-2.5 text-start font-medium">
                  {ui.colPurpose}
                </th>
              </tr>
            </thead>
            <tbody>
              {content.env.map((v) => (
                <tr key={v.name} className="border-b border-border last:border-0 align-top">
                  <td dir="ltr" className="max-w-[22rem] px-4 py-2.5 font-mono text-2xs text-fg [overflow-wrap:anywhere]">
                    {v.name}
                  </td>
                  <td className="px-4 py-2.5 leading-relaxed text-muted">
                    {v.purpose}
                    {v.example && (
                      <code dir="ltr" className="ms-1.5 rounded bg-surface-2 px-1 py-0.5 font-mono text-2xs text-fg [overflow-wrap:anywhere]">
                        {v.example}
                      </code>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      </section>
      )}

      <section className="mt-8">
        <SectionTitle id="faq" title={ui.faqTitle} />
        <div className="relative mb-3 max-w-md">
          <Search className="pointer-events-none absolute start-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-subtle" aria-hidden />
          <Input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={ui.faqSearch}
            aria-label={ui.faqSearch}
            className="ps-8"
          />
        </div>
        <Card className="divide-y divide-border">
          {faq.length === 0 ? (
            <p className="p-4 text-[13px] text-subtle">{ui.faqEmpty}</p>
          ) : (
            faq.map((f) => (
              <details key={f.q} className="group" open={query.trim() !== '' || undefined}>
                <summary className="flex cursor-pointer list-none items-center justify-between gap-3 px-4 py-3 text-[13px] font-medium text-fg hover:bg-surface-2/50 [&::-webkit-details-marker]:hidden">
                  {f.q}
                  <ArrowRight className="h-3.5 w-3.5 shrink-0 text-subtle transition-transform group-open:rotate-90 rtl:rotate-180 rtl:group-open:rotate-90" aria-hidden />
                </summary>
                <div className="space-y-2 px-4 pb-4 text-[13px] leading-relaxed text-muted">
                  <p>{f.a}</p>
                  {f.code && <HelpCode code={f.code} ui={ui} />}
                </div>
              </details>
            ))
          )}
        </Card>
      </section>
    </>
  )
}
