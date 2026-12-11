import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Funnel, FunnelChart, LabelList, Legend, Line, LineChart, Pie,
  PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import { compact } from '../../utils/format'

export const PALETTE = ['#4F46E5', '#7C3AED', '#0EA5E9', '#16A34A', '#F59E0B', '#DC2626', '#64748B', '#EC4899']
const axis = { fontSize: 11, fill: '#64748B' }
const grid = <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
const tip = { contentStyle: { borderRadius: 10, border: '1px solid #E2E8F0', fontSize: 12 }, cursor: { fill: 'rgba(99,102,241,0.06)' } }
const num = (rows, keys) => rows.map((r) => ({ ...r, ...Object.fromEntries(keys.map((k) => [k, Number(r[k] || 0)])) }))

export function TrendChart({ data = [], x, series, height = 240, money, type = 'area' }) {
  const rows = num(data, series.map((s) => s.key))
  const fmt = money ? (v) => compact(v) : undefined
  const Chart = type === 'line' ? LineChart : AreaChart
  return (
    <ResponsiveContainer width="100%" height={height}>
      <Chart data={rows} margin={{ top: 8, right: 8, left: -12, bottom: 0 }}>
        <defs>
          {series.map((s, i) => (
            <linearGradient key={s.key} id={`g-${s.key}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={s.color || PALETTE[i]} stopOpacity={0.25} />
              <stop offset="100%" stopColor={s.color || PALETTE[i]} stopOpacity={0} />
            </linearGradient>
          ))}
        </defs>
        {grid}
        <XAxis dataKey={x} tick={axis} tickLine={false} axisLine={false} />
        <YAxis tick={axis} tickLine={false} axisLine={false} tickFormatter={fmt} width={56} />
        <Tooltip {...tip} formatter={(v) => (money ? Number(v).toLocaleString() : v)} />
        {series.length > 1 && <Legend wrapperStyle={{ fontSize: 12 }} />}
        {series.map((s, i) => (type === 'line'
          ? <Line key={s.key} type="monotone" dataKey={s.key} name={s.label} stroke={s.color || PALETTE[i]} strokeWidth={2} dot={false} />
          : <Area key={s.key} type="monotone" dataKey={s.key} name={s.label} stroke={s.color || PALETTE[i]} strokeWidth={2} fill={`url(#g-${s.key})`} />))}
      </Chart>
    </ResponsiveContainer>
  )
}

export function BarsChart({ data = [], x, series, height = 240, money, layout = 'horizontal', stacked }) {
  const rows = num(data, series.map((s) => s.key))
  const vertical = layout === 'vertical'
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={rows} layout={layout} margin={{ top: 8, right: 8, left: vertical ? 8 : -12, bottom: 0 }}>
        {grid}
        {vertical ? <XAxis type="number" tick={axis} tickLine={false} axisLine={false} tickFormatter={money ? compact : undefined} />
          : <XAxis dataKey={x} tick={axis} tickLine={false} axisLine={false} interval={0} angle={rows.length > 6 ? -25 : 0} textAnchor={rows.length > 6 ? 'end' : 'middle'} height={rows.length > 6 ? 50 : 30} />}
        {vertical ? <YAxis type="category" dataKey={x} tick={axis} tickLine={false} axisLine={false} width={120} />
          : <YAxis tick={axis} tickLine={false} axisLine={false} tickFormatter={money ? compact : undefined} width={56} />}
        <Tooltip {...tip} formatter={(v) => (money ? Number(v).toLocaleString() : v)} />
        {series.length > 1 && <Legend wrapperStyle={{ fontSize: 12 }} />}
        {series.map((s, i) => (
          <Bar key={s.key} dataKey={s.key} name={s.label} fill={s.color || PALETTE[i]} radius={vertical ? [0, 4, 4, 0] : [4, 4, 0, 0]}
            maxBarSize={36} stackId={stacked ? 'a' : undefined} />
        ))}
      </BarChart>
    </ResponsiveContainer>
  )
}

export function DonutChart({ data = [], nameKey = 'name', valueKey = 'value', height = 240 }) {
  const rows = num(data, [valueKey]).filter((r) => r[valueKey] > 0)
  return (
    <ResponsiveContainer width="100%" height={height}>
      <PieChart>
        <Pie data={rows} dataKey={valueKey} nameKey={nameKey} innerRadius="55%" outerRadius="80%" paddingAngle={2} stroke="none">
          {rows.map((_, i) => <Cell key={i} fill={PALETTE[i % PALETTE.length]} />)}
        </Pie>
        <Tooltip {...tip} />
        <Legend wrapperStyle={{ fontSize: 12 }} iconType="circle" />
      </PieChart>
    </ResponsiveContainer>
  )
}

export function FunnelViz({ data = [], nameKey, valueKey, height = 260 }) {
  const rows = num(data, [valueKey]).map((r, i) => ({ ...r, fill: PALETTE[i % PALETTE.length] }))
  return (
    <ResponsiveContainer width="100%" height={height}>
      <FunnelChart>
        <Tooltip {...tip} />
        <Funnel dataKey={valueKey} nameKey={nameKey} data={rows} isAnimationActive>
          <LabelList position="right" fill="#64748B" stroke="none" dataKey={nameKey} fontSize={11} />
        </Funnel>
      </FunnelChart>
    </ResponsiveContainer>
  )
}
