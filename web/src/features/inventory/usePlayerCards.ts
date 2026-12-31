import { useEffect, useState } from 'react'

import { getPlayerCards, type OwnedCard } from './inventory'

/** What someone who is signed in has of a player. Undefined until it is loaded, and null when that failed. */
export function usePlayerCards(signedIn: boolean, player: number): OwnedCard[] | null | undefined {
  const [found, setFound] = useState<{ player: number; cards: OwnedCard[] | null }>()

  useEffect(() => {
    if (!signedIn) return
    let wanted = true
    getPlayerCards(player)
      .then((cards) => wanted && setFound({ player, cards }))
      .catch((error) => {
        console.error(error)
        if (wanted) setFound({ player, cards: null })
      })
    return () => {
      wanted = false
    }
  }, [signedIn, player])

  return signedIn && found?.player === player ? found.cards : undefined
}
