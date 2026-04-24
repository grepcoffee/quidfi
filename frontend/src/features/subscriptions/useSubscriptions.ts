import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '@/lib/api'
import type { DismissedSubscription, ForecastDay, Subscription } from '@/lib/types'

export function useSubscriptions(lookbackDays = 180, mode: 'expense' | 'income' = 'expense') {
  return useQuery<Subscription[]>({
    queryKey: ['subscriptions', lookbackDays, mode],
    queryFn: () => api.get(`/subscriptions?lookback_days=${lookbackDays}&mode=${mode}`),
  })
}

export function useForecast(days = 60) {
  return useQuery<ForecastDay[]>({
    queryKey: ['forecast', days],
    queryFn: () => api.get(`/subscriptions/forecast?days=${days}`),
  })
}

export function useDismissedSubscriptions() {
  return useQuery<DismissedSubscription[]>({
    queryKey: ['subscriptions-dismissed'],
    queryFn: () => api.get('/subscriptions/dismissed'),
  })
}

export function useDismissSubscription() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (payee: string) =>
      api.post<DismissedSubscription>('/subscriptions/dismiss', { payee }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['subscriptions'] })
      qc.invalidateQueries({ queryKey: ['subscriptions-dismissed'] })
    },
  })
}

export function useUndismissSubscription() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => api.delete(`/subscriptions/dismiss/${id}`),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['subscriptions'] })
      qc.invalidateQueries({ queryKey: ['subscriptions-dismissed'] })
    },
  })
}
