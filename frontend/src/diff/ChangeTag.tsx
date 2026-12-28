export const changeTypes = ['new', 'modified', 'removed'] as const
export type ChangeType = (typeof changeTypes)[number]

// The original grid uses "Remove" for the API's "removed" value.
export const changeLabels: Record<ChangeType, string> = {
  new: 'New',
  modified: 'Modified',
  removed: 'Remove',
}

export function ChangeTag({ change }: { change: ChangeType }) {
  return <span className={'rev-tag ' + change}>{changeLabels[change]}</span>
}
