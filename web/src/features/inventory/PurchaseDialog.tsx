import { useEffect, useState } from 'react'

import { versionName } from '../../ui/cards'
import { Dialog } from '../../ui/Dialog'
import { money } from '../../ui/money'
import { MoneyField } from '../../ui/MoneyField'
import { Swatch } from '../../ui/Swatch'
import { useAction } from '../../ui/useAction'
import { type Bought, NEW, purchaseDetails, typedMoney, whatChanged } from './fields'
import { getPurchase, type PurchasedCard, type PurchasePage, updatePurchase } from './inventory'
import { NewPurchase } from './PurchaseFields'

type Props = { id: number; onClose: () => void; onSaved: () => void }

/** One purchase: what was paid, and each card's share of it. */
export function PurchaseDialog({ id, onClose, onSaved }: Props) {
  const [purchase, setPurchase] = useState<PurchasePage>()
  const { problem, run } = useAction()

  useEffect(() => {
    let wanted = true
    void run(async () => {
      const found = await getPurchase(id)
      if (wanted) setPurchase(found)
    })
    return () => {
      wanted = false
    }
  }, [id])

  return (
    <Dialog title="Purchase" onClose={onClose}>
      {purchase ? (
        <PurchaseForm purchase={purchase} onClose={onClose} onSaved={onSaved} />
      ) : (
        <p role={problem ? 'alert' : 'status'} className={problem ? 'problem' : undefined}>
          {problem ?? 'One moment…'}
        </p>
      )}
    </Dialog>
  )
}

type FormProps = Omit<Props, 'id'> & { purchase: PurchasePage }

function PurchaseForm({ purchase, onClose, onSaved }: FormProps) {
  const { id, cards, not_given } = purchase
  const [before] = useState<Bought>({
    pick: NEW,
    day: purchase.purchased_on ?? '',
    source: purchase.source ?? '',
    total: typedMoney(purchase.total_cost),
  })
  const [now, setNow] = useState(before)
  // Only the shares that were changed here.
  const [typed, setTyped] = useState<Record<number, string>>({})
  const { busy, problem, run } = useAction()
  const changed = now !== before || Object.keys(typed).length > 0

  async function save() {
    const changes = whatChanged(purchaseDetails(before), purchaseDetails(now))
    const shares = cards
      .filter((card) => (typed[card.item_id] ?? typedShare(card)) !== typedShare(card))
      .map(({ item_id }) => ({ item_id, share: typed[item_id] || null }))
    if (!Object.keys(changes).length && !shares.length) return onClose()
    await updatePurchase(id, { ...changes, shares })
    onSaved()
  }

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault()
        void run(save)
      }}
    >
      <NewPurchase bought={now} onChange={(details) => setNow({ ...now, ...details })} />
      <p className="secondary">
        {cards.length === 1
          ? 'The total is everything paid, with tax and shipping.'
          : 'The total is everything paid, with tax and shipping. Type a share to keep it. The other cards split what is left.'}
      </p>
      <ul className="share-list">
        {cards.map((card) => (
          <li key={card.item_id}>
            <Swatch version={card.version} />
            <div>
              <strong>{card.card.name}</strong>
              <p className="secondary">
                {[card.card.number, versionName(card.version), card.sku, card.is_sold && 'Sold']
                  .filter(Boolean)
                  .join(', ')}
              </p>
            </div>
            <MoneyField
              label="Share"
              value={typed[card.item_id] ?? typedShare(card)}
              onChange={(share) => setTyped({ ...typed, [card.item_id]: share })}
              // An even split changes with every other field, and the API works it out.
              placeholder={changed || card.is_typed ? 'Even split' : typedMoney(card.share)}
            />
          </li>
        ))}
      </ul>
      {!changed && Number(not_given) > 0 && (
        <p role="status">{money(not_given ?? 0)} of the total is not given to a card yet.</p>
      )}
      {problem && (
        <p className="problem" role="alert">
          {problem}
        </p>
      )}
      <div className="button-row">
        <button type="submit" className="main-button" disabled={busy}>
          Save
        </button>
        <button type="button" onClick={onClose}>
          Cancel
        </button>
      </div>
    </form>
  )
}

const typedShare = ({ is_typed, share }: PurchasedCard) => (is_typed ? typedMoney(share) : '')
