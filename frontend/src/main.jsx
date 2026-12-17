import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import './index.css'
import App from './App.jsx'
import { applyPalette, getPalette } from './utils/theme.js'
import { AuthProvider } from './context/AuthContext.jsx'

applyPalette(getPalette()) // before the first paint, so there is no flash of other colours

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <BrowserRouter>
      <AuthProvider>
        <App />
      </AuthProvider>
    </BrowserRouter>
  </StrictMode>,
)
