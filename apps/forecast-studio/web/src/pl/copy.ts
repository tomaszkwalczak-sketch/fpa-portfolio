/** The commentary as it is pasted into an e-mail or a slide: what is compared, then one bullet a line. */
export const asPlainText = (basis: string, lines: string[]) => [basis, ...lines.map((line) => `• ${line}`)].join('\n')

export const copyText = (basis: string, lines: string[]) => navigator.clipboard.writeText(asPlainText(basis, lines))
