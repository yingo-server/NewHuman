import { useQuery } from '@tanstack/react-query'
import { api } from '@/core/api'
import type { HealthResponse } from '@/core/types'

export function useHealth() {
  return useQuery<HealthResponse>({
    queryKey: ['health'],
    queryFn: ({ signal }) => api.health(signal),
    refetchInterval: 30_000,
    retry: 1,
  })
}
