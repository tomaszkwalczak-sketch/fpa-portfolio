// The Management report: the one place that holds its public Publish-to-web address and the list of its pages for the phone images.
// The address is public by design (it is the link anyone can open). "&language=en-US" gives English number formats whatever the browser language is.
import captured from './powerbi.json'

export const REPORT_URL =
  'https://app.powerbi.com/view?r=eyJrIjoiNTE2NmFiMTMtMGM2OC00ZDAyLWI4ZmItNjRmYTEzY2ViZWU3IiwidCI6IjIyY2Q1ZTVmLTU1MWEtNGRkMC04NTY1LWQ3ODVjYzQyMjJiMyJ9&language=en-US'

/** Where the landing page's tile and links go: the page of this site that shows the report. */
export const REPORT_PAGE = '/powerbi/'

export interface ReportPage {
  key: string
  title: string
  pageName: string // the page's id in the report (powerbi/FinancialAnalysis.Report/definition/pages)
  width: number // of the image, in pixels
  height: number
}

/** The four pages shown as images on a phone, in order. The images are made by tools/capture_powerbi.py. */
export const PAGES: ReportPage[] = captured.pages
export const CAPTURED = captured.captured
export const DATA_AS_OF = captured.data_as_of

/** The report opened on one page. Without a page the service opens the report on the page it was last saved on. */
export const reportUrl = (pageName: string = PAGES[0].pageName): string => `${REPORT_URL}&pageName=${pageName}`

export const imageUrl = (page: ReportPage, ext: 'webp' | 'jpg'): string => `/media/powerbi/${page.key}.${ext}`
