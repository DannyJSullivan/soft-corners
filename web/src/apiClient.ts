import createClient from 'openapi-fetch'

import type { paths as AuthPaths } from './api/auth-schema'
import type { paths } from './api/schema'

export const apiClient = createClient<paths & AuthPaths>()

// The API refuses a change without this token. It arrives in a cookie with the first session check.
apiClient.use({
  onRequest({ request }) {
    const token = /(?:^|; )csrftoken=([^;]+)/.exec(document.cookie)?.[1]
    if (token && request.method !== 'GET') request.headers.set('X-CSRFToken', token)
  },
})
