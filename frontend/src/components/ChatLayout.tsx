import React from 'react';

export default function ChatLayout({ children }: { children: React.ReactNode }) {
  return (
    <div style={{ display: 'flex', height: '100vh', width: '100vw', overflow: 'hidden' }}>
      {/* Sidebar */}
      <aside style={{
        width: '260px',
        backgroundColor: 'var(--bg-color)',
        borderRight: '1px solid var(--border-color)',
        display: 'flex',
        flexDirection: 'column',
        padding: '16px'
      }}>
        <h1 style={{ 
          fontSize: '18px', 
          fontWeight: 600,
          color: 'var(--text-primary)',
          letterSpacing: '-0.02em',
          marginBottom: '24px'
        }}>
          Legislative AI
        </h1>
        <div style={{ flex: 1 }}>
          <p style={{ fontSize: '12px', color: 'var(--text-secondary)' }}>Chat History (Coming Soon)</p>
        </div>
      </aside>

      {/* Main Chat Area */}
      <main style={{ 
        flex: 1, 
        display: 'flex', 
        flexDirection: 'column',
        backgroundColor: 'var(--bg-color)',
        position: 'relative'
      }}>
        {children}
      </main>
    </div>
  );
}
