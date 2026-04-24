import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '@/lib/api'
import type { Rule } from '@/lib/types'

export type MatchType = 'contains' | 'starts_with' | 'exact'

export interface RuleForm {
  name: string
  match_text: string
  match_type: MatchType
  action_category_id: string
  priority: number
}

export function buildRegex(text: string, matchType: MatchType): string {
  const esc = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  if (matchType === 'contains') return esc(text)
  if (matchType === 'starts_with') return `^${esc(text)}`
  return `^${esc(text)}$`
}

export function parseRegex(regex: string): { text: string; matchType: MatchType } {
  const isExact = regex.startsWith('^') && regex.endsWith('$')
  const isStarts = regex.startsWith('^') && !isExact
  let text = regex
  if (isExact) text = text.slice(1, -1)
  else if (isStarts) text = text.slice(1)
  // unescape common sequences
  text = text.replace(/\\(.)/g, '$1')
  return {
    text,
    matchType: isExact ? 'exact' : isStarts ? 'starts_with' : 'contains',
  }
}

export function useRules() {
  return useQuery<Rule[]>({
    queryKey: ['rules'],
    queryFn: () => api.get('/rules'),
  })
}

export function useCreateRule() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (form: RuleForm) =>
      api.post<Rule>('/rules', {
        name: form.name || form.match_text,
        match_payee_regex: buildRegex(form.match_text, form.match_type),
        action_category_id: form.action_category_id || null,
        priority: form.priority,
        match_amount_min: null,
        match_amount_max: null,
        match_account_id: null,
        action_payee: null,
        action_tags: [],
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['rules'] }),
  })
}

export function useUpdateRule() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, form }: { id: string; form: RuleForm }) =>
      api.patch<Rule>(`/rules/${id}`, {
        name: form.name || form.match_text,
        match_payee_regex: buildRegex(form.match_text, form.match_type),
        action_category_id: form.action_category_id || null,
        priority: form.priority,
        match_amount_min: null,
        match_amount_max: null,
        match_account_id: null,
        action_payee: null,
        action_tags: [],
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['rules'] }),
  })
}

export function useDeleteRule() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => api.delete(`/rules/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['rules'] }),
  })
}
