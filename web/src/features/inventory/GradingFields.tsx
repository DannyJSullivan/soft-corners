import { Pick } from '../../ui/Pick'
import { type Grading, NOT_GRADED } from './fields'
import type { Desk } from './inventory'

type Props = { desk: Desk; grading: Grading; onChange: (grading: Grading) => void }

/** Raw with a condition, or a company and then one of its grades. */
export function GradingFields({ desk, grading, onChange }: Props) {
  const { conditions } = desk.overview
  const company = desk.graders.find(({ id }) => id === grading.grader)
  return (
    <>
      <Pick
        label="Condition"
        any="Not set"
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
