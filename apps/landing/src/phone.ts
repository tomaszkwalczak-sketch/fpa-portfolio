// What counts as a phone. The SAME rule as Forecast Studio (apps/forecast-studio/web/src/mobile.css and shell/useIsMobile.ts): a narrow screen,
// or a touch screen that is short (a phone held sideways). A tablet or a laptop is not matched. src/styles/phone.css uses the same text,
// and src/phone.test.ts fails if the two differ or if they stop matching Forecast Studio's.
export const PHONE_QUERY = '(max-width:767px), (max-height:500px) and (pointer:coarse)'

export const isPhone = (): boolean => matchMedia(PHONE_QUERY).matches

/** A touch screen (a phone or a tablet): the native scrolling is kept, so smooth-scroll libraries stay off. */
export const isTouch = (): boolean => matchMedia('(pointer: coarse)').matches
