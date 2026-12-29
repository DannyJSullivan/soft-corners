import type { components } from '../../api/schema'
import { apiClient } from '../../apiClient'
import { Problem } from '../../ui/useAction'
import { read } from './inventory'

type Schemas = components['schemas']
export type Photo = Schemas['Photo']
export type CardPhotos = Schemas['CardPhotos']
export type Side = Schemas['PhotoSide']
type Limits = Schemas['PhotoLimits']

const MOST_PICKED = 50_000_000 // bytes, before it is made smaller
const QUALITIES = [0.85, 0.7, 0.5] // the first one that is small enough to send

// --- calls -----------------------------------------------------------------------------

/** The links in the answer stop working after 10 to 15 minutes. */
export async function getPhotos(item_id: number): Promise<CardPhotos> {
  return read(await apiClient.GET('/api/inventory/items/{item_id}/photos', { params: { path: { item_id } } }))
}

export async function removePhoto(photo_id: number): Promise<CardPhotos> {
  return read(await apiClient.DELETE('/api/inventory/photos/{photo_id}', { params: { path: { photo_id } } }))
}

/** Sends a smaller copy of the picture, without its place or anything else about it, and keeps that. */
export async function addPhoto(item_id: number, side: Side, file: File, limits: Limits): Promise<CardPhotos> {
  const { large, small } = await shrink(file, limits)
  const params = { path: { item_id } }
  const sizes = { size: large.size, small_size: small.size }
  const { upload, url, small_url } = read(
    await apiClient.POST('/api/inventory/items/{item_id}/photos/upload', { params, body: sizes }),
  )
  await Promise.all([send(url, large), send(small_url, small)])
  return read(await apiClient.POST('/api/inventory/items/{item_id}/photos', { params, body: { upload, side } }))
}

/** Straight to the photo store. The link allows only this size and type. */
async function send(url: string, body: Blob) {
  const answer = await fetch(url, { method: 'PUT', body, headers: { 'Content-Type': body.type } }).catch(() => null)
  if (!answer?.ok) throw new Problem('The photo could not be sent. Try again.')
}

// --- making it smaller -----------------------------------------------------------------

async function shrink(file: File, { long_side, small_side, bytes }: Limits) {
  if (file.size > MOST_PICKED) throw new Problem('This file is larger than 50 MB. Pick a smaller one.')
  const picture = new Image()
  picture.src = URL.createObjectURL(file)
  try {
    // An <img> turns the picture the right way up, which the file only says in the part that is left out.
    await picture.decode()
    const large = draw(picture, picture.naturalWidth, picture.naturalHeight, long_side)
    const small = draw(large, large.width, large.height, small_side)
    return { large: await jpeg(large, bytes), small: await jpeg(small, bytes) }
  } catch (error) {
    if (error instanceof Problem) throw error
    throw new Problem('This file could not be opened. Pick a JPEG photo.')
  } finally {
    URL.revokeObjectURL(picture.src)
  }
}

function draw(picture: CanvasImageSource, width: number, height: number, longest: number): HTMLCanvasElement {
  const scale = Math.min(1, longest / Math.max(width, height))
  const canvas = document.createElement('canvas')
  canvas.width = Math.max(1, Math.round(width * scale))
  canvas.height = Math.max(1, Math.round(height * scale))
  const context = canvas.getContext('2d')
  if (!context) throw new Error('This browser cannot draw')
  context.imageSmoothingQuality = 'high'
  context.fillStyle = '#ffffff' // a JPEG has no transparent parts, and they would turn black
  context.fillRect(0, 0, canvas.width, canvas.height)
  context.drawImage(picture, 0, 0, canvas.width, canvas.height)
  return canvas
}

async function jpeg(canvas: HTMLCanvasElement, most: number): Promise<Blob> {
  for (const quality of QUALITIES) {
    const drawn = await new Promise<Blob | null>((done) => canvas.toBlob(done, 'image/jpeg', quality))
    if (!drawn) break
    const plain = onlyPicture(new Uint8Array(await drawn.arrayBuffer()))
    if (plain.size <= most) return plain
  }
  throw new Problem('This photo could not be made small enough. Pick another one.')
}

// The parts of a JPEG that its picture is read with. rules/photos.py in the API refuses a file with any other.
const NEEDED = [0xc0, 0xc1, 0xc2, 0xc4, 0xda, 0xdb, 0xdd]
const PICTURE = 0xda
const END = 0xd9

/** Leaves out notes that a browser may have added to what it drew, such as the time or the kind of phone. */
function onlyPicture(file: Uint8Array<ArrayBuffer>): Blob {
  const byte = (at: number) => file[at] ?? 0
  const parts = [file.subarray(0, 2)]
  let start = 2
  while (start < file.length && byte(start + 1) !== END) {
    const kind = byte(start + 1)
    let end = start + 2 + byte(start + 2) * 256 + byte(start + 3)
    // The picture itself follows its part, up to the next 0xFF that isn't one of its own.
    if (kind === PICTURE) while (end < file.length && !(byte(end) === 0xff && isNewPart(byte(end + 1)))) end++
    if (NEEDED.includes(kind)) parts.push(file.subarray(start, end))
    start = end
  }
  return new Blob([...parts, new Uint8Array([0xff, END])], { type: 'image/jpeg' })
}

const isNewPart = (after: number) => after !== 0 && !(after >= 0xd0 && after <= 0xd7)
