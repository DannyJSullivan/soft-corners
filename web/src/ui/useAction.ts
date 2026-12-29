import { useState } from 'react'

/** Why the API did nothing, in words for the user. */
export class Problem extends Error {}

/** Runs one change at a time, and keeps what went wrong for the page to show. */
export function useAction() {
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<string>()

  async function run(change: () => Promise<void>) {
    setBusy(true)
    setProblem(undefined)
    try {
      await change()
    } catch (error) {
      setProblem(error instanceof Problem ? error.message : 'The API is not answering. Try again.')
    } finally {
      setBusy(false)
    }
  }
  return { busy, problem, run }
}
