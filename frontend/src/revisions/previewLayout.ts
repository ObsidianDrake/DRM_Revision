// Coordinates in the report are independent of the browser's maximum scroll height.
// Only recently measured, wrapped rows need a correction to the default height.
export const lineHeight = 22
export const maxScroll = 8_000_000
export const padding = 12
const maxMeasured = 2048

type Measurement = { row: number; extra: number }

export class PreviewLayout {
  private readonly offsets: { row: number; after: number }[] = []

  constructor(private readonly heights = new Map<number, number>()) {
    let extra = 0
    for (const [row, value] of [...heights].sort(([a], [b]) => a - b)) {
      extra += value
      this.offsets.push({ row, after: extra })
    }
  }

  measure(rows: Measurement[], reset: boolean) {
    if (!reset && rows.every(({ row, extra }) => (this.heights.get(row) ?? 0) === extra))
      return this
    const next = new Map(reset ? [] : this.heights)
    for (const { row, extra } of rows) {
      next.delete(row)
      if (extra > 0) next.set(row, extra)
    }
    while (next.size > maxMeasured) next.delete(next.keys().next().value!)
    return new PreviewLayout(next)
  }

  top(row: number) {
    let left = 0
    let right = this.offsets.length
    while (left < right) {
      const middle = Math.floor((left + right) / 2)
      if (this.offsets[middle].row < row) left = middle + 1
      else right = middle
    }
    return (row - 1) * lineHeight + (this.offsets[left - 1]?.after ?? 0)
  }

  at(y: number, total: number) {
    let low = 1
    let high = total
    while (low < high) {
      const middle = Math.ceil((low + high) / 2)
      if (this.top(middle) <= y) low = middle
      else high = middle - 1
    }
    return low
  }
}

export function positionFor(top: number, limit: number) {
  if (limit <= maxScroll) return top
  if (top === 0 || top === limit) return top === 0 ? 0 : maxScroll
  return Math.max(1, Math.min(maxScroll - 1, Math.round((top / limit) * maxScroll)))
}

export function scrollToY(physical: number, top: number, limit: number) {
  if (limit <= maxScroll || physical <= 0) return Math.max(0, Math.min(physical, limit))
  if (physical >= maxScroll) return limit
  const delta = physical - positionFor(top, limit)
  // Keep wheel/keyboard movement pixel-accurate even in a multi-million-line file.
  if (Math.abs(delta) < 1000) return Math.max(0, Math.min(limit, top + delta))
  return Math.round((physical / maxScroll) * limit)
}
