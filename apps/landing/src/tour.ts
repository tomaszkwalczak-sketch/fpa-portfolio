// The tour frame: a placeholder until src/content/video.ts names a video, then a real <video> with a poster, a play button on the poster
// and the browser's own controls once it plays. No inline styles or scripts (Content-Security-Policy).
import { esc } from './format'
import type { TourVideo } from './content/video'

const PLAY_ICON =
  '<svg width="28" height="28" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M7 4.5v15l13-7.5z"/></svg>'

/** The frame's inner HTML for a video; '' when no video is set. */
export function videoMarkup(v: TourVideo): string {
  if (!v.src) return ''
  const poster = v.poster ? ` poster="${esc(v.poster)}"` : ''
  return (
    `<video preload="metadata" playsinline aria-label="${esc(v.title)}"${poster}><source src="${esc(v.src)}" type="${esc(v.type)}"></video>` +
    `<div class="center"><button class="play" type="button" aria-label="Play: ${esc(v.title)}">${PLAY_ICON}</button></div>`
  )
}

/** What the frame shows while no video is configured. */
export function placeholderMarkup(): string {
  return `<div class="center"><div class="play" aria-hidden="true">${PLAY_ICON}</div><span class="mono">Video placeholder · the tour will be added later</span></div>`
}

/** Puts the video in the frame, or the placeholder when no video is configured. */
export function mountVideo(frame: HTMLElement, v: TourVideo): void {
  const markup = videoMarkup(v)
  if (!markup) {
    frame.innerHTML = placeholderMarkup()
    return
  }
  frame.innerHTML = markup
  frame.classList.add('has-video')
  const video = frame.querySelector('video')
  const button = frame.querySelector('button')
  if (!video || !button) return
  button.addEventListener('click', () => {
    video.controls = true
    void video.play()
  })
  video.addEventListener('play', () => frame.classList.add('playing'))
  video.addEventListener('ended', () => {
    // back to the poster and the play button
    video.controls = false
    video.currentTime = 0
    frame.classList.remove('playing')
  })
}
