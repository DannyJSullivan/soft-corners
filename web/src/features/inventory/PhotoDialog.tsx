import { type MouseEvent, type ReactNode, useCallback, useEffect, useRef, useState } from 'react'

import { type CardInfo, count, type Version } from '../../ui/cards'
import { Dialog } from '../../ui/Dialog'
import { useAction } from '../../ui/useAction'
import { CardHeading } from './CardHeading'
import { addPhoto, type CardPhotos, getPhotos, type Photo, removePhoto, type Side } from './photos'

export type PhotographedCopy = { id: number; name: string }

type Props = {
  card: CardInfo
  version: Version
  /** Each copy has photos of its own, so with several there is a choice. */
  copies: PhotographedCopy[]
  /** A photo was added or removed. An upload can end after the window was closed. */
  onChanged: () => void
  onClose: () => void
}

const SIDES: Record<Side, string> = { front: 'Front', back: 'Back', other: 'Close-up' }

/** The photos of a physical card: its front, its back and close-ups, to add, look at closely and remove. */
export function PhotoDialog({ card, version, copies, onChanged, onClose }: Props) {
  const [copy, setCopy] = useState(copies[0]?.id ?? 0)
  return (
    <Dialog title="Photos" closeLabel="Done" full onClose={onClose}>
      <CardHeading card={card} version={version}>
        {copies.length === 1 && <span className="secondary">{copies[0]?.name}</span>}
      </CardHeading>
      {copies.length > 1 && (
        <label className="field photo-copy">
          Copy
          <select value={copy} onChange={({ target }) => setCopy(Number(target.value))}>
            {copies.map(({ id, name }) => (
              <option key={id} value={id}>
                {name}
              </option>
            ))}
          </select>
        </label>
      )}
      <CopyPhotos key={copy} item={copy} onChanged={onChanged} />
    </Dialog>
  )
}

function CopyPhotos({ item, onChanged }: { item: number; onChanged: () => void }) {
  const [found, setFound] = useState<CardPhotos>()
  const [opened, setOpened] = useState<number>()
  const { busy, problem, run } = useAction()

  const load = useCallback(() => run(async () => setFound(await getPhotos(item))), [item])
  useEffect(() => {
    void load()
  }, [load])

  if (!found) {
    return problem ? (
      <p className="problem photo-note" role="alert">
        {problem}
      </p>
    ) : (
      <p className="secondary photo-note">One moment…</p>
    )
  }

  const { photos, limits } = found
  const closeUps = photos.filter(({ side }) => side === 'other')
  const room = limits.photos - photos.length
  const photo = photos.find(({ id }) => id === opened)

  const add = (side: Side, files: File[]) =>
    void run(async () => {
      let added = false
      try {
        for (const file of files) {
          setFound(await addPhoto(item, side, file, limits))
          added = true
        }
      } finally {
        if (added) onChanged()
      }
    })

  const picker = (side: Side, text: ReactNode) => (
    <PhotoPicker several={side === 'other'} disabled={busy || room < 1} onPick={(files) => add(side, files)}>
      {text}
    </PhotoPicker>
  )
  const shown = (one: Photo, name: string) => (
    <button type="button" className="photo" aria-label={`Look at ${name}`} onClick={() => setOpened(one.id)}>
      <PhotoImage photo={one} small onExpired={load} />
    </button>
  )

  return (
    <div className="photos">
      <p className="secondary">
        Show the condition before you put the card away. Photos are made smaller, and where they were taken is left
        out.
      </p>
      <div className="photo-sides">
        {(['front', 'back'] as const).map((side) => {
          const taken = photos.find((one) => one.side === side)
          return (
            <section key={side} aria-label={SIDES[side]}>
              <h3>{SIDES[side]}</h3>
              {taken ? shown(taken, `the ${side}`) : picker(side, `Add ${side}`)}
            </section>
          )
        })}
      </div>
      <section aria-label="Close-ups">
        <h3>Close-ups</h3>
        <div className="close-ups">
          {closeUps.map((one, index) => (
            <div key={one.id}>{shown(one, `close-up ${index + 1}`)}</div>
          ))}
          {picker('other', closeUps.length ? 'Add more' : 'Add close-ups')}
        </div>
      </section>
      <p className="secondary" role="status">
        {busy
          ? 'One moment…'
          : room < 1
            ? `This card has ${limits.photos} photos, which is the most it can have.`
            : `${count(photos.length, 'photo')}, and room for ${room} more`}
      </p>
      {problem && (
        <p className="problem" role="alert">
          {problem}
        </p>
      )}
      {photo && (
        <PhotoView
          key={photo.id}
          photo={photo}
          busy={busy}
          problem={problem}
          onExpired={load}
          onReplace={photo.side === 'other' ? undefined : (files) => add(photo.side, files)}
          onRemove={() =>
            void run(async () => {
              setFound(await removePhoto(photo.id))
              onChanged()
            })
          }
          onClose={() => setOpened(undefined)}
        />
      )}
    </div>
  )
}

