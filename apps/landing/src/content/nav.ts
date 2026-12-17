// The links of the navigation, shared by the landing page and /powerbi/ (there they point back to the sections of the landing page).
export const NAV = [
  { id: 'data', label: 'How it fits' },
  { id: 'tour', label: 'Tour' },
  { id: 'tools', label: 'Tools' },
]

/** `prefix` is '' on the landing page itself and '/' on other pages. */
export const navHtml = (prefix = ''): string => NAV.map((l) => `<a href="${prefix}#${l.id}">${l.label}</a>`).join('')
