import { downloadZip } from 'client-zip'

import type { components } from '../../api/schema'
import { apiClient, read } from '../../apiClient'
import { today } from '../../ui/days'
import { Problem } from '../../ui/useAction'

type Schemas = components['schemas']
export type Download = Schemas['Download']
type PhotoFile = Schemas['PhotoFile']

const AT_ONCE = 6 // photos on their way at the same time
const WAITS = [1, 3, 9] // seconds before a photo that didn't arrive is asked for again

/** Every file but the photos, and which photos go in which part. */
export async function getDownload(): Promise<Download> {
  return read(await apiClient.GET('/api/privacy/download'))
}

/** Makes one ZIP and saves it. Answers with the photos that the photo store no longer has. Any other photo that
 * doesn't arrive is an error, so that nobody keeps a ZIP with photos missing from it without knowing. */
export async function savePart(
  { files, parts, links_at_once }: Download,
  part: number,
  onPhoto: (done: number) => void,
  signal: AbortSignal,
): Promise<string[]> {
  const missing: string[] = []
  const photos = parts[part]?.photos ?? []
  let failure: unknown

  async function* contents() {
    if (part === 0) for (const { name, text } of files) yield { name, input: text }
    try {
      let done = 0
      for await (const { photo, body } of arriving(photos, links_at_once, signal)) {
        if (body) yield { name: photo.name, input: body, lastModified: new Date(photo.added) }
        else missing.push(photo.name)
        onPhoto(++done)
      }
    } catch (error) {
      failure = error // the ZIP only says that it failed
      throw error
    }
    if (missing.length) yield { name: 'missing-photos.txt', input: missingText(missing) }
  }

  const zip = await downloadZip(contents())
    .blob()
    .catch((error: unknown) => {
      throw failure ?? error
    })
  signal.throwIfAborted()
  const which = parts.length > 1 ? `-part-${part + 1}-of-${parts.length}` : ''
  saveFile(zip, `soft-corners-data-${today()}${which}.zip`)
  return missing
}

const missingText = (names: string[]) =>
  ['These photos are no longer in our storage, so they are not in this file:', '', ...names, ''].join('\r\n')

/** The photos in their order, a few of them on their way ahead of the one that is next. */
async function* arriving(photos: PhotoFile[], links_at_once: number, signal: AbortSignal) {
  // The links stop working after a while, so each batch gets its own when it is needed.
  for (let start = 0; start < photos.length; start += links_at_once) {
    const batch = photos.slice(start, start + links_at_once)
    const query = { photo: batch.map(({ id }) => id) }
    const links = read(await apiClient.GET('/api/privacy/download/photos', { params: { query }, signal }))
    const urls = new Map(links.map(({ id, url }) => [id, url]))
    const coming: Promise<{ photo: PhotoFile; body: Blob | null }>[] = []
    for (const photo of batch) {
      const next = getPhoto(urls.get(photo.id), signal).then((body) => ({ photo, body }))
      next.catch(() => {}) // it is thrown below, when it is this one's turn
      coming.push(next)
      if (coming.length === AT_ONCE) yield await coming.shift()!
    }
    for (const next of coming) yield await next
  }
}

/** Null when there is no such photo any more. */
async function getPhoto(url: string | undefined, signal: AbortSignal): Promise<Blob | null> {
  if (!url) return null
  for (const wait of [...WAITS, null]) {
    try {
      // Not from the browser's cache: a photo that a page showed is kept without the permission to read it here.
      const answer = await fetch(url, { cache: 'no-store', signal })
      if (answer.status === 404) return null
      if (answer.ok) return await answer.blob()
    } catch {
      signal.throwIfAborted()
    }
    if (wait) await new Promise((go) => setTimeout(go, wait * 1000))
  }
  throw new Problem('One of your photos did not arrive, so nothing was saved. Try again.')
}

function saveFile(body: Blob, name: string) {
  const link = document.createElement('a')
  link.href = URL.createObjectURL(body)
  link.download = name
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 60_000) // the browser may still be reading it
}
