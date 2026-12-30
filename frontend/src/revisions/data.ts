import { useEffect, useState } from 'react'
import { api } from '../api'
import type { ChangeType } from '../diff/ChangeTag'

export type Tool = { id: string; name: string; allow_second: boolean; due_on?: string }
export type Project = { id: string; name: string }
export type Node = Project & {
  version: number
  enabled: boolean
  order: number
  tools: Tool[]
  projects: Project[]
}
export type Catalog = { nodes: Node[]; tools: Project[]; upload_limit_bytes: number | null }
export type Version = {
  id: string
  document: string | null
  from_label: string | null
  to_label: string | null
  state: string
  source: string
  archived: boolean
}
export type Versions = Project & { node_id: string; current: string | null; revisions: Version[] }
export type Result = { project_id: string; revision_id: string; duplicate: boolean }
export type ReportSources = { report: string | null; reports: Record<string, string> }
export type Summary = Version &
  ReportSources & {
    warnings: string[]
    tools: Tool[]
    counts: Record<string, number>
    files: (Project & { size: number })[]
  }
export type Owner = {
  position: 1 | 2
  name: string | null
  status: number
  qa: boolean
  assignment_version: number
  status_version: number
  qa_version: number
}
export type Work = {
  id: string
  tool_id: string
  owners: Owner[]
  reviewed: boolean
  second_state: 'unknown' | 'none' | 'required'
  structure_version: number
  review_version: number
}
type Rule = {
  id: string
  name: string
  kind: string
  change: ChangeType
  work: Work[]
}
export type Change = Rule & { note_preview: string }
export type Changes = { total: number; items: Change[] }
export type Detail = Rule & {
  sides: Record<string, { body: string }>
  location: Record<string, number>
  unsplit: string | null
  annotations: { kind: 'note'; body: string; target: string; version: number }[]
}
export function label(v: Pick<Version, 'document' | 'from_label' | 'to_label'>) {
  if (!v.from_label && !v.to_label && v.document) return v.document
  return (v.from_label || '未知') + ' → ' + (v.to_label || '未知')
}
export const states = ['未處理', 'Coding', 'Wording', 'Reject', 'Reject-Completed']

export function useLoad<T>(
  path: string,
  refresh: number | string = 0,
  maxResponseBytes?: number,
): { data?: T; error?: string } {
  const [result, setResult] = useState<{ key: string; data?: T; error?: string }>()
  const key = path + '#' + refresh
  useEffect(() => {
    if (!path) return
    const request = new AbortController()
    api<T>('v1/' + path, { signal: request.signal, maxResponseBytes })
      .then((data) => {
        if (!request.signal.aborted) setResult({ key, data })
      })
      .catch((err) => {
        if (!request.signal.aborted) setResult({ key, error: err.message })
      })
    return () => request.abort()
  }, [path, key, maxResponseBytes])
  return result?.key === key ? result : {}
}
