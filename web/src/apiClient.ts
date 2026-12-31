import createClient from 'openapi-fetch'

import type { paths as AuthPaths } from './api/auth-schema'
import type { paths } from './api/schema'
import { Problem } from './ui/useAction'

export const apiClient = createClient<paths & AuthPaths>()

// The API refuses a change without this token. It arrives in a cookie with the first session check.
apiClient.use({
  onRequest({ request }) {
    const token = /(?:^|; )csrftoken=([^;]+)/.exec(document.cookie)?.[1]
    if (token && request.method !== 'GET') request.headers.set('X-CSRFToken', token)
  },
})

export class SignedOut extends Problem {
  constructor() {
    super('You are signed out. Sign in, then try again.')
  }
}

type Answer<T> = { data?: T; error?: unknown; response: Response }

/** What the API sent, or an error with the reason. Not for allauth, which sends its reasons by field. */
export function read<T>({ data, error, response }: Answer<T>): T {
  if (response.ok) return data as T
  if (response.status === 401) throw new SignedOut()
  if (response.status === 404 || response.status === 409) throw new Problem((error as { detail: string }).detail)
  throw new Error(`The API answered ${response.status}`)
}
