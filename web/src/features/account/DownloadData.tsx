import { useEffect, useRef, useState } from 'react'

import { count } from '../../ui/cards'
import { useAction } from '../../ui/useAction'
import { type Download, getDownload, savePart } from './download'

/** Saves everything the site has about someone as a ZIP, or as several when there are many photos. */
export function DownloadData() {
  const { busy, problem, run } = useAction()
  const [found, setFound] = useState<Download>()
  const [saved, setSaved] = useState<number[]>([])
  const [missing, setMissing] = useState<string[]>([])
  const [photos, setPhotos] = useState({ done: 0, all: 0 })
  const running = useRef<AbortController>(null)
  useEffect(() => () => running.current?.abort(), [])

  const save = async (download: Download, part: number) => {
    const controller = (running.current = new AbortController())
    setPhotos({ done: 0, all: download.parts[part]?.photos.length ?? 0 })
    setMissing([])
    setMissing(
      await savePart(download, part, (done) => setPhotos((now) => ({ ...now, done })), controller.signal),
    )
    setSaved((before) => [...before, part])
  }

  const start = () =>
    void run(async () => {
      setFound(undefined)
      setSaved([])
      setPhotos({ done: 0, all: 0 })
      const download = await getDownload()
      // Browsers stop a page that saves several files by itself, so each part has a button.
      if (download.parts.length > 1) setFound(download)
      else await save(download, 0)
    })

  const parts = found?.parts ?? []
  return (
    <section className="panel" aria-labelledby="download-data">
      <h2 id="download-data">Download your data</h2>
      <p>
        Everything we have about you, in a ZIP file: your cards as a CSV file that you can import again, your
        inventories, saved sales, daily values, photos and account details.
      </p>
      <button type="button" disabled={busy} onClick={start}>
        {busy && !found ? 'One moment…' : 'Download your data'}
      </button>
      {parts.length > 1 && (
        <>
          <p>Your photos don’t fit in one file. Download each part. The first one also has everything else.</p>
          <ul className="download-parts">
            {parts.map((part, n) => (
              <li key={n}>
                <button type="button" disabled={busy} onClick={() => found && void run(() => save(found, n))}>
                  Download part {n + 1}
                </button>
                <span className="secondary">
                  {count(part.photos.length, 'photo')}, up to {Math.ceil(part.bytes / 1_000_000)} MB
                  {saved.includes(n) && ' · Downloaded'}
                </span>
              </li>
            ))}
          </ul>
        </>
      )}
      {busy && photos.all > 0 && (
        <label className="download-progress">
          {photos.done.toLocaleString('en-US')} of {count(photos.all, 'photo')}
          <progress value={photos.done} max={photos.all} />
        </label>
      )}
      {/* Always there, because a screen reader only reads what changes inside it. */}
      <div role="status">
        {!busy && !problem && saved.length > 0 && (
          <p>{parts.length > 1 ? `Part ${saved.at(-1)! + 1} is downloaded.` : 'Your data is downloaded.'}</p>
        )}
        {!busy && missing.length > 0 && (
          <p>
            {count(missing.length, 'photo')} could not be found in our storage. The file missing-photos.txt in the ZIP
            has the {missing.length === 1 ? 'name' : 'names'}.
          </p>
        )}
      </div>
      {problem && (
        <p className="problem" role="alert">
          {problem}
        </p>
      )}
    </section>
  )
}