type ImageProps = { photo: Photo; small?: boolean; onExpired: () => void }

/** Asks for new links when this one has run out. The API gives the same link for five minutes, and the browser
 * doesn't try an address again that failed, so a photo that can't be loaded isn't asked for over and over. */
function PhotoImage({ photo, small, onExpired }: ImageProps) {
  return <img src={small ? photo.small_url : photo.url} alt={SIDES[photo.side]} onError={onExpired} />
}

type PickerProps = {
  several?: boolean
  disabled?: boolean
  onPick: (files: File[]) => void
  children: ReactNode
}

/** A phone offers its camera here too. Asking for a JPEG makes an iPhone turn its own format into one. */
function PhotoPicker({ several, disabled, onPick, children }: PickerProps) {
  return (
    <label className="button photo-picker" data-disabled={disabled || undefined}>
      <input
        type="file"
        accept="image/jpeg"
        multiple={several}
        disabled={disabled}
        onChange={({ target }) => {
          const files = [...(target.files ?? [])]
          target.value = '' // so that the same file can be picked again after a problem
          if (files.length) onPick(files)
        }}
      />
      {children}
    </label>
  )
}

type ViewProps = {
  photo: Photo
  busy: boolean
  problem?: string
  onExpired: () => void
  onReplace?: (files: File[]) => void
  onRemove: () => void
  onClose: () => void
}

/** One photo as large as the screen allows, or in its full size to look at a corner. */
function PhotoView({ photo, busy, problem, onExpired, onReplace, onRemove, onClose }: ViewProps) {
  const [zoomed, setZoomed] = useState(false)
  const [removing, setRemoving] = useState(false)
  const frame = useRef<HTMLDivElement>(null)
  const place = useRef({ x: 0.5, y: 0.5 })

  // Keeps the spot that was tapped in the middle.
  useEffect(() => {
    const box = frame.current
    if (!zoomed || !box) return
    box.scrollLeft = place.current.x * box.scrollWidth - box.clientWidth / 2
    box.scrollTop = place.current.y * box.scrollHeight - box.clientHeight / 2
  }, [zoomed])

  function zoom({ clientX, clientY, detail, currentTarget }: MouseEvent) {
    const { left, top, width, height } = currentTarget.getBoundingClientRect()
    const { naturalWidth, naturalHeight } = currentTarget.querySelector('img') ?? {}
    // A keyboard has no spot, so that is the middle.
    place.current = { x: 0.5, y: 0.5 }
    if (detail && naturalWidth && naturalHeight) {
      // The picture is in the middle of the button, which has empty space beside or above it.
      const scale = Math.min(width / naturalWidth, height / naturalHeight)
      place.current.x += (clientX - left - width / 2) / (naturalWidth * scale)
      place.current.y += (clientY - top - height / 2) / (naturalHeight * scale)
    }
    setZoomed(!zoomed)
  }

  return (
    <Dialog title={SIDES[photo.side]} closeLabel="Back" wide onClose={onClose}>
      <div ref={frame} className="photo-frame" data-zoomed={zoomed || undefined}>
        <button type="button" aria-label={zoomed ? 'Show all of it' : 'Zoom in'} onClick={zoom}>
          <PhotoImage photo={photo} onExpired={onExpired} />
        </button>
      </div>
      {problem && (
        <p className="problem" role="alert">
          {problem}
        </p>
      )}
      <div className="button-row">
        {removing ? (
          <>
            <span>Remove this photo? It can’t be undone.</span>
            <button type="button" onClick={() => setRemoving(false)}>
              Cancel
            </button>
            <button type="button" className="main-button" disabled={busy} onClick={onRemove}>
              Remove
            </button>
          </>
        ) : (
          <>
            {onReplace && (
              <PhotoPicker disabled={busy} onPick={onReplace}>
                {busy ? 'One moment…' : 'Replace'}
              </PhotoPicker>
            )}
            <button type="button" disabled={busy} onClick={() => setRemoving(true)}>
              Remove photo
            </button>
          </>
        )}
      </div>
    </Dialog>
  )
}
