import { useMemo, useState } from 'react'
import { Upload, CheckCircle, AlertCircle, Loader, FileText, X, History, RotateCcw } from 'lucide-react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useAccounts } from '@/features/accounts/useAccounts'
import { api, ApiError } from '@/lib/api'

interface ImportBatch {
  id: string
  account_id: string
  filename: string
  imported_at: string
  row_count: number
  rolled_back_at: string | null
}

function useImportBatches() {
  return useQuery<ImportBatch[]>({
    queryKey: ['import-batches'],
    queryFn: () => api.get('/import/batches'),
  })
}

function useRollbackBatch() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => api.delete(`/import/batches/${id}`),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['import-batches'] })
      qc.invalidateQueries({ queryKey: ['transactions-paged'] })
      qc.invalidateQueries({ queryKey: ['accounts'] })
    },
  })
}

interface PreviewRow {
  row: number
  date: string
  amount: string
  payee: string
  memo: string
  import_hash: string
  is_duplicate: boolean
}

interface PreviewResponse {
  headers: string[]
  rows: PreviewRow[]
  errors: { row: number; field: string; message: string }[]
  duplicate_count: number
  suggested_columns: Record<string, string | null>
  file_type: 'csv' | 'pdf'
}

interface CommitResponse {
  batch_id: string
  imported: number
  skipped_duplicates: number
}

interface FilePreview {
  file: File
  preview: PreviewResponse
}

interface ImportSummary {
  filesImported: number
  imported: number
  skipped_duplicates: number
}

async function previewFile(file: File, accountId: string): Promise<PreviewResponse> {
  const form = new FormData()
  form.append('file', file)
  const res = await fetch(`/api/v1/import/preview?account_id=${accountId}`, {
    method: 'POST',
    credentials: 'include',
    body: form,
  })
  if (!res.ok) {
    const d = await res.json().catch(() => ({}))
    throw new ApiError(res.status, d.detail ?? `Preview failed for ${file.name}`)
  }
  return res.json() as Promise<PreviewResponse>
}

async function commitFile(accountId: string, filePreview: FilePreview): Promise<CommitResponse> {
  const { file, preview } = filePreview
  if (preview.file_type === 'pdf') {
    const nonDup = preview.rows.filter(r => !r.is_duplicate)
    return api.post<CommitResponse>('/import/commit', {
      account_id: accountId,
      filename: file.name,
      parsed_rows: nonDup.map(r => ({
        date: r.date,
        amount: r.amount,
        payee: r.payee,
        memo: r.memo,
        import_hash: r.import_hash,
      })),
    })
  }

  const text = await file.text()
  const cols = preview.suggested_columns
  return api.post<CommitResponse>('/import/commit', {
    account_id: accountId,
    filename: file.name,
    mapping: {
      date_col: cols['date_col'] ?? '',
      amount_col: cols['amount_col'] ?? '',
      payee_col: cols['payee_col'] ?? '',
      memo_col: cols['memo_col'] ?? null,
    },
    csv_content: text,
  })
}

function formatFileSummary(item: FilePreview) {
  const nonDup = item.preview.rows.filter(r => !r.is_duplicate).length
  return `${item.preview.rows.length} parsed • ${nonDup} new`
}

