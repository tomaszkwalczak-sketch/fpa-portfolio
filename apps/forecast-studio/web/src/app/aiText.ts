// Asking Claude to write a text the program has already written (milestone 4.8). The AI's text belongs to the exact request it
// was written for: when the draft or the choice changes, the numbers change, so the program's own text is shown again.
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import type { AiText } from '../api/types'
import { useAiStatus } from './data'

export function useAiText<R>(send: (request: R) => Promise<AiText>, request: R) {
  const queries = useQueryClient()
  const status = useAiStatus().data
  const inputs = JSON.stringify(request)
  const [answer, setAnswer] = useState<{ out: AiText; inputs: string } | null>(null)
  const ask = useMutation({
    mutationFn: (sent: string) => send(JSON.parse(sent) as R),
    onSuccess: (out, sent) => setAnswer({ out, inputs: sent }),
    onSettled: () => queries.invalidateQueries({ queryKey: ['ai-status'] }),
  })
  const out = answer && answer.inputs === inputs ? answer.out : null
  return {
    /** The AI's lines, only while they still belong to what is on screen. */
    lines: out?.status === 'ok' ? out.lines : null,
    /** Why the last attempt gave no AI text, in a sentence. */
    note: out && out.status !== 'ok' ? `${out.message} The program’s own text is shown.` : ask.isError && ask.variables === inputs ? ask.error.message : null,
    /** Why the AI cannot be asked at all right now. */
    unavailable: status && !status.available ? status.message : null,
    pending: ask.isPending,
    write: () => ask.mutate(inputs),
  }
}
