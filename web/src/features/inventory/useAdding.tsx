import './inventory.css'

import { useEffect, useState } from 'react'

import type { CardInfo, Owned, Version } from '../../ui/cards'
import { useAction } from '../../ui/useAction'
import { AddDialog } from './AddDialog'
import {
  createInventory,
  type Desk,
  getDesk,
  getOwned,
  rememberInventory,
  useRefresh,
  usualInventory,
} from './inventory'
import { NameDialog } from './NameDialog'

type Card = CardInfo & { versions: Version[]; version_count: number }

/** Lets a page add its cards to an inventory: what the user owns of them, and the dialog to draw. A page that
 * changes them in another way calls `changed`. */
export function useAdding(signedIn: boolean, cards: Card[]) {
  const [owned, setOwned] = useState<Map<number, Owned>>(new Map())
  const [changes, setChanges] = useState(0)
  const [adding, setAdding] = useState<{ card: Card; version?: Version; desk: Desk }>()
  const [added, setAdded] = useState<string>()
  const { busy, problem, run } = useAction()
  const refresh = useRefresh()

  const ids = cards.map(({ id }) => id).join()
  useEffect(() => {
    if (!signedIn || !ids) return
    let wanted = true
    getOwned(ids.split(',').map(Number))
      .then((found) => wanted && setOwned(found))
      .catch(console.error) // the page works without it
    return () => {
      wanted = false
    }
  }, [signedIn, ids, changes])

  useEffect(() => {
    if (!added) return
    const timer = setTimeout(() => setAdded(undefined), 5000)
    return () => clearTimeout(timer)
  }, [added])

  const changed = () => {
    setChanges(changes + 1)
    void refresh()
  }
  if (!signedIn) return { keeping: undefined, dialog: null, changes, changed }

  const choose = ({ id }: { id: number }, version?: Version) => {
    const card = cards.find((other) => other.id === id)
    if (!card) return
    setAdded(undefined)
    void run(async () => setAdding({ card, version, desk: await getDesk() }))
  }
  const add = (version: Version) => {
    const card = cards.find(({ versions }) => versions.includes(version))
    if (card) choose(card, version)
  }
  const close = () => setAdding(undefined)
  const inventory = adding && usualInventory(adding.desk.overview.inventories)
  const message = busy ? 'One moment…' : (problem ?? added)

  return {
    changes,
    changed,
    keeping: { owned, add, choose: (card: { id: number }) => choose(card) },
    dialog: (
      <>
        <div role="status">{message && <p className="toast">{message}</p>}</div>
        {adding && !inventory && (
          <NameDialog
            title="Name your first inventory"
            name="Main collection"
            button="Next"
            save={async (name) => {
              await createInventory(name)
              setAdding({ ...adding, desk: await getDesk() })
              void refresh()
            }}
            onClose={close}
          />
        )}
        {adding && inventory && (
          <AddDialog
            {...adding}
            owned={owned}
            inventory={inventory}
            onClose={close}
            onAdded={(id, text) => {
              rememberInventory(id)
              close()
              setAdded(text)
              changed()
            }}
          />
        )}
      </>
    ),
  }
}
