import React, { useState, useEffect } from 'react';
import { Settings, User, MessageSquarePlus, History, FolderOpen, Plus, X } from 'lucide-react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';

interface ChatLayoutProps {
  children: React.ReactNode;
  onOpenSettings?: () => void;
  chatHistory?: { id: string; title: string; date: string }[];
}

export default function ChatLayout({ children, onOpenSettings, chatHistory = [] }: ChatLayoutProps) {
  const [isBundleModalOpen, setIsBundleModalOpen] = useState(false);
  const [bundleName, setBundleName] = useState('');
  const [bundles, setBundles] = useState<{id: string, name: string}[]>([]);
  const router = useRouter();

  useEffect(() => {
    const saved = localStorage.getItem('legai_case_bundles');
    if (saved) {
      try {
        setBundles(JSON.parse(saved));
      } catch(e) {}
    }
  }, []);

  const handleCreateBundle = (e: React.FormEvent) => {
    e.preventDefault();
    if (!bundleName.trim()) return;
    
    const newBundle = {
      id: Date.now().toString(),
      name: bundleName.trim()
    };
    
    const newBundles = [...bundles, newBundle];
    setBundles(newBundles);
    localStorage.setItem('legai_case_bundles', JSON.stringify(newBundles));
    
    setIsBundleModalOpen(false);
    setBundleName('');
    router.push(`/analyze?id=${newBundle.id}`);
  };

  return (
    <div style={{ display: 'flex', height: '100vh', width: '100vw', overflow: 'hidden' }}>
      {/* Sidebar */}
      <aside style={{
        width: '260px',
        backgroundColor: 'var(--sidebar-bg)',
        borderRight: '1px solid var(--border-color)',
        display: 'flex',
        flexDirection: 'column',
        padding: '0'
      }}>
        {/* Top Action */}
        <div style={{ padding: '12px', display: 'flex', flexDirection: 'column', gap: '4px' }}>
          <Link href="/" style={{
            display: 'flex',
            alignItems: 'center',
            gap: '12px',
            width: '100%',
            padding: '12px',
            backgroundColor: 'transparent',
            border: 'none',
            borderRadius: '6px',
            color: 'var(--text-primary)',
            fontSize: '14px',
            fontWeight: 500,
            cursor: 'pointer',
            textAlign: 'left',
            textDecoration: 'none'
          }}>
            <MessageSquarePlus size={18} />
            New Chat
          </Link>
          
          <div style={{ 
            marginTop: '16px',
            padding: '8px 12px',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            color: 'var(--text-secondary)',
            fontSize: '12px',
            fontWeight: 600,
            textTransform: 'uppercase',
            letterSpacing: '0.05em'
          }}>
            <span>Case Bundles</span>
            <button 
              onClick={() => setIsBundleModalOpen(true)}
              style={{
                background: 'transparent',
                border: 'none',
                color: 'var(--text-secondary)',
                cursor: 'pointer',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                padding: '2px',
                borderRadius: '4px'
              }}
              onMouseOver={(e) => e.currentTarget.style.color = 'var(--text-primary)'}
              onMouseOut={(e) => e.currentTarget.style.color = 'var(--text-secondary)'}
            >
              <Plus size={16} />
            </button>
          </div>

          {bundles.map(b => (
            <Link key={b.id} href={`/analyze?id=${b.id}`} style={{
              display: 'flex',
              alignItems: 'center',
              gap: '12px',
              width: '100%',
              padding: '12px',
              backgroundColor: 'transparent',
              border: 'none',
              borderRadius: '6px',
              color: 'var(--text-primary)',
              fontSize: '14px',
              fontWeight: 500,
              textDecoration: 'none'
            }}>
              <FolderOpen size={16} />
              {b.name}
            </Link>
          ))}
        </div>

        {/* History Header */}
        <div style={{ 
          padding: '8px 24px',
          color: 'var(--text-secondary)',
          fontSize: '12px',
          fontWeight: 600,
          textTransform: 'uppercase',
          letterSpacing: '0.05em'
        }}>
          Chats
        </div>
        <div style={{ flex: 1, overflowY: 'auto', padding: '0 12px' }}>
          {chatHistory.length === 0 ? (
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px', padding: '12px', color: 'var(--text-secondary)', fontSize: '12px' }}>
              <History size={14} />
              No previous chats
            </div>
          ) : (
            chatHistory.map(chat => (
              <button key={chat.id} style={{
                display: 'block',
                width: '100%',
                padding: '12px',
                backgroundColor: 'transparent',
                border: 'none',
                borderRadius: '6px',
                color: 'var(--text-primary)',
                fontSize: '14px',
                cursor: 'pointer',
                textAlign: 'left',
                whiteSpace: 'nowrap',
                overflow: 'hidden',
                textOverflow: 'ellipsis'
              }}>
                {chat.title}
              </button>
            ))
          )}
        </div>

        {/* Bottom Profile / Settings */}
        <div style={{ padding: '12px', borderTop: '1px solid var(--border-color)' }}>
          <button 
            onClick={onOpenSettings}
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              width: '100%',
              padding: '12px',
              backgroundColor: 'transparent',
              border: 'none',
              borderRadius: '6px',
              color: 'var(--text-primary)',
              cursor: 'pointer'
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
              <div style={{
                width: '28px',
                height: '28px',
                borderRadius: '50%',
                backgroundColor: '#10a37f',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                color: '#fff'
              }}>
                <User size={16} />
              </div>
              <span style={{ fontSize: '14px', fontWeight: 500 }}>User Profile</span>
            </div>
            <Settings size={16} color="var(--text-secondary)" />
          </button>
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

      {/* New Bundle Modal */}
      {isBundleModalOpen && (
        <div style={{
          position: 'fixed',
          top: 0, left: 0, right: 0, bottom: 0,
          backgroundColor: 'rgba(0, 0, 0, 0.5)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          zIndex: 9999
        }}>
          <div style={{
            backgroundColor: 'var(--bg-color)',
            borderRadius: '12px',
            width: '400px',
            maxWidth: '90%',
            boxShadow: '0 10px 25px rgba(0,0,0,0.2)',
            overflow: 'hidden'
          }}>
            <div style={{
              padding: '16px 20px',
              borderBottom: '1px solid var(--border-color)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between'
            }}>
              <h2 style={{ fontSize: '16px', fontWeight: 600, margin: 0 }}>Create a Case Bundle</h2>
              <button 
                onClick={() => setIsBundleModalOpen(false)}
                style={{ background: 'none', border: 'none', color: 'var(--text-secondary)', cursor: 'pointer' }}
              >
                <X size={20} />
              </button>
            </div>
            
            <form onSubmit={handleCreateBundle} style={{ padding: '20px' }}>
              <div style={{ marginBottom: '20px' }}>
                <label style={{ display: 'block', fontSize: '14px', fontWeight: 500, marginBottom: '8px' }}>
                  Bundle Name
                </label>
                <input 
                  autoFocus
                  type="text" 
                  value={bundleName}
                  onChange={(e) => setBundleName(e.target.value)}
                  placeholder="e.g. Enron v. State"
                  style={{
                    width: '100%',
                    padding: '10px 12px',
                    backgroundColor: 'var(--bg-secondary)',
                    border: '1px solid var(--border-color)',
                    borderRadius: '6px',
                    color: 'var(--text-primary)',
                    fontSize: '14px',
                    outline: 'none'
                  }}
                />
              </div>
              
              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '12px' }}>
                <button 
                  type="button"
                  onClick={() => setIsBundleModalOpen(false)}
                  style={{
                    padding: '8px 16px',
                    backgroundColor: 'transparent',
                    border: '1px solid var(--border-color)',
                    borderRadius: '6px',
                    color: 'var(--text-primary)',
                    fontSize: '14px',
                    fontWeight: 500,
                    cursor: 'pointer'
                  }}
                >
                  Cancel
                </button>
                <button 
                  type="submit"
                  disabled={!bundleName.trim()}
                  style={{
                    padding: '8px 16px',
                    backgroundColor: bundleName.trim() ? 'var(--accent-color)' : 'var(--bg-secondary)',
                    border: 'none',
                    borderRadius: '6px',
                    color: '#fff',
                    fontSize: '14px',
                    fontWeight: 500,
                    cursor: bundleName.trim() ? 'pointer' : 'not-allowed'
                  }}
                >
                  Create
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
