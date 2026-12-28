import { createRoot } from 'react-dom/client'
import './style.css'
import { RevisionApp } from './revisions/RevisionApp'

createRoot(document.getElementById('root')!).render(<RevisionApp />)
