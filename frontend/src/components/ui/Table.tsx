import { clsx } from 'clsx'
import type { ReactNode } from 'react'

export interface Column<T> {
  key: string
  header: ReactNode
  cell: (row: T) => ReactNode
  align?: 'left' | 'right'
  className?: string
  /** Hide on narrow screens. */
  hideBelow?: 'sm' | 'md' | 'lg' | 'xl' | '2xl'
}

const hide = { sm: 'hidden sm:table-cell', md: 'hidden md:table-cell', lg: 'hidden lg:table-cell', xl: 'hidden xl:table-cell', '2xl': 'hidden 2xl:table-cell' }

export function DataTable<T>({
  columns,
  rows,
  rowKey,
  caption,
  onRowClick,
  footer,
  dense = false,
}: {
  columns: Column<T>[]
  rows: T[]
  rowKey: (row: T) => string | number
  caption: string
  onRowClick?: (row: T) => void
  footer?: ReactNode
  /** Tighter cell padding for tables with many columns. */
  dense?: boolean
}) {
  return (
    <div className="scrollbar-thin relative overflow-x-auto">
      <table className="w-full text-[13px]">
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr className="border-b border-border text-xs text-subtle">
            {columns.map((c) => (
              <th
                key={c.key}
                scope="col"
                className={clsx(
                  'py-2 font-medium',
                  // Dense tables let long headers wrap rather than widen the column.
                  dense ? 'px-2.5 first:ps-4 last:pe-4' : 'whitespace-nowrap px-4',
                  c.align === 'right' ? 'text-end' : 'text-start',
                  c.hideBelow && hide[c.hideBelow],
                )}
              >
                {c.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-border">
          {rows.map((r) => (
            <tr
              key={rowKey(r)}
              onClick={onRowClick ? () => onRowClick(r) : undefined}
              className={clsx(onRowClick && 'cursor-pointer', 'transition-colors hover:bg-surface-2/60')}
            >
              {columns.map((c) => (
                <td
                  key={c.key}
                  className={clsx(
                    'whitespace-nowrap py-2.5',
                    dense ? 'px-2.5 first:ps-4 last:pe-4' : 'px-4',
                    c.align === 'right' ? 'text-end tabular' : 'text-start',
                    c.hideBelow && hide[c.hideBelow],
                    c.className,
                  )}
                >
                  {c.cell(r)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
        {footer}
      </table>
    </div>
  )
}

export function ChangeCell({ value, invert = false }: { value: number | null; invert?: boolean }) {
  if (value === null || !Number.isFinite(value)) return <span className="text-subtle">—</span>
  const good = invert ? value < 0 : value >= 0
  return (
    <span className={good ? 'text-pos' : 'text-neg'}>
      {value > 0 ? '+' : value < 0 ? '−' : ''}
      {Math.abs(value * 100).toFixed(1)}%
    </span>
  )
}
