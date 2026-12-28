import { memo } from 'react'
import { states, type Owner, type Tool, type Work } from '../data'
import { FieldIssue } from './Feedback'
import { useField, useTextField } from './useField'

export function WorkHeading({ tool }: { tool: Tool }) {
  return (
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
  )
}

type Props = { tool: Tool; work: Work; readOnly: boolean }

function OwnerLine({ work, owner, readOnly, tool }: Props & { owner: Owner }) {
  const target = { work: work.id, position: owner.position }
  const name = useTextField({ ...target, field: 'owner' }, owner.name, owner.assignment_version)
  const status = useField({ ...target, field: 'status' }, owner.status, owner.status_version)
  const qa = useField({ ...target, field: 'qa' }, owner.qa, owner.qa_version)
  const role = owner.position === 1 ? '1st' : '2nd'
  const label = tool.name + ' ' + role + ' '
  return (
    <>
      <div className="owner-line">
        <div className="owner-input">
          {(tool.allow_second || work.owners.length > 1) && <small>{role}</small>}
          <input
            aria-label={label + 'Owner'}
            title={name.input.value || '未指派'}
            placeholder="未指派"
            readOnly={readOnly}
            maxLength={128}
            {...name.input}
            onKeyDown={(event) => {
              if (event.nativeEvent.isComposing) return
              if (event.key === 'Enter') event.currentTarget.blur()
            }}
          />
        </div>
        <select
          className="owner-status"
          data-status={status.value}
          value={status.value}
          aria-label={label + 'Status'}
          disabled={readOnly || status.locked}
          onChange={(event) => void status.commit(Number(event.target.value))}
        >
          {states.map((state, index) => (
            <option key={state} value={index}>
              {state}
            </option>
          ))}
        </select>
        <input
          type="checkbox"
          checked={qa.value}
          disabled={readOnly || qa.locked}
          aria-label={label + 'QA'}
          onChange={(event) => void qa.commit(event.target.checked)}
        />
      </div>
      <FieldIssue issue={name.issue} />
      <FieldIssue issue={status.issue} />
      <FieldIssue issue={qa.issue} />
    </>
  )
}

function SecondOwner({ tool, work, readOnly }: Props) {
  const second = useField(
    { work: work.id, field: 'second' },
    work.second_state,
    work.structure_version,
  )
  return (
    <>
      <div className="owner-input second-choice">
        <small>2nd</small>
        <select
          aria-label={tool.name + ' 2nd Owner 需求'}
          title="選擇需要後會建立並保留 2nd Owner 工作"
          value={second.value}
          disabled={readOnly || second.locked}
          onChange={(event) => void second.commit(event.target.value as Work['second_state'])}
        >
          <option value="unknown" disabled>
            待確認
          </option>
          <option value="none">不需要</option>
          <option value="required">需要 2nd Owner（建立後保留）</option>
        </select>
      </div>
      <FieldIssue issue={second.issue} />
    </>
  )
}

export const WorkCell = memo(function WorkCell(props: Props) {
  const { tool, work, readOnly } = props
  const review = useField({ work: work.id, field: 'review' }, work.reviewed, work.review_version)
  return (
    <td className="work-cell">
      <div className="compact-heading">
        <strong>{tool.name}</strong>
        <span>Status</span>
        <span>QA</span>
        <span>Review</span>
      </div>
      <div className="work-layout">
        <div>
          {work.owners.map((owner) => (
            <OwnerLine key={owner.position} {...props} owner={owner} />
          ))}
          {tool.allow_second && work.owners.length < 2 && <SecondOwner {...props} />}
        </div>
        <input
          type="checkbox"
          className="review-check"
          checked={review.value}
          title={review.value ? '已審查' : '待審查'}
          aria-label={tool.name + ' Review'}
          disabled={readOnly || review.locked}
          onChange={(event) => void review.commit(event.target.checked)}
        />
      </div>
      <FieldIssue issue={review.issue} />
    </td>
  )
})
