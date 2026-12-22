import { CircleHelp } from 'lucide-react'
import { useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { Badge } from '@/components/ui/Badge'
import { Button, IconButton } from '@/components/ui/Button'
import { Modal } from '@/components/ui/Modal'
import { isServerSetup, useServerAdmin } from '@/hooks/useServerAdmin'
import { findPageHelp, pageAnchor, useHelpContent } from '.'
import type { DataSource, HelpUi, PageHelp } from './types'

/** "What is here" list and the "where the data comes from" table for one page. */
export function PageHelpBody({ page, ui }: { page: PageHelp; ui: HelpUi }) {
  return (
    <div className="space-y-4 text-[13px]">
      <p className="leading-relaxed text-muted">{page.what}</p>
      <section>
        <h3 className="mb-1.5 text-xs font-medium uppercase tracking-wider text-subtle">{ui.whatIsHere}</h3>
        <ul className="list-disc space-y-1 ps-5 text-muted marker:text-subtle">
          {page.contains.map((c) => (
            <li key={c}>{c}</li>
          ))}
        </ul>
      </section>
      <section>
        <h3 className="mb-1.5 text-xs font-medium uppercase tracking-wider text-subtle">{ui.dataFrom}</h3>
        <DataSources rows={page.data} ui={ui} />
      </section>
    </div>
  )
}

/** Each source as a small labelled block: readable on a phone, unlike a four-column table. */
function DataSources({ rows, ui }: { rows: DataSource[]; ui: HelpUi }) {
  const admin = useServerAdmin()
  return (
    <div className="space-y-2">
      {rows.filter((r) => admin || !isServerSetup(r.whereAdd)).map((r) => (
        <div key={r.source} className="rounded-md border border-border bg-surface-2/50 p-3 text-xs">
          <div className="mb-2 text-[13px] font-medium text-fg">{r.source}</div>
          <dl className="grid gap-x-3 gap-y-1.5 sm:grid-cols-[9rem_1fr]">
            <dt className="text-subtle">{ui.colNeeds}</dt>
            <dd className="text-muted">{r.needs}</dd>
            <dt className="text-subtle">{ui.colWhereGet}</dt>
            <dd className="text-muted">{r.whereGet}</dd>
            <dt className="text-subtle">{ui.colWhereAdd}</dt>
            <dd className="font-medium text-fg">{r.whereAdd}</dd>
          </dl>
        </div>
      ))}
    </div>
  )
}

/** The "?" button in every page header: explains the current page without leaving it. */
export function PageHelpButton() {
  const [open, setOpen] = useState(false)
  const { pathname } = useLocation()
  const navigate = useNavigate()
  const content = useHelpContent()
  const page = findPageHelp(content, pathname)
  const { ui } = content
  if (pathname === '/help') return null

  return (
    <>
      <IconButton label={ui.pageHelp} onClick={() => setOpen(true)} data-tour="page-help">
        <CircleHelp className="h-4 w-4" aria-hidden />
      </IconButton>
      <Modal
        open={open}
        onClose={() => setOpen(false)}
        title={page ? page.title : ui.pageHelp}
        description={page?.pro ? <Badge tone="info">{ui.proBadge}</Badge> : undefined}
        size="lg"
        footer={
          <Button
            variant="primary"
            onClick={() => {
              setOpen(false)
              navigate(page ? `/help#${pageAnchor(page.path)}` : '/help')
            }}
          >
            {ui.openFullHelp}
          </Button>
        }
      >
        {page ? <PageHelpBody page={page} ui={ui} /> : <p className="text-[13px] text-muted">{ui.noPageHelp}</p>}
      </Modal>
    </>
  )
}
