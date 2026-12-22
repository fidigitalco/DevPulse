import { Check, Copy } from 'lucide-react'
import { useState } from 'react'
import { Button } from '@/components/ui/Button'

/** Code with a copy button. `copyLabel` and `copiedLabel` come from the caller's own texts. */
export function CodeBlock({ code, copyLabel, copiedLabel }: { code: string; copyLabel: string; copiedLabel: string }) {
  const [copied, setCopied] = useState(false)
  return (
    <div className="relative">
      <pre dir="ltr" className="scrollbar-thin overflow-x-auto rounded-md border border-border bg-surface-2 px-3 py-2.5 pe-20 font-mono text-2xs leading-relaxed text-fg">
        {code}
      </pre>
      <Button
        size="sm"
        variant="ghost"
        className="absolute end-1.5 top-1.5"
        icon={copied ? <Check className="h-3.5 w-3.5 text-pos" aria-hidden /> : <Copy className="h-3.5 w-3.5" aria-hidden />}
        onClick={async () => {
          try {
            await navigator.clipboard.writeText(code)
            setCopied(true)
            window.setTimeout(() => setCopied(false), 1500)
          } catch {
            /* clipboard blocked: the text can still be selected */
          }
        }}
      >
        {copied ? copiedLabel : copyLabel}
      </Button>
    </div>
  )
}
