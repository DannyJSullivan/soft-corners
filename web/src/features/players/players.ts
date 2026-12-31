import type { components } from '../../api/schema'
import { apiClient } from '../../apiClient'

export type Player = components['schemas']['PlayerPage']
export type RoleStats = components['schemas']['RoleStats']
export type Role = RoleStats['role']
export type Stats = components['schemas']['StatTable']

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
