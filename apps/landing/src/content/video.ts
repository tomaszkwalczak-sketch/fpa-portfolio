// The tour video: ONE place to set it. If `src` is emptied the frame goes back to showing the placeholder.
// To use a video: put the file in apps/landing/public/media/ (for example tour.mp4, H.264, 16:9), put a poster image next to it, and set
// src and poster below (addresses start with /media/). The site's Content-Security-Policy already allows media and images from this site.
export interface TourVideo {
  src: string // for example '/media/tour.mp4'; '' = no video yet
  type: string // for example 'video/mp4'
  poster: string // for example '/media/tour-poster.jpg'; '' = none
  title: string // the video's accessible name
}

export const tourVideo: TourVideo = {
  src: '/media/tour.mp4', // 90 s, 1920 x 1080, H.264 + AAC, "fast start" (the index is at the front, so playback starts at once)
  type: 'video/mp4',
  poster: '/media/tour-poster.jpg', // the closing frame with the four tools
  title: 'The tour: how the four tools connect',
}
