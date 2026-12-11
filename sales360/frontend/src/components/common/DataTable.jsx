import { ArrowDown, ArrowUp, ChevronLeft, ChevronRight, Search } from 'lucide-react'
import { EmptyState, ErrorState, SkeletonRows } from './ui'

/**
 * columns: [{ key, header, render?(row), sortable?, className? }]
 * page: API page object { items, total, page, pages } or a plain array
 */
export function DataTable({ columns, data, loading, error, onRetry, onRowClick, sort, onSort, empty, rowKey = 'id' }) {
  const rows = Array.isArray(data) ? data : data?.items || []
  if (error) return <ErrorState message={error} onRetry={onRetry} />
  if (loading && !rows.length) return <SkeletonRows cols={Math.min(columns.length, 5)} />
  if (!rows.length) return empty || <EmptyState title="No records found" description="Try adjusting your filters or create a new record." />
  const current = sort?.replace('-', '')
  const desc = sort?.startsWith('-')
  return (
    <div className={`table-wrap ${loading ? 'opacity-60 transition-opacity' : ''}`}>
      <table className="tbl">
        <thead>
          <tr>
            {columns.map((c) => (
              <th key={c.key} className={c.className} scope="col">
                {c.sortable && onSort ? (
                  <button className="inline-flex items-center gap-1 uppercase hover:text-slate-800 dark:hover:text-slate-200"
                    onClick={() => onSort(current === c.key && !desc ? `-${c.key}` : c.key)}>
                    {c.header}
                    {current === c.key && (desc ? <ArrowDown className="h-3 w-3" /> : <ArrowUp className="h-3 w-3" />)}
                  </button>
                ) : c.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={r[rowKey] ?? i} className={onRowClick ? 'clickable' : ''} onClick={onRowClick ? () => onRowClick(r) : undefined}
              tabIndex={onRowClick ? 0 : undefined} onKeyDown={onRowClick ? (e) => { if (e.key === 'Enter') onRowClick(r) } : undefined}>
              {columns.map((c) => <td key={c.key} className={c.className}>{c.render ? c.render(r) : r[c.key] ?? '—'}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function Pagination({ data, onPage }) {
  if (!data || Array.isArray(data) || !data.total) return null
  const { page, pages, total, page_size: size } = data
  const from = (page - 1) * size + 1
  const to = Math.min(page * size, total)
  return (
    <div className="flex items-center justify-between gap-3 border-t border-slate-100 px-4 py-2.5 text-xs text-slate-500 dark:border-slate-800">
      <span>{from}–{to} of {total}</span>
      <div className="flex items-center gap-1">
        <button className="icon-btn h-8 w-8" disabled={page <= 1} onClick={() => onPage(page - 1)} aria-label="Previous page"><ChevronLeft className="h-4 w-4" /></button>
        <span className="px-2">Page {page} / {pages}</span>
        <button className="icon-btn h-8 w-8" disabled={page >= pages} onClick={() => onPage(page + 1)} aria-label="Next page"><ChevronRight className="h-4 w-4" /></button>
      </div>
    </div>
  )
}

export function SearchInput({ value, onChange, placeholder = 'Search…', className = 'w-full sm:w-64' }) {
  return (
    <div className={`relative ${className}`}>
      <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
      <input className="input pl-9" value={value} onChange={(e) => onChange(e.target.value)} placeholder={placeholder}
        aria-label={placeholder} type="search" />
    </div>
  )
}

export function FilterSelect({ value, onChange, options, placeholder = 'All', label, className = 'w-full sm:w-44' }) {
  return (
    <select className={`input ${className}`} value={value ?? ''} onChange={(e) => onChange(e.target.value || undefined)} aria-label={label || placeholder}>
      <option value="">{placeholder}</option>
      {options.map((o) => {
        const v = o.value ?? o
        return <option key={v} value={v}>{o.label ?? String(v).replace(/_/g, ' ')}</option>
      })}
    </select>
  )
}

export function Toolbar({ children }) {
  return <div className="flex flex-col gap-2 border-b border-slate-100 p-3 dark:border-slate-800 sm:flex-row sm:flex-wrap sm:items-center">{children}</div>
}
