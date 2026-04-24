import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '@/lib/api'
import type { CategorizeTransactionsResult, Transaction } from '@/lib/types'

const PAGE_SIZE = 200

interface TransactionFilters {
  account_id?: string
  category_id?: string
  date_from?: string
  date_to?: string
  search?: string
  cleared?: boolean
  cursor?: string
  limit?: number
}

type PageFilters = Omit<TransactionFilters, 'cursor' | 'limit'>

function filtersToParams(f: TransactionFilters): string {
  const p = new URLSearchParams()
  if (f.account_id) p.set('account_id', f.account_id)
  if (f.category_id) p.set('category_id', f.category_id)
  if (f.date_from) p.set('date_from', f.date_from)
  if (f.date_to) p.set('date_to', f.date_to)
  if (f.search) p.set('search', f.search)
  if (f.cleared !== undefined) p.set('cleared', String(f.cleared))
  if (f.cursor) p.set('cursor', f.cursor)
  if (f.limit) p.set('limit', String(f.limit))
  const s = p.toString()
  return s ? `?${s}` : ''
}

export function useTransactions(filters: TransactionFilters = {}) {
  return useQuery<Transaction[]>({
    queryKey: ['transactions', filters],
    queryFn: () => api.get(`/transactions${filtersToParams(filters)}`),
  })
}

export function useTransactionsPaged(filters: PageFilters = {}) {
  return useInfiniteQuery<Transaction[], Error, { pages: Transaction[][] }, string[], string | undefined>({
    queryKey: ['transactions-paged', filters.account_id ?? '', filters.search ?? ''],
    queryFn: ({ pageParam }) =>
      api.get(`/transactions${filtersToParams({ ...filters, cursor: pageParam, limit: PAGE_SIZE })}`),
    initialPageParam: undefined,
    getNextPageParam: (lastPage) =>
      lastPage.length === PAGE_SIZE ? lastPage[lastPage.length - 1].id : undefined,
  })
}

export function useCreateTransaction() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (data: Omit<Transaction, 'id' | 'reconciled' | 'splits'>) =>
      api.post<Transaction>('/transactions', data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['transactions-paged'] })
      qc.invalidateQueries({ queryKey: ['transactions'] })
      qc.invalidateQueries({ queryKey: ['accounts'] })
    },
  })
}

export function useUpdateTransaction() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, ...data }: Partial<Transaction> & { id: string }) =>
      api.patch<Transaction>(`/transactions/${id}`, data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['transactions-paged'] })
      qc.invalidateQueries({ queryKey: ['transactions'] })
      qc.invalidateQueries({ queryKey: ['accounts'] })
    },
  })
}

export function useDeleteTransaction() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => api.delete(`/transactions/${id}`),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['transactions-paged'] })
      qc.invalidateQueries({ queryKey: ['transactions'] })
      qc.invalidateQueries({ queryKey: ['accounts'] })
    },
  })
}

export interface TransferProposal {
  tx1_id: string
  tx2_id: string
  tx1_date: string
  tx2_date: string
  tx1_payee: string
  tx2_payee: string
  tx1_account_id: string
  tx2_account_id: string
  amount: string
  date_diff_days: number
  confidence: 'high' | 'medium'
}

export interface DetectTransfersResult {
  auto_linked: number
  proposals: TransferProposal[]
}

export function useDetectTransfers() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => api.post<DetectTransfersResult>('/transactions/detect-transfers', {}),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['transactions-paged'] })
      qc.invalidateQueries({ queryKey: ['transactions'] })
    },
  })
}

export function useLinkTransfer() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ tx_id, paired_tx_id }: { tx_id: string; paired_tx_id: string }) =>
      api.post(`/transactions/${tx_id}/link-transfer`, { paired_tx_id }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['transactions-paged'] })
      qc.invalidateQueries({ queryKey: ['transactions'] })
    },
  })
}

export function useApplyRules() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => api.post<{ updated_payee: number; updated_category: number }>('/transactions/apply-rules', {}),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['transactions-paged'] })
      qc.invalidateQueries({ queryKey: ['transactions'] })
    },
  })
}

export function useCategorizeTransactions() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ transaction_ids, use_web_search = false }: { transaction_ids: string[], use_web_search?: boolean }) =>
      api.post<CategorizeTransactionsResult>(
        `/transactions/categorize${use_web_search ? '?use_web_search=true' : ''}`,
        { transaction_ids },
      ),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['transactions-paged'] })
      qc.invalidateQueries({ queryKey: ['transactions'] })
    },
  })
}
