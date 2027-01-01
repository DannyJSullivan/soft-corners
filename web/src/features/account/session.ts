import type { components } from '../../api/auth-schema'
import { apiClient, read } from '../../apiClient'
import type { Theme } from '../../ui/theme'
import { Problem } from '../../ui/useAction'

export type User = components['schemas']['User']

/** Keeps the theme with the account, so that it is the same on every device. */
export async function saveTheme(theme: Theme) {
  const { response } = await apiClient.PUT('/api/account/theme', { body: { theme } })
  if (!response.ok) throw new Error(`The API answered ${response.status}`)
}

/** Whether what someone paid to have a card graded is part of what the card cost. */
export async function saveGradingFees(count: boolean) {
  const { response } = await apiClient.PUT('/api/account/grading-fees', { body: { count } })
  if (!response.ok) throw new Error(`The API answered ${response.status}`)
}

/** What went wrong, by field name. The '' entry belongs to no field. */
export type Problems = Record<string, string[]>

const SESSION = '/api/auth/browser/v1/auth/session'

/** The signed-in user, or null. */
export async function getUser(): Promise<User | null> {
  const { data, response } = await apiClient.GET(SESSION)
  if (data) return data.data.user
  if (response.status === 401) return null
  throw new Error(`The API answered ${response.status}`)
}

/** What signing up or in led to: null when they are signed in now. */
type Entered = Problems | 'unconfirmed' | null

/** Always "unconfirmed" when it worked, also when the address has an account, so that nobody finds out who has one. */
export async function signUp(username: string, email: string, password: string): Promise<Entered> {
  const { error, response } = await apiClient.POST('/api/auth/browser/v1/auth/signup', {
    body: { username, email, password },
  })
  if (response.status === 401) return 'unconfirmed'
  if (response.status === 403) return { '': ['Sign-up is closed for now.'] }
  return problemsIn(response, error)
}

/** Takes a username or an email. Only an email can contain an @. "unconfirmed" means that the password was right, and
 *  that a link is on its way to their address. */
export async function signIn(name: string, password: string): Promise<Entered> {
  const { error, response } = await apiClient.POST('/api/auth/browser/v1/auth/login', {
    body: name.includes('@') ? { email: name, password } : { username: name, password },
  })
  if (error?.status === 401) {
    // The password was right. With nothing left to do, such as confirming an email, the account is closed.
    return error.data.flows.some((flow) => flow.is_pending) ? 'unconfirmed' : { '': ['This account is closed.'] }
  }
  return problemsIn(response, error)
}

export async function signOut() {
  const { response } = await apiClient.DELETE(SESSION)
  // allauth answers 401 here, meaning "you are now signed out".
  if (response.status !== 401) throw new Error(`The API answered ${response.status}`)
}

/** Every other browser that they are signed in with has to sign in again. */
export async function changePassword(current_password: string, new_password: string) {
  const { error, response } = await apiClient.POST('/api/auth/browser/v1/account/password/change', {
    body: { current_password, new_password },
  })
  if (response.status === 401) return { '': ['You are signed out. Sign in, then try again.'] }
  return problemsIn(response, error)
}

/** Emails a link to the new address. Until they open it, they keep the one they have. */
export async function sendChangeLink(email: string, password: string): Promise<Problems | null> {
  const answer = await apiClient.POST('/api/account/new-email', { body: { email, password } })
  try {
    read(answer)
    return null
  } catch (error) {
    if (error instanceof Problem) return { '': [error.message] }
    throw error
  }
}

/** The address that a link from an email would give them, or null when the link doesn't work, or isn't theirs. */
export async function getNewEmail(key: string) {
  const { data, response } = await apiClient.POST('/api/account/change-email/check', { body: { key } })
  return response.status === 404 ? null : read({ data, response }).email
}

export async function changeEmail(key: string) {
  read(await apiClient.POST('/api/account/change-email', { body: { key } }))
}

const VERIFY = '/api/auth/browser/v1/auth/email/verify'

/** The address and username that a link from an email would confirm, or null when the link doesn't work any more. */
export async function getConfirmation(key: string) {
  const params = { header: { 'X-Email-Verification-Key': key } }
  const { data, response } = await apiClient.GET(VERIFY, { params })
  if (response.status === 400) return null
  const { email, user } = read({ data, response }).data
  return { email, username: user.username }
}

/** Also signs them in, in the browser where they signed up or in a moment ago. */
export async function confirmEmail(key: string) {
  const { error, response } = await apiClient.POST(VERIFY, { body: { key } })
  return doneWithoutSigningIn(response) ? null : problemsIn(response, error)
}

/** Emails a link to choose a new password. The answer is the same when nobody has that address. */
export async function requestPassword(email: string) {
  const { error, response } = await apiClient.POST('/api/auth/browser/v1/auth/password/request', { body: { email } })
  return problemsIn(
    response,
    error,
    'Too many tries. If we sent you a link today, it still works. Look in your spam folder too.',
  )
}

const RESET = '/api/auth/browser/v1/auth/password/reset'

/** Whose password a link from an email would change, or null when the link doesn't work any more. */
export async function getReset(key: string) {
  const params = { header: { 'X-Password-Reset-Key': key } }
  const { data, response } = await apiClient.GET(RESET, { params })
  if (response.status === 400) return null
  return { username: read({ data, response }).data.user?.username }
}

/** Every browser that they are signed in with has to sign in again. */
export async function resetPassword(key: string, password: string) {
  const { error, response } = await apiClient.POST(RESET, { body: { key, password } })
  return doneWithoutSigningIn(response) ? null : problemsIn(response, error)
}

export async function deleteAccount(password: string) {
  read(await apiClient.POST('/api/privacy/delete-account', { body: { password } }))
}

/** allauth answers 401 when a link from an email did its work, and the person isn't signed in. */
const doneWithoutSigningIn = (response: Response) => response.status === 401

/** Null when it worked. `tooMany` is for someone who reached a limit that isn't about how busy the site is. */
function problemsIn(
  response: Response,
  error: unknown,
  tooMany = 'Too many tries. Wait a few minutes.',
): Problems | null {
  // 409 means this browser is already signed in.
  if (response.ok || response.status === 409) return null
  if (response.status === 429) {
    // In seconds. Only our own limits have it: a few when the site is busy, and a day for new accounts.
    const wait = Number(response.headers.get('Retry-After'))
    if (!wait) return { '': [tooMany] }
    return {
      '': [
        wait < 60
          ? 'The site is busy. Try again in a few seconds.'
          : 'Too many new accounts today. Try again tomorrow.',
      ],
    }
  }

  const problems: Problems = {}
  if (response.status === 400) {
    const { errors = [] } = error as components['schemas']['ErrorResponse']
    for (const { param = '', message } of errors) (problems[param] ??= []).push(message)
  }
  return Object.keys(problems).length ? problems : { '': ['Something went wrong. Try again.'] }
}
