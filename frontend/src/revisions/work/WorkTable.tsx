import type { ReactNode } from 'react'
import type { Tool } from '../data'
import { notePreviewLength } from './RuleActions'

// Reserve one 12px glyph per character plus the ellipsis, padding and history control.
const actionsWidth = (notePreviewLength + 1) * 12 + 16 + 32

type Props = { tool?: Tool; children: ReactNode }

export function WorkTable({ tool, children }: Props) {
  // Rule and Type need 98 + 80px in the compact layout. The tool takes the remaining space.
  const style = {
    minWidth: 98 + 80 + (tool ? 252 : 0) + actionsWidth,
    '--actions-width': actionsWidth + 'px',
  }
  return (
    <table style={style}>
      <thead>
        <tr>
          <th scope="col" className={tool ? 'rule-heading' : undefined}>
            Rule Name
          </th>
          <th scope="col" className="type-heading">
            Type
          </th>
          {tool && (
            <th scope="col" className="work-heading">
              <strong title={tool.name}>{tool.name}</strong>
              <div className="work-layout">
                <div className="owner-line">
                  <span>Owner</span>
                  <span>Status</span>
                  <span>QA</span>
                </div>
                <span>Review</span>
              </div>
            </th>
          )}
          <th scope="col" className="rule-actions-heading">
            <div>
              <span>Note</span>
              <span>紀錄</span>
            </div>
          </th>
        </tr>
      </thead>
      {children}
    </table>
  )
}
