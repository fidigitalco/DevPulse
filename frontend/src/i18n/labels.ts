import { useWorkspace } from '@/context/WorkspaceContext'
import { formatChange, formatMoney, formatNumber, formatPercent } from '@/lib/format'
import type { AppNotification, Insight, InsightParam } from '@/lib/types'
import { useT } from './I18nProvider'

type Tx = ReturnType<typeof useT>['tx']

/** Localised title/body/metric for an insight, falling back to the API's English text. */
export function useInsightText(insight: Insight) {
  const { tx } = useT()
  const { currency } = useWorkspace()
  return insightText(insight, tx, currency)
}

function insightText(
  insight: Pick<Insight, 'title' | 'body' | 'i18n'> & Partial<Pick<Insight, 'metric_label' | 'metric_value'>>,
  tx: Tx,
  currency: string,
) {
  const tpl = insight.i18n
  if (!tpl) return { title: insight.title, body: insight.body, metricLabel: insight.metric_label, metricValue: insight.metric_value }
  const fmt = (p: InsightParam): string => {
    if (p.type === 'text') return String(p.value)
    const n = Number(p.value)
    switch (p.type) {
      case 'money':
        return formatMoney(n, currency)
      case 'percent':
        return formatPercent(n)
      case 'percent0':
        return formatPercent(n, 0)
      case 'change':
        return formatChange(n)
      default:
        return formatNumber(n)
    }
  }
  const params = Object.fromEntries(Object.entries(tpl.params).map(([k, v]) => [k, fmt(v)]))
  const title = tx(tpl.title, insight.title, params)
  // If any body key is missing, keep the English body intact rather than mixing languages.
  const parts = tpl.body.map((k) => tx(k, '', params))
  const body = parts.every(Boolean) ? parts.join(' ') : insight.body
  return {
    title,
    body,
    metricLabel: tpl.metric ? tx(tpl.metric, insight.metric_label ?? '') : insight.metric_label,
    metricValue: tpl.params.metric ? params.metric : insight.metric_value,
  }
}

/** Title key (under ``insight.``) for an older alert that stored only its id and English title. */
function legacyInsightTitleKey(id: string, title: string): { key: string; params?: Record<string, string> } | null {
  const down = /decreased|declined/i.test(title)
  switch (id) {
    case 'revenue-trend':
      return { key: down ? 'revenue-down' : 'revenue-up' }
    case 'ads-trend':
      return { key: down ? 'ads-down' : 'ads-up' }
    case 'mrr-trend': {
      const cur = title.match(/ to (.+)$/)?.[1]
      return cur ? { key: down ? 'mrr-down' : 'mrr-up', params: { cur } } : null
    }
    case 'revenue-concentration':
    case 'fastest-app':
      return null // the title embeds an app name we cannot recover reliably
    default:
      return { key: id }
  }
}

/** Localised notification text; unknown templates keep the stored English text. */
export function useNotificationText() {
  const { tx, lang } = useT()
  const { currency } = useWorkspace()
  return (n: AppNotification) => {
    if (n.template === 'insight' && n.params && 'title' in n.params) {
      const t = insightText({ title: n.title, body: n.body, i18n: n.params as unknown as Insight['i18n'] }, tx, currency)
      return { title: t.title, body: t.body }
    }
    if (!n.template && n.kind === 'insight') {
      // Older alerts stored English text only; their link names the insight (/?alert=<id>:<week>).
      const id = new URLSearchParams((n.link ?? '').split('?')[1] ?? '').get('alert')?.split(':')[0]
      const key = id ? legacyInsightTitleKey(id, n.title) : null
      const title = key ? tx(`insight.${key.key}.title`, '', key.params) : ''
      if (title) return { title, body: lang.code.startsWith('en') ? n.body : '' }
    }
    if (!n.template) return { title: n.title, body: n.body }
    const params = Object.fromEntries(
      Object.entries(n.params ?? {}).map(([k, v]) => [k, typeof v === 'number' ? formatNumber(v) : String(v)]),
    )
    return {
      title: tx(`notif.${n.template}.title`, n.title, params),
      body: tx(`notif.${n.template}.body`, n.body, params),
    }
  }
}
