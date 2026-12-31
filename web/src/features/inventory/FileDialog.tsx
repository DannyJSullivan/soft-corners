import { Link } from '@tanstack/react-router'
import { useEffect, useRef, useState } from 'react'

import { count } from '../../ui/cards'
import { Dialog } from '../../ui/Dialog'
import { FilePicker } from '../../ui/FilePicker'
import { useAction } from '../../ui/useAction'
import { exportLink, importCards, type ImportPreview, openFile, previewImport, type RowNote } from './csvFiles'
import { useRefresh } from './inventory'

type Props = {
  /** The user has no cards yet, so there is nothing to export. */
  first?: boolean
  onClose: () => void
}

/** Saves every card as a CSV file, or adds the cards of one. */
export function FileDialog({ first, onClose }: Props) {
  return (
    <Dialog title={first ? 'Import' : 'Import or export'} closeLabel="Close" onClose={onClose}>
      {!first && (
        <section className="file-part">
          <h3>Export</h3>
          <p>
            A CSV file with every card in all of your inventories, sold ones too. Photos and your price record aren’t
            in it. <Link to="/account">Your account page</Link> has a download with everything.
          </p>
          <a className="button" {...exportLink()}>
            Download the file
          </a>
        </section>
      )}
      <section className="file-part">
        {!first && <h3>Import</h3>}
        <Import first={first} />
      </section>
    </Dialog>
  )
}

function Import({ first }: Pick<Props, 'first'>) {
  const [file, setFile] = useState<File>()
  const [preview, setPreview] = useState<ImportPreview>()
  const [done, setDone] = useState<ImportPreview>()
  const { busy, problem, run } = useAction()
  const refresh = useRefresh()

  // The page behind loads again when this closes and not before, because the page of someone's first inventory
  // then makes way for that inventory, and would take what is said here with it.
  const page = useRef({ isOld: false, isClosed: false })
  useEffect(() => {
    const { current } = page
    current.isClosed = false
    return () => {
      current.isClosed = true
      if (current.isOld) void refresh()
    }
  }, [refresh])

  const pick = ([picked]: File[]) =>
    void run(async () => {
      setFile(undefined)
      setPreview(undefined)
      setDone(undefined)
      if (!picked) return
      const opened = await openFile(picked)
      setPreview(await previewImport(opened))
      setFile(opened)
    })

  const add = (chosen: File) =>
    void run(async () => {
      page.current.isOld = true // also after an error, which can come after the cards were added
      try {
        setDone(await importCards(chosen))
      } finally {
        if (page.current.isClosed) void refresh()
      }
    })

  const adds = preview?.adds ?? 0
  return (
    <>
      <p>
        Pick a file that was exported here, or one with the same columns. You see what it adds before anything is
        saved.
        {first && (
          <>
            {' '}
            To fill one in yourself, <a {...exportLink()}>download an empty file</a>.
          </>
        )}
      </p>
      {file && <strong>{file.name}</strong>}
      {preview && <Outcome found={done ?? preview} isDone={!!done} />}
      {problem && (
        <p className="problem" role="alert">
          {problem}
        </p>
      )}
      <div className="button-row">
        {file && !done && adds > 0 && (
          <button type="button" className="main-button" disabled={busy} onClick={() => add(file)}>
            Add {count(adds, 'card')}
          </button>
        )}
        <FilePicker accept=".csv,text/csv" disabled={busy} onPick={pick}>
          {preview ? 'Pick another file' : 'Pick a file'}
        </FilePicker>
        {busy && <span role="status">One moment…</span>}
      </div>
    </>
  )
}

/** What importing a file does, or what it did. */
function Outcome({ found, isDone }: { found: ImportPreview; isDone: boolean }) {
  const { adds, already_here, inventories, problem_count, problems, warning_count, warnings, notes } = found
  return (
    <>
      <div role="status">
        <p>
          {isDone ? `Added ${count(adds, 'card')}.` : adds ? `${count(adds, 'new card')}.` : 'No new cards.'}
          {already_here > 0 && ` Already here, and left as they are: ${already_here.toLocaleString('en-US')}.`}
        </p>
        {inventories.length > 0 && (
          <ul className="secondary">
            {inventories.map(({ name, cards, is_new }) => (
              <li key={name}>
                {name}
                {is_new && !isDone && ' (new inventory)'}: {count(cards, 'card')}
              </li>
            ))}
          </ul>
        )}
      </div>
      {notes.map((note) => (
        <p key={note} className="secondary">
          {note}
        </p>
      ))}
      <RowNotes
        title={`${count(problem_count, 'row')} ${isDone ? 'left out' : 'can’t be added'}`}
        total={problem_count}
        rows={problems}
      />
      <RowNotes title={`${count(warning_count, 'card')} to check`} total={warning_count} rows={warnings} />
    </>
  )
}

function RowNotes({ title, total, rows }: { title: string; total: number; rows: RowNote[] }) {
  if (!total) return null
  return (
    <div className="row-notes">
      <strong>{title}</strong>
      <ul tabIndex={0} aria-label={title}>
        {rows.map(({ row, card, text }) => (
          <li key={row}>
            Row {row}
            {card && `, ${card}`}
            <div className="secondary">{text}</div>
          </li>
        ))}
        {total > rows.length && <li>And {(total - rows.length).toLocaleString('en-US')} more</li>}
      </ul>
    </div>
  )
}
