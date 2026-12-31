import type { components } from '../../api/schema'
import { apiClient } from '../../apiClient'

export type Player = components['schemas']['PlayerPage']
export type RoleStats = components['schemas']['RoleStats']
export type Role = RoleStats['role']
export type Found = components['schemas']['FoundPlayers']
export type FoundPlayer = components['schemas']['FoundPlayer']
export type Stats = components['schemas']['StatTable']

export const LONGEST_NAME = 60 // that the API searches for

/** Null when the address asks for something that can't exist. */
export async function searchPlayers(q: string, page?: number): Promise<Found | null> {
  const { data, response } = await apiClient.GET('/api/players', { params: { query: { q, page } } })
  if (data) return data
  if (response.status === 422) return null
  throw new Error(`The API answered ${response.status}`)
}

/** Null when there is no such player. */
export async function getPlayer(id: string): Promise<Player | null> {
  if (!/^\d{1,15}$/.test(id)) return null
  const { data, response } = await apiClient.GET('/api/players/{person_id}', {
    params: { path: { person_id: Number(id) } },
  })
  if (data) return data
  if (response.status === 404) return null
  throw new Error(`The API answered ${response.status}`)
}
