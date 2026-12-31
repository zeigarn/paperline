import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { createBrowserRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { App, makeQueryClient } from './App'
import { applyLanguage, readLanguage } from './i18n'
import { applyAppearance, readAppearance } from './ui/appearance'
import './styles.css'

applyAppearance(readAppearance())
applyLanguage(readLanguage())

const root = document.getElementById('root')
if (!root) throw new Error('The page has no root element.')

// The editor uses this kind of router to ask before unsaved changes are lost.
const router = createBrowserRouter([{ path: '*', element: <App queries={makeQueryClient()} /> }])

createRoot(root).render(
  <StrictMode>
    <RouterProvider router={router} />
  </StrictMode>,
)
