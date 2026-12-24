interface Restored {
    name: string
    renamed_from?: string | null
}

/** Says that a restored agent got a new name, or nothing. */
export const renamedNote = ({ name, renamed_from }: Restored): string =>
    renamed_from ? ` Another agent is called "${renamed_from}" now, so this one is called "${name}".` : ''
