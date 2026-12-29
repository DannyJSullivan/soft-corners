import type { ReactNode } from 'react'

type Props = {
  /** The kinds of files, as a browser takes them: "image/jpeg". */
  accept: string
  several?: boolean
  disabled?: boolean
  onPick: (files: File[]) => void
  children: ReactNode
}

/** A button that opens the files on this device. For photos, a phone offers its camera too. */
export function FilePicker({ accept, several, disabled, onPick, children }: Props) {
  return (
    <label className="button file-picker" data-disabled={disabled || undefined}>
      <input
        type="file"
        accept={accept}
        multiple={several}
        disabled={disabled}
        onChange={({ target }) => {
          const files = [...(target.files ?? [])]
          target.value = '' // so that the same file can be picked again after a problem
          if (files.length) onPick(files)
        }}
      />
      {children}
    </label>
  )
}
