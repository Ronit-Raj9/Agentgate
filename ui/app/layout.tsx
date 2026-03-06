import type { Metadata } from 'next'
import { Inter } from 'next/font/google'
import './globals.css'
import { NavSidebar } from '@/components/nav-sidebar'

const inter = Inter({ subsets: ['latin'] })

export const metadata: Metadata = {
  title: 'AgentGate Dashboard',
  description: 'Monitor and manage Claude Code hooks',
}

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode
}>) {
  return (
    <html lang="en" className="dark">
      <body className={`${inter.className} min-h-screen bg-background`}>
        <div className="flex min-h-screen">
          {/* Sidebar */}
          <aside className="w-64 border-r bg-muted/40 p-6">
            <div className="mb-6">
              <h1 className="text-xl font-bold">AgentGate</h1>
              <p className="text-sm text-muted-foreground">Dashboard</p>
            </div>
            <NavSidebar />
          </aside>

          {/* Main content */}
          <main className="flex-1 p-6">
            {children}
          </main>
        </div>
      </body>
    </html>
  )
}
