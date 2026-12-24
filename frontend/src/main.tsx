import '@fontsource/be-vietnam-pro/400.css'
import '@fontsource/be-vietnam-pro/500.css'
import '@fontsource/be-vietnam-pro/700.css'
import { MutationCache, QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import { App } from './App'
import { AuthProvider } from './auth/AuthContext'
import { PrefsProvider } from './auth/Prefs'
import { ToastProvider } from './components/Toast'
import './styles.css'

const client: QueryClient = new QueryClient({
  // The numbers of the seller and staff areas follow every action, whichever page did it.
  mutationCache: new MutationCache({
    onSettled: () => {
      client.invalidateQueries({ queryKey: ['seller', 'badges'] })
      for (const key of ['badges', 'work-queues', 'reports', 'me']) client.invalidateQueries({ queryKey: ['staff', key] })
    },
  }),
  defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false, staleTime: 30_000 } },
})

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={client}>
      <BrowserRouter>
        <AuthProvider>
          <PrefsProvider>
            <ToastProvider>
              <App />
            </ToastProvider>
          </PrefsProvider>
        </AuthProvider>
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
)
