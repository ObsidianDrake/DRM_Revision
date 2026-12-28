import { ChevronRight, Files } from 'lucide-react'
import type { ReportSources } from './data'

export function ReportPaths({ source }: { source: ReportSources }) {
  if (!source.report) return null
  const paths = [['report', source.report], ...Object.entries(source.reports)]
  return (
    <details className="report-paths">
      <summary>
        <Files /> CPreport 路徑（{paths.length}）<ChevronRight />
      </summary>
      <dl>
        {paths.map(([key, path], index) => (
          <div key={index === 0 ? 'main' : 'reports.' + key}>
            <dt>{key}</dt>
            <dd>{path}</dd>
          </div>
        ))}
      </dl>
    </details>
  )
}
