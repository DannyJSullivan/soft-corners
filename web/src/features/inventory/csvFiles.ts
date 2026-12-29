import type { components } from '../../api/schema'
import { apiClient } from '../../apiClient'
import { today } from '../../ui/days'
import { Problem } from '../../ui/useAction'
import { read } from './inventory'

type Schemas = components['schemas']
export type ImportPreview = Schemas['ImportPreview']
export type RowNote = Schemas['RowNote']

const MOST_BYTES = 4_000_000 // as in rules/csv_file.py in the API, which never sees a file that is much larger

/** For a link that saves every card of the user as a file. */
export function exportLink() {
  return { href: '/api/inventory/export', download: `soft-corners-${today()}.csv` }
}

/** Keeps what the file says now, because a spreadsheet can save it again between the preview and the import. */
export async function openFile(file: File): Promise<File> {
  if (file.size > MOST_BYTES) throw new Problem('This file is larger than 4 MB. Split it into smaller ones.')
  try {
    return new File([await file.arrayBuffer()], file.name)
  } catch {
    throw new Problem('This file could not be opened. Pick it again.')
  }
}

/** What importing the file would do. */
export async function previewImport(file: File): Promise<ImportPreview> {
  return read(await apiClient.POST('/api/inventory/import/preview', { body: form(file) }))
}

/** Adds the cards that aren't here yet, and answers with what it did. */
export async function importCards(file: File): Promise<ImportPreview> {
  return read(await apiClient.POST('/api/inventory/import', { body: form(file) }))
}

/** The API's description calls a file text, because JSON has no word for it. */
function form(file: File) {
  const body = new FormData()
  body.append('file', file)
  return body as unknown as { file: string }
}
