import { describe, expect, it } from 'vitest'
import tourCss from './styles/tour.css?raw'
import { tourVideo } from './content/video'
import { placeholderMarkup, videoMarkup } from './tour'

const media = Object.keys(import.meta.glob('../public/media/*')) // file names only, nothing is loaded

describe('tour video', () => {
  it('is switched on: the film and its poster are set, and both files are in public/media', () => {
    expect(tourVideo.src).toBe('/media/tour.mp4')
    expect(tourVideo.poster).toBe('/media/tour-poster.jpg')
    expect(tourVideo.type).toBe('video/mp4')
    expect(media).toContain('../public/media/tour.mp4')
    expect(media).toContain('../public/media/tour-poster.jpg')
  })
  it('puts the real video, poster and play button in the frame, with no placeholder text and no autoplay', () => {
    const html = videoMarkup(tourVideo)
    expect(html).toContain('<video preload="metadata" playsinline')
    expect(html).toContain('poster="/media/tour-poster.jpg"')
    expect(html).toContain('<source src="/media/tour.mp4" type="video/mp4">')
    expect(html).toContain('<button class="play"')
    expect(html).not.toMatch(/autoplay|loop|muted/)
    expect(html).not.toContain('placeholder')
  })
  it('has no video: no markup, and the placeholder is what the frame falls back to', () => {
    expect(videoMarkup({ ...tourVideo, src: '' })).toBe('')
    expect(placeholderMarkup()).toContain('Video placeholder')
  })
  it('builds a video with a poster, a source and a play button', () => {
    const html = videoMarkup({ src: '/media/tour.mp4', type: 'video/mp4', poster: '/media/tour.jpg', title: 'The tour' })
    expect(html).toContain('<video preload="metadata" playsinline aria-label="The tour" poster="/media/tour.jpg">')
    expect(html).toContain('<source src="/media/tour.mp4" type="video/mp4">')
    expect(html).toContain('<button class="play" type="button" aria-label="Play: The tour">')
    expect(html).not.toMatch(/\sstyle\s*=/i)
    expect(html).not.toContain('controls') // the browser's controls appear once it plays
  })
  it('leaves the poster out when there is none and escapes the text', () => {
    const html = videoMarkup({ src: '/media/a b.mp4', type: 'video/mp4', poster: '', title: 'A "quoted" <title>' })
    expect(html).not.toContain('poster=')
    expect(html).toContain('A &quot;quoted&quot; &lt;title&gt;')
  })
})

describe('tour frame shape', () => {
  it('shows the whole film: contain, never cover', () => {
    expect(tourCss).toMatch(/\.frame video\{[^}]*object-fit:contain/)
    expect(tourCss).not.toContain('object-fit:cover')
  })
  it('keeps the frame 16:9 in a short window: width is capped by the height it may take', () => {
    expect(tourCss).toMatch(/\.frame\{[^}]*width:min\(1180px,100%,calc\(74vh \* 16 \/ 9\)\);aspect-ratio:16\/9;max-height:74vh/)
  })
})
