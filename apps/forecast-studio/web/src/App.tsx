import { lazy, Suspense } from 'react'
import { Route, Routes } from 'react-router-dom'
import { DraftProvider } from './app/draft'
import { StartVersionProvider } from './app/startVersion'
import { SessionProvider } from './app/session'
import { ToastProvider } from './app/toast'
import Home from './pages/Home'
import { Shell } from './shell/Shell'

const PL = lazy(() => import('./pages/PL'))
const Baseline = lazy(() => import('./pages/Baseline'))
const Drivers = lazy(() => import('./pages/Drivers'))
const Adjust = lazy(() => import('./pages/Adjust'))
const Scenarios = lazy(() => import('./pages/Scenarios'))
const Cash = lazy(() => import('./pages/Cash'))
const Publish = lazy(() => import('./pages/Publish'))

export default function App() {
  return (
    <ToastProvider>
      <SessionProvider>
        <DraftProvider>
          <StartVersionProvider>
          <Shell>
            <Suspense fallback={<div className="skel big" />}>
              <Routes>
                <Route path="/" element={<Home />} />
                <Route path="/pl" element={<PL />} />
                <Route path="/baseline" element={<Baseline />} />
                <Route path="/drivers" element={<Drivers />} />
                <Route path="/adjust" element={<Adjust />} />
                <Route path="/scenarios" element={<Scenarios />} />
                <Route path="/cash" element={<Cash />} />
                <Route path="/publish" element={<Publish />} />
                <Route path="*" element={<Home />} />
              </Routes>
            </Suspense>
          </Shell>
          </StartVersionProvider>
        </DraftProvider>
      </SessionProvider>
    </ToastProvider>
  )
}
