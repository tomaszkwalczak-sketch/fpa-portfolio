import { useEffect, useState } from 'react'

/** The phone layout starts below this width (CSS pixels). The stylesheet uses the same number in its media queries. */
export const MOBILE_MAX = 767

/** A phone: a narrow screen, or a short one that is touched (a phone held sideways is wider than 767 px but never taller than 500).
 *  Laptops, desktops and tablets are none of these. mobile.css opens with the same query; mobile.test.ts checks that the two agree. */
export const PHONE_QUERY = `(max-width:${MOBILE_MAX}px), (max-height:500px) and (pointer:coarse)`

/** A phone held sideways: wide enough for more columns, too short for tall bars. */
export const LANDSCAPE_QUERY = '(min-width:560px) and (max-height:500px) and (pointer:coarse)'

const read = (query: string) => (typeof window !== 'undefined' && typeof window.matchMedia === 'function' ? window.matchMedia(query).matches : false)

function useMatch(query: string): boolean {
  const [match, setMatch] = useState(() => read(query))
  useEffect(() => {
    if (typeof window.matchMedia !== 'function') return
    const q = window.matchMedia(query)
    const on = () => setMatch(q.matches)
    on()
    q.addEventListener('change', on)
    return () => q.removeEventListener('change', on)
  }, [query])
  return match
}

/** True on a phone (held either way). Only used where the phone needs a different structure; everything else is plain CSS. */
export const useIsMobile = (): boolean => useMatch(PHONE_QUERY)

/** True on a phone held sideways: the places that show a reduced table on a narrow phone show the whole table here. */
export const useIsLandscape = (): boolean => useMatch(LANDSCAPE_QUERY)
