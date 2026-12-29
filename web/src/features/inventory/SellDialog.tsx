import { useState } from 'react'

import { count } from '../../ui/cards'
import { today } from '../../ui/days'
import { Dialog } from '../../ui/Dialog'
import { MoneyField } from '../../ui/MoneyField'
import { useAction } from '../../ui/useAction'
import { CardHeading } from './CardHeading'
import { typedMoney } from './fields'
import { type Item, itemName, type Line, sellItems, undoSale } from './inventory'

type Props = {
  line: Line
  /** The copies on this line that sold. */
  items: Item[]
  onClose: () => void
  onSaved: () => void
}

type Amounts = { price: string; costs: string }

/** Marks copies as sold, or corrects their sale. Copies sold together split one price. */
export function SellDialog({ line, items, onClose, onSaved }: Props) {
  const several = items.length > 1
  const [first] = items
  const [day, setDay] = useState((items.every((item) => item.sold_on === first?.sold_on) && first?.sold_on) || today())
  // What each copy sold for is known by now, even if they were sold together.
  const [each, setEach] = useState(several && line.is_sold)
  const [together, setTogether] = useState<Amounts>({ price: '', costs: '' })
  const [alone, setAlone] = useState<Amounts[]>(() =>
    items.map(({ sold_price, selling_costs }) => ({
      price: typedMoney(sold_price),
      costs: typedMoney(selling_costs),
    })),
  )
  const { busy, problem, run } = useAction()
  const ids = items.map(({ id }) => id)
  const oneByOne = each || !several

  async function save() {
    const sales = oneByOne
      ? alone.map(({ price, costs }, index) => ({ items: ids.slice(index, index + 1), price, costs: costs || null }))
      : [{ items: ids, price: together.price, costs: together.costs || null }]
    await sellItems({ sold_on: day, sales })
    onSaved()
  }

  const copies = count(items.length, 'copy', 'copies')
  return (
    <Dialog title={line.is_sold ? 'Change the sale' : several ? `Mark ${copies} as sold` : 'Mark as sold'} onClose={onClose}>
      <CardHeading card={line.card} version={line.version}>
        {several && <span className="secondary">{copies}</span>}
      </CardHeading>
      <form
        onSubmit={(event) => {
          event.preventDefault()
          void run(save)
        }}
      >
        {several && (
          <div className="segments" role="group" aria-label="How they sold">
            <button type="button" aria-pressed={!each} onClick={() => setEach(false)}>
              One price for all
            </button>
            <button type="button" aria-pressed={each} onClick={() => setEach(true)}>
              A price for each
            </button>
          </div>
        )}
        <label className="field">
          Day sold
          <input type="date" value={day} onChange={(event) => setDay(event.target.value)} max={today()} required />
        </label>
        {oneByOne ? (
          <div className="copies">
            {items.map((item, index) => (
              <fieldset key={item.id}>
                {several && <legend>{itemName(item, index, several)}</legend>}
                <AmountFields
                  amounts={alone[index] ?? { price: '', costs: '' }}
                  onChange={(amounts) => setAlone(alone.with(index, amounts))}
                />
              </fieldset>
            ))}
          </div>
        ) : (
          <>
            <AmountFields amounts={together} onChange={setTogether} all={items.length} />
            <p className="secondary">The {copies} split the price and the fees evenly.</p>
          </>
        )}
        {problem && (
          <p className="problem" role="alert">
            {problem}
          </p>
        )}
        <div className="button-row">
          <button type="submit" className="main-button" disabled={busy}>
            {line.is_sold ? 'Save' : 'Mark as sold'}
          </button>
          <button type="button" onClick={onClose}>
            Cancel
          </button>
          {line.is_sold && (
            <button
              type="button"
              className="undo"
              disabled={busy}
              onClick={() =>
                run(async () => {
                  await undoSale(ids)
                  onSaved()
                })
              }
            >
              Not sold after all
            </button>
          )}
        </div>
      </form>
    </Dialog>
  )
}

type AmountProps = { amounts: Amounts; onChange: (amounts: Amounts) => void; all?: number }

function AmountFields({ amounts, onChange, all }: AmountProps) {
  const { price, costs } = amounts
  const forAll = all ? `, all ${all}` : ''
  return (
    <div className="field-pair">
      <MoneyField
        label={`Sold for${forAll}`}
        value={price}
        onChange={(typed) => onChange({ ...amounts, price: typed })}
        required
      />
      <MoneyField
        label={`Fees and shipping${forAll}`}
        value={costs}
        onChange={(typed) => onChange({ ...amounts, costs: typed })}
      />
    </div>
  )
}