function HistoryTab() {
  const { data: batches = [], isLoading } = useImportBatches()
  const { data: accounts = [] } = useAccounts()
  const rollback = useRollbackBatch()
  const [confirmId, setConfirmId] = useState<string | null>(null)

  const accountName = (id: string) => accounts.find((a) => a.id === id)?.name ?? id.slice(0, 8)

  if (isLoading) return <p className="text-zinc-400 text-sm">Loading…</p>

  if (batches.length === 0) {
    return (
      <div className="rounded-xl border border-zinc-800 p-12 text-center text-zinc-500">
        <History size={32} className="mx-auto mb-3 opacity-40" />
        <p className="text-sm">No imports yet.</p>
      </div>
    )
  }

  return (
    <div className="rounded-xl border border-zinc-800 overflow-hidden">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-zinc-800 bg-zinc-900/60">
            <th className="px-4 py-3 text-left text-zinc-400 font-medium">File</th>
            <th className="px-4 py-3 text-left text-zinc-400 font-medium">Account</th>
            <th className="px-4 py-3 text-left text-zinc-400 font-medium">Imported</th>
            <th className="px-4 py-3 text-right text-zinc-400 font-medium">Rows</th>
            <th className="px-4 py-3 text-left text-zinc-400 font-medium">Status</th>
            <th className="px-4 py-3 w-32" />
          </tr>
        </thead>
        <tbody>
          {batches.map((b) => {
            const rolledBack = !!b.rolled_back_at
            const isConfirming = confirmId === b.id
            return (
              <tr key={b.id} className={`border-b border-zinc-800/50 last:border-0 ${rolledBack ? 'opacity-50' : ''}`}>
                <td className="px-4 py-3 text-white font-medium max-w-[200px] truncate">{b.filename}</td>
                <td className="px-4 py-3 text-zinc-400 text-xs">{accountName(b.account_id)}</td>
                <td className="px-4 py-3 text-zinc-400 text-xs">
                  {new Date(b.imported_at).toLocaleDateString()}
                </td>
                <td className="px-4 py-3 text-right text-zinc-300">{b.row_count}</td>
                <td className="px-4 py-3">
                  {rolledBack ? (
                    <span className="text-xs text-zinc-500">Rolled back</span>
                  ) : (
                    <span className="text-xs text-green-400">Active</span>
                  )}
                </td>
                <td className="px-4 py-3 text-right">
                  {!rolledBack && (
                    isConfirming ? (
                      <div className="flex items-center gap-2 justify-end">
                        <span className="text-xs text-zinc-400">Remove {b.row_count} txns?</span>
                        <button
                          onClick={() => { rollback.mutate(b.id); setConfirmId(null) }}
                          disabled={rollback.isPending}
                          className="text-xs text-red-400 hover:text-red-300 font-medium disabled:opacity-40"
                        >
                          Confirm
                        </button>
                        <button
                          onClick={() => setConfirmId(null)}
                          className="text-xs text-zinc-500 hover:text-white"
                        >
                          Cancel
                        </button>
                      </div>
                    ) : (
                      <button
                        onClick={() => setConfirmId(b.id)}
                        className="flex items-center gap-1.5 text-xs text-zinc-500 hover:text-red-400 transition-colors ml-auto"
                      >
                        <RotateCcw size={12} />
                        Roll back
                      </button>
                    )
                  )}
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

export function ImportPage() {
  const { data: accounts } = useAccounts()
  const [tab, setTab] = useState<'import' | 'history'>('import')
  const [files, setFiles] = useState<File[]>([])
  const [accountId, setAccountId] = useState('')
  const [previews, setPreviews] = useState<FilePreview[]>([])
  const [selectedFileName, setSelectedFileName] = useState<string | null>(null)
  const [result, setResult] = useState<ImportSummary | null>(null)

  const previewMutation = useMutation({
    mutationFn: async () => {
      if (!files.length || !accountId) throw new Error('Select account and file')
      const nextPreviews: FilePreview[] = []
      for (const file of files) {
        nextPreviews.push({ file, preview: await previewFile(file, accountId) })
      }
      return nextPreviews
    },
    onSuccess: (data) => {
      setPreviews(data)
      setSelectedFileName(data[0]?.file.name ?? null)
    },
  })

  const commitMutation = useMutation({
    mutationFn: async () => {
      if (!previews.length || !accountId) throw new Error('Missing data')

      const importable = previews.filter(item => item.preview.rows.some(r => !r.is_duplicate))
      let imported = 0
      let skipped_duplicates = 0
      let filesImported = 0

      for (const item of importable) {
        const res = await commitFile(accountId, item)
        imported += res.imported
        skipped_duplicates += res.skipped_duplicates
        filesImported += 1
      }

      return { imported, skipped_duplicates, filesImported }
    },
    onSuccess: (data) => {
      setResult(data)
      setPreviews([])
      setFiles([])
      setSelectedFileName(null)
    },
  })

  const selectedPreview = useMemo(
    () => previews.find(item => item.file.name === selectedFileName) ?? previews[0] ?? null,
    [previews, selectedFileName],
  )
  const totalRows = previews.reduce((sum, item) => sum + item.preview.rows.length, 0)
  const totalDuplicates = previews.reduce((sum, item) => sum + item.preview.duplicate_count, 0)
  const totalErrors = previews.reduce((sum, item) => sum + item.preview.errors.length, 0)
  const totalNew = previews.reduce(
    (sum, item) => sum + item.preview.rows.filter(r => !r.is_duplicate).length,
    0,
  )
  const hasPdf = files.some(file => file.name.toLowerCase().endsWith('.pdf'))

  if (result) {
    return (
      <div className="p-8 max-w-xl">
        <div className="bg-zinc-900 border border-zinc-800 rounded-xl p-8 text-center">
          <CheckCircle size={48} className="text-green-400 mx-auto mb-4" />
          <h2 className="text-xl font-semibold mb-2">Import Complete</h2>
          <p className="text-zinc-400">
            Imported <span className="text-white font-medium">{result.imported}</span> transactions from{' '}
            <span className="text-white font-medium">{result.filesImported}</span> file{result.filesImported !== 1 ? 's' : ''}.
            {result.skipped_duplicates > 0 && (
              <> <span className="text-zinc-500">{result.skipped_duplicates} duplicates skipped.</span></>
            )}
          </p>
          <button
            onClick={() => setResult(null)}
            className="mt-6 bg-blue-600 hover:bg-blue-500 px-6 py-2 rounded-lg text-sm font-medium transition-colors"
          >
            Import More Files
          </button>
        </div>
      </div>
    )
  }

  return (
    <div className="p-8 max-w-5xl">
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-2xl font-semibold">Import Transactions</h1>
        <div className="flex gap-1 bg-zinc-800/50 rounded-lg p-1">
          <button
            onClick={() => setTab('import')}
            className={`flex items-center gap-2 px-4 py-1.5 rounded-md text-sm font-medium transition-colors ${tab === 'import' ? 'bg-zinc-700 text-white' : 'text-zinc-400 hover:text-white'}`}
          >
            <Upload size={14} />
            Import
          </button>
          <button
            onClick={() => setTab('history')}
            className={`flex items-center gap-2 px-4 py-1.5 rounded-md text-sm font-medium transition-colors ${tab === 'history' ? 'bg-zinc-700 text-white' : 'text-zinc-400 hover:text-white'}`}
          >
            <History size={14} />
            History
          </button>
        </div>
      </div>

      {tab === 'history' ? <HistoryTab /> : !previews.length ? (
        <div className="bg-zinc-900 border border-zinc-800 rounded-xl p-6 space-y-5">
          <div>
            <label className="block text-sm text-zinc-400 mb-2">Account</label>
            <select
              value={accountId}
              onChange={e => setAccountId(e.target.value)}
              className="w-full bg-zinc-800 border border-zinc-700 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-blue-500"
            >
              <option value="">Select an account…</option>
              {(accounts ?? []).map(a => <option key={a.id} value={a.id}>{a.name}</option>)}
            </select>
          </div>

          <div>
            <label className="block text-sm text-zinc-400 mb-2">Files</label>
            <label className="flex flex-col items-center justify-center border-2 border-dashed border-zinc-700 rounded-xl p-8 cursor-pointer hover:border-blue-500 transition-colors">
              <Upload size={32} className="text-zinc-500 mb-2" />
              {files.length ? (
                <>
                  <span className="text-sm text-zinc-300">{files.length} file{files.length !== 1 ? 's' : ''} selected</span>
                  <span className="text-xs text-zinc-500 mt-1">CSV and PDF bank statements can be mixed</span>
                </>
              ) : (
                <>
                  <span className="text-sm text-zinc-300">Click to select one or more files</span>
                  <span className="text-xs text-zinc-500 mt-1">CSV or PDF bank statements</span>
                </>
              )}
              <input
                type="file"
                multiple
                accept=".csv,.pdf"
                className="hidden"
                onChange={e => setFiles(Array.from(e.target.files ?? []))}
              />
            </label>
            {files.length > 0 && (
              <div className="mt-3 space-y-2">
                {files.map(file => (
                  <div key={`${file.name}-${file.size}-${file.lastModified}`} className="flex items-center justify-between rounded-lg bg-zinc-800/60 px-3 py-2 text-sm">
                    <div className="flex items-center gap-2 min-w-0">
                      <FileText size={14} className="text-zinc-500 shrink-0" />
                      <span className="truncate text-zinc-300">{file.name}</span>
                    </div>
                    <button
                      type="button"
                      onClick={() => setFiles(current => current.filter(candidate => candidate !== file))}
                      className="text-zinc-500 hover:text-white"
                    >
                      <X size={14} />
                    </button>
                  </div>
                ))}
              </div>
            )}
            {hasPdf && (
              <p className="text-xs text-zinc-500 mt-2">
                PDF parsing extracts transaction tables. All processing is local — nothing is sent to any external service.
              </p>
            )}
          </div>

          {previewMutation.error && (
            <div className="flex items-center gap-2 text-red-400 text-sm bg-red-400/10 px-4 py-3 rounded-lg">
              <AlertCircle size={16} />
              {previewMutation.error instanceof ApiError ? previewMutation.error.detail : String(previewMutation.error)}
            </div>
          )}

          <button
            onClick={() => previewMutation.mutate()}
            disabled={!files.length || !accountId || previewMutation.isPending}
            className="w-full py-2.5 bg-blue-600 hover:bg-blue-500 rounded-lg text-sm font-medium transition-colors disabled:opacity-50 flex items-center justify-center gap-2"
          >
            {previewMutation.isPending
              ? <><Loader size={14} className="animate-spin" /> Analyzing {files.length} file{files.length !== 1 ? 's' : ''}…</>
              : `Preview ${files.length || ''} Import${files.length === 1 ? '' : 's'}`.trim()}
          </button>
        </div>
      ) : (
        <div className="space-y-5">
          <div className="bg-zinc-900 border border-zinc-800 rounded-xl p-5">
            <div className="flex items-center justify-between mb-3">
              <h2 className="font-medium">Preview Summary</h2>
              <span className="text-xs text-zinc-500">{previews.length} file{previews.length !== 1 ? 's' : ''}</span>
            </div>
            <div className="flex flex-wrap gap-4 text-sm text-zinc-400">
              <span><span className="text-white font-medium">{totalRows}</span> rows parsed</span>
              <span><span className="text-green-400 font-medium">{totalNew}</span> new</span>
              {totalDuplicates > 0 && (
                <span><span className="text-yellow-400 font-medium">{totalDuplicates}</span> duplicates</span>
              )}
              {totalErrors > 0 && (
                <span><span className="text-red-400 font-medium">{totalErrors}</span> errors</span>
              )}
            </div>
          </div>

          <div className="grid gap-5 lg:grid-cols-[320px_minmax(0,1fr)]">
            <div className="bg-zinc-900 border border-zinc-800 rounded-xl p-3 space-y-2 h-fit">
              {previews.map(item => {
                const nonDup = item.preview.rows.filter(r => !r.is_duplicate).length
                const hasErrors = item.preview.errors.length > 0 && item.preview.rows.length === 0
                const isActive = selectedPreview?.file.name === item.file.name
                return (
                  <button
                    key={`${item.file.name}-${item.file.size}-${item.file.lastModified}`}
                    onClick={() => setSelectedFileName(item.file.name)}
                    className={`w-full rounded-lg border px-3 py-3 text-left transition-colors ${
                      isActive ? 'border-blue-500 bg-blue-500/10' : 'border-zinc-800 bg-zinc-950 hover:bg-zinc-800/60'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate font-medium text-sm">{item.file.name}</span>
                      <span className="text-[10px] text-zinc-500 uppercase tracking-wide">{item.preview.file_type}</span>
                    </div>
                    <div className="mt-2 text-xs text-zinc-400">{formatFileSummary(item)}</div>
                    {item.preview.duplicate_count > 0 && (
                      <div className="mt-1 text-xs text-yellow-400">{item.preview.duplicate_count} duplicate{item.preview.duplicate_count !== 1 ? 's' : ''}</div>
                    )}
                    {hasErrors && (
                      <div className="mt-1 text-xs text-red-400">Could not parse automatically</div>
                    )}
                    {!hasErrors && nonDup === 0 && (
                      <div className="mt-1 text-xs text-zinc-500">Nothing new to import</div>
                    )}
                  </button>
                )
              })}
            </div>

            <div className="space-y-4">
              {selectedPreview && (
                <>
                  <div className="bg-zinc-900 border border-zinc-800 rounded-xl p-5">
                    <div className="flex items-center justify-between mb-3">
                      <h2 className="font-medium truncate">{selectedPreview.file.name}</h2>
                      <span className="text-xs text-zinc-500 bg-zinc-800 px-2 py-0.5 rounded-full uppercase tracking-wide">
                        {selectedPreview.preview.file_type}
                      </span>
                    </div>
                    <div className="flex gap-4 text-sm text-zinc-400">
                      <span><span className="text-white font-medium">{selectedPreview.preview.rows.length}</span> rows parsed</span>
                      <span><span className="text-green-400 font-medium">{selectedPreview.preview.rows.filter(r => !r.is_duplicate).length}</span> new</span>
                      {selectedPreview.preview.duplicate_count > 0 && (
                        <span><span className="text-yellow-400 font-medium">{selectedPreview.preview.duplicate_count}</span> duplicates</span>
                      )}
                      {selectedPreview.preview.errors.length > 0 && (
                        <span><span className="text-red-400 font-medium">{selectedPreview.preview.errors.length}</span> errors</span>
                      )}
                    </div>
                  </div>

                  {selectedPreview.preview.errors.length > 0 && selectedPreview.preview.rows.length === 0 && (
                    <div className="bg-red-500/10 border border-red-500/30 rounded-xl p-4 text-sm text-red-400">
                      <p className="font-medium mb-1">Could not parse this file</p>
                      <p className="text-xs text-red-400/70">
                        {selectedPreview.preview.file_type === 'pdf'
                          ? 'The PDF layout could not be auto-detected. Try exporting a CSV from your bank instead.'
                          : selectedPreview.preview.errors[0]?.message}
                      </p>
                    </div>
                  )}

                  {selectedPreview.preview.rows.length > 0 && (
                    <div className="bg-zinc-900 border border-zinc-800 rounded-xl overflow-hidden max-h-[28rem] overflow-y-auto">
                      <table className="w-full text-xs">
                        <thead className="sticky top-0 bg-zinc-900 border-b border-zinc-800">
                          <tr className="text-zinc-400">
                            <th className="px-3 py-2 text-left">Date</th>
                            <th className="px-3 py-2 text-left">Payee</th>
                            <th className="px-3 py-2 text-right">Amount</th>
                            <th className="px-3 py-2 text-center">Status</th>
                          </tr>
                        </thead>
                        <tbody>
                          {selectedPreview.preview.rows.map(row => (
                            <tr key={row.row} className={`border-b border-zinc-800/50 ${row.is_duplicate ? 'opacity-40' : ''}`}>
                              <td className="px-3 py-2 text-zinc-400">{row.date}</td>
                              <td className="px-3 py-2">{row.payee || '—'}</td>
                              <td className={`px-3 py-2 text-right font-mono ${parseFloat(row.amount) < 0 ? 'text-red-400' : 'text-green-400'}`}>
                                {parseFloat(row.amount) < 0 ? '' : '+'}{row.amount}
                              </td>
                              <td className="px-3 py-2 text-center">
                                {row.is_duplicate
                                  ? <span className="text-yellow-500">duplicate</span>
                                  : <span className="text-green-400">new</span>}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </>
              )}
            </div>
          </div>

          {commitMutation.error && (
            <div className="flex items-center gap-2 text-red-400 text-sm bg-red-400/10 px-4 py-3 rounded-lg">
              <AlertCircle size={16} />
              {commitMutation.error instanceof ApiError ? commitMutation.error.detail : String(commitMutation.error)}
            </div>
          )}

          <div className="flex gap-3">
            <button
              onClick={() => {
                setPreviews([])
                setSelectedFileName(null)
              }}
              className="flex-1 py-2.5 border border-zinc-700 rounded-lg text-sm hover:bg-zinc-800 transition-colors"
            >
              Back
            </button>
            <button
              onClick={() => commitMutation.mutate()}
              disabled={totalNew === 0 || commitMutation.isPending}
              className="flex-1 py-2.5 bg-blue-600 hover:bg-blue-500 rounded-lg text-sm font-medium transition-colors disabled:opacity-50 flex items-center justify-center gap-2"
            >
              {commitMutation.isPending
                ? <><Loader size={14} className="animate-spin" /> Importing {previews.length} file{previews.length !== 1 ? 's' : ''}…</>
                : `Import ${totalNew} Transaction${totalNew !== 1 ? 's' : ''} From ${previews.length} File${previews.length !== 1 ? 's' : ''}`}
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
