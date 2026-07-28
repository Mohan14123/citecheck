'use client';

import React, { useState, useEffect } from 'react';
import styles from './page.module.css';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import { useToast } from '../../components/ToastProvider';
import ChatLayout from '../../components/ChatLayout';
import SettingsPanel from '../../components/SettingsPanel';
import { Book, Plus, MessageSquare, User, FileUp, FileText, X } from 'lucide-react';

interface Violation {
  act_id: string;
  section: string;
  reason: string;
  penalty: string;
}

interface AnalyzeResponse {
  summary: string;
  cause: string;
  violations: Violation[];
}

export default function CaseBundles() {
  const [text, setText] = useState('');
  const [file, setFile] = useState<File | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [result, setResult] = useState<AnalyzeResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isSettingsOpen, setIsSettingsOpen] = useState(false);
  const [chatHistory, setChatHistory] = useState<{id: string, title: string, date: string}[]>([]);
  const [activeTab, setActiveTab] = useState<'chats' | 'sources'>('chats');
  const [uploadMode, setUploadMode] = useState<'file' | 'text'>('file');
  const [bundleName, setBundleName] = useState('Case Bundle');
  
  const searchParams = useSearchParams();
  const bundleId = searchParams?.get('id');
  const { addToast } = useToast();

  useEffect(() => {
    // Load history
    const savedHistory = localStorage.getItem("legai_chat_history");
    if (savedHistory) {
      try {
        setChatHistory(JSON.parse(savedHistory));
      } catch (e) {}
    }
    
    // Load bundle name
    if (bundleId) {
      const savedBundles = localStorage.getItem("legai_case_bundles");
      if (savedBundles) {
        try {
          const bundles = JSON.parse(savedBundles);
          const bundle = bundles.find((b: any) => b.id === bundleId);
          if (bundle) {
            setBundleName(bundle.name);
          }
        } catch (e) {}
      }
    }
  }, [bundleId]);

  const handleAnalyze = async () => {
    if (!text && !file) {
      setError("Please paste a document or upload a file.");
      addToast("Please paste a document or upload a file.", "error");
      return;
    }
    
    setIsLoading(true);
    setError(null);
    setResult(null);

    try {
      const baseUrl = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';
      let provider = localStorage.getItem('llm_provider') || 'ollama';
      if (provider === 'groq') {
        provider = 'ollama';
        localStorage.setItem('llm_provider', 'ollama');
      }
      const key = localStorage.getItem('llm_api_key') || '';
      
      let res;
      if (file) {
        const formData = new FormData();
        formData.append("file", file);
        
        res = await fetch(`${baseUrl}/v1/analyze/upload`, {
          method: 'POST',
          headers: {
            'X-LLM-Provider': provider,
            'X-LLM-Key': key
          },
          body: formData
        });
      } else {
        res = await fetch(`${baseUrl}/v1/analyze`, {
          method: 'POST',
          headers: { 
            'Content-Type': 'application/json',
            'X-LLM-Provider': provider,
            'X-LLM-Key': key
          },
          body: JSON.stringify({ document_text: text })
        });
      }

      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        throw new Error(errData.detail || `API error: ${res.status}`);
      }

      const data = await res.json();
      setResult(data);
    } catch (err: any) {
      setError(err.message || "Failed to analyze document.");
      addToast("Analysis failed. Please try again.", "error");
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <>
    <ChatLayout 
      onOpenSettings={() => setIsSettingsOpen(true)}
      chatHistory={chatHistory}
    >
      <div className={styles.container}>
        <div className={styles.projectHeader}>
          <div className={styles.projectIcon}>
            <Book size={24} color="#fff" />
          </div>
          <h1>{bundleName}</h1>
        </div>

        <main className={styles.main}>
          {/* New Chat Input */}
          <div className={styles.newChatBar}>
            <Plus size={20} color="var(--text-secondary)" />
            <input type="text" placeholder={`New chat in ${bundleName}`} />
            <button className={styles.micButton}>
              <MessageSquare size={18} />
            </button>
          </div>

          {/* Tabs */}
          <div className={styles.tabs}>
            <button 
              className={`${styles.tab} ${activeTab === 'chats' ? styles.activeTab : ''}`}
              onClick={() => setActiveTab('chats')}
            >
              Chats
            </button>
            <button 
              className={`${styles.tab} ${activeTab === 'sources' ? styles.activeTab : ''}`}
              onClick={() => setActiveTab('sources')}
            >
              Sources
            </button>
          </div>

          <div className={styles.tabContent}>
            {activeTab === 'chats' && (
              <div className={styles.chatsList}>
                {chatHistory.length === 0 ? (
                  <p className={styles.emptyState}>No chats yet in this bundle.</p>
                ) : (
                  // Placeholder for bundle specific chats
                  chatHistory.slice(0, 3).map((chat) => (
                    <div key={chat.id} className={styles.chatRow}>
                      <div className={styles.chatAvatar}>
                        <User size={16} />
                      </div>
                      <div className={styles.chatDetails}>
                        <h4>{chat.title}</h4>
                        <p>Discussing details relevant to {bundleName}</p>
                      </div>
                      <span className={styles.chatDate}>{chat.date}</span>
                    </div>
                  ))
                )}
              </div>
            )}

            {activeTab === 'sources' && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '2rem' }}>
                <div className={styles.inputSection}>
                  <div className={styles.modeToggle}>
                    <button 
                      className={`${styles.toggleBtn} ${uploadMode === 'file' ? styles.activeToggle : ''}`}
                      onClick={() => setUploadMode('file')}
                    >
                      <FileUp size={16} style={{ display: 'inline', marginRight: '6px', verticalAlign: 'text-bottom' }} />
                      Upload File
                    </button>
                    <button 
                      className={`${styles.toggleBtn} ${uploadMode === 'text' ? styles.activeToggle : ''}`}
                      onClick={() => setUploadMode('text')}
                    >
                      <FileText size={16} style={{ display: 'inline', marginRight: '6px', verticalAlign: 'text-bottom' }} />
                      Paste Text
                    </button>
                  </div>

                  {uploadMode === 'text' ? (
                    <textarea
                      className={styles.textArea}
                      placeholder="Paste your legal document text here..."
                      value={text}
                      onChange={(e) => setText(e.target.value)}
                      disabled={isLoading}
                    />
                  ) : (
                    <>
                      {!file ? (
                        <div className={styles.dropZone}>
                          <input
                            type="file"
                            onChange={(e) => setFile(e.target.files ? e.target.files[0] : null)}
                            disabled={isLoading}
                            accept=".pdf,.docx,.txt,.md,.zip"
                          />
                          <FileUp size={32} className={styles.dropZoneIcon} />
                          <div className={styles.dropZoneText}>Click or drag file to this area to upload</div>
                          <div className={styles.dropZoneSubtext}>Supported formats: PDF, DOCX, TXT, ZIP</div>
                        </div>
                      ) : (
                        <div className={styles.selectedFileCard}>
                          <div className={styles.fileInfo}>
                            <FileText size={20} color="var(--text-secondary)" />
                            <span className={styles.fileName}>{file.name}</span>
                          </div>
                          <button 
                            className={styles.removeBtn}
                            onClick={() => setFile(null)}
                            title="Remove file"
                          >
                            <X size={18} />
                          </button>
                        </div>
                      )}
                    </>
                  )}

                  <button 
                    className={styles.analyzeButton} 
                    onClick={handleAnalyze} 
                    disabled={isLoading || (uploadMode === 'text' ? !text : !file)}
                  >
                    {isLoading ? 'Processing Bundle...' : 'Create Case Bundle'}
                  </button>
                  {error && <div className={styles.error}>{error}</div>}
                </div>

                {result && (
                  <div className={styles.resultsSection}>
                    <h2>Bundle Extracted Context</h2>
                    <p style={{ color: 'var(--text-secondary)', marginBottom: '16px', fontSize: '14px' }}>
                      This context will be pinned and prioritized during your chat session.
                    </p>
                    
                    <div className={styles.card}>
                      <h3>Primary Cause / Legal Issue</h3>
                      <p>{result.cause}</p>
                    </div>

                    <div className={styles.card}>
                      <h3>Document Summary</h3>
                      <p>{result.summary}</p>
                    </div>

                    <div className={styles.card}>
                      <h3>Violations Identified</h3>
                      {result.violations.length === 0 ? (
                        <p>No violations identified.</p>
                      ) : (
                        <ul className={styles.violationsList}>
                          {result.violations.map((v, i) => (
                            <li key={i} className={styles.violationItem}>
                              <h4>{v.act_id} - Section {v.section}</h4>
                              <p><strong>Reason:</strong> {v.reason}</p>
                              <p className={styles.penalty}><strong>Penalty:</strong> {v.penalty}</p>
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
        </main>
      </div>
    </ChatLayout>
    <SettingsPanel isOpen={isSettingsOpen} onClose={() => setIsSettingsOpen(false)} />
    </>
  );
}
