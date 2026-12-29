import { useId } from 'react'

import { Pick } from '../../ui/Pick'
import { type Grading, NOT_GRADED } from './fields'
import type { Desk } from './inventory'

type Props = { desk: Desk; grading: Grading; onChange: (grading: Grading) => void; anyCondition?: boolean }

/** Raw with a condition, or a company and then one of its grades. A sale of a raw card counts for any condition, so
 * then it is only raw or graded. */
export function GradingFields({ desk, grading, onChange, anyCondition }: Props) {
  const hint = useId()
  const conditions = anyCondition ? [] : desk.overview.conditions
  const chosen = conditions.find(({ value }) => value === grading.condition)
  const company = desk.graders.find(({ id }) => id === grading.grader)
  return (
    <>
      <Pick
        label={anyCondition ? 'Raw or graded' : 'Condition'}
        any={anyCondition ? 'Raw' : 'Not set'}
        describedBy={chosen && hint}
        value={grading.grader ?? grading.condition ?? undefined}
        options={[
          ...conditions.map(({ value, label }) => ({ id: value, name: label, group: 'Raw' })),
          ...desk.graders.map(({ id, name }) => ({ id, name, group: 'Graded by' })),
        ]}
        onPick={(picked) => {
          const condition = conditions.find(({ value }) => value === picked)?.value ?? null
          onChange({ ...NOT_GRADED, condition, grader: condition ? null : Number(picked) || null })
        }}
      />
      {chosen && (
        <p id={hint} className="secondary">
          {chosen.hint}
        </p>
      )}
      {company && (
        <Pick
          label="Grade"
          any="Pick a grade"
          required
          value={grading.grade ?? undefined}
          options={company.grades}
          onPick={(grade) => onChange({ ...grading, grade: Number(grade) || null })}
        />
      )}
    </>
  )
}
