'use client';

import React, { useState, useEffect } from 'react';
import ChatLayout from '../components/ChatLayout';
import MessageList from '../components/MessageList';
import ChatInput from '../components/ChatInput';
import SettingsPanel from '../components/SettingsPanel';
import { useToast } from '../components/ToastProvider';
import { Message } from '../types';
import Link from 'next/link';

export default function Home() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [isSettingsOpen, setIsSettingsOpen] = useState(false);
  const [needsConfig, setNeedsConfig] = useState(false);
  const [chatHistory, setChatHistory] = useState<{id: string, title: string, date: string}[]>([]);
  const { addToast } = useToast();

  useEffect(() => {
    // Check if configuration is needed on mount
    const provider = localStorage.getItem("llm_provider");
    const key = localStorage.getItem("llm_api_key");
    if (!provider || (provider !== 'ollama' && !key)) {
      setNeedsConfig(true);
    }
    
    // Load history
    const savedHistory = localStorage.getItem("legai_chat_history");
    if (savedHistory) {
      try {
        setChatHistory(JSON.parse(savedHistory));
      } catch (e) {
        console.error("Failed to parse history");
      }
    }
  }, []);

  const handleSendMessage = async (content: string) => {
    const userMsg: Message = { role: 'user', content };
    setMessages(prev => [...prev, userMsg]);
    setIsLoading(true);

    try {
      const baseUrl = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';
      const provider = localStorage.getItem('llm_provider') || 'ollama';
      const key = localStorage.getItem('llm_api_key') || '';
      
      const res = await fetch(`${baseUrl}/v1/qa`, {
        method: 'POST',
        headers: { 
          'Content-Type': 'application/json',
          'X-LLM-Provider': provider,
          'X-LLM-Key': key
        },
        body: JSON.stringify({ query: content })
      });

      if (!res.ok) {
        throw new Error(`API error: ${res.status}`);
      }

      const data = await res.json();
      
      const assistantMsg: Message = {
        role: 'assistant',
        content: data.answer,
        citations: data.citations,
        verified: data.verified,
        confidence: data.confidence
      };

      setMessages(prev => [...prev, assistantMsg]);
    } catch (error) {
      console.error(error);
      addToast("Failed to fetch response. Check API key and settings.", "error");
      setMessages(prev => [...prev, {
        role: 'assistant',
        content: "Sorry, I encountered an error communicating with the backend API. Please check your settings and API key."
      }]);
    } finally {
      setIsLoading(false);
    }
    
    // Simple history save (creates a new entry if first message)
    if (messages.length === 0 && content.trim()) {
      const newHistory = [
        { id: Date.now().toString(), title: content.trim().substring(0, 30) + '...', date: new Date().toISOString() },
        ...chatHistory
      ];
      setChatHistory(newHistory);
      localStorage.setItem("legai_chat_history", JSON.stringify(newHistory));
    }
  };

  return (
    <div style={{ position: 'relative', overflow: 'hidden' }}>
      <div style={{ position: 'absolute', top: '10px', right: '10px', zIndex: 10, display: 'flex', gap: '10px', alignItems: 'center' }}>
        {needsConfig && (
          <span style={{ color: '#d97706', fontSize: '12px', background: 'rgba(217,119,6,0.1)', padding: '4px 8px', borderRadius: '4px' }}>
            Setup required
          </span>
        )}
      </div>
      
      <ChatLayout 
        onOpenSettings={() => { setIsSettingsOpen(true); setNeedsConfig(false); }}
        chatHistory={chatHistory}
      >
        {messages.length === 0 ? (
          <div style={{
            flex: 1,
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            justifyContent: 'center',
            padding: '40px 20px',
            gap: '32px',
          }}>
            <div style={{ textAlign: 'center' }}>
              <h1 style={{
                fontSize: '28px',
                fontWeight: 600,
                color: 'var(--text-primary)',
                marginBottom: '8px',
              }}>
                Legislative Intelligence
              </h1>
              <p style={{
                fontSize: '15px',
                color: 'var(--text-secondary)',
                maxWidth: '500px',
                lineHeight: '1.6',
              }}>
                Ask questions about Indian legislation. Every answer is backed by verified citations from the Companies Act, Consumer Protection Act, and IT Act.
              </p>
            </div>

            <div style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(2, 1fr)',
              gap: '12px',
              maxWidth: '600px',
              width: '100%',
            }}>
              {[
                "What is the penalty for loans to directors under the Companies Act?",
                "What are the consumer rights under Consumer Protection Act 2019?",
                "What constitutes cyber crime under the IT Act 2000?",
                "What are the compliance requirements for annual general meetings?",
              ].map((query, idx) => (
                <button
                  key={idx}
                  onClick={() => handleSendMessage(query)}
                  style={{
                    padding: '14px 16px',
                    backgroundColor: 'var(--bg-secondary)',
                    border: '1px solid var(--border-color)',
                    borderRadius: '12px',
                    cursor: 'pointer',
                    textAlign: 'left',
                    fontSize: '13px',
                    lineHeight: '1.5',
                    color: 'var(--text-primary)',
                    transition: 'border-color 0.2s, background-color 0.2s',
                  }}
                  onMouseEnter={(e) => {
                    e.currentTarget.style.borderColor = 'var(--accent-color)';
                    e.currentTarget.style.backgroundColor = 'var(--bg-color)';
                  }}
                  onMouseLeave={(e) => {
                    e.currentTarget.style.borderColor = 'var(--border-color)';
                    e.currentTarget.style.backgroundColor = 'var(--bg-secondary)';
                  }}
                >
                  {query}
                </button>
              ))}
            </div>

            <ChatInput onSend={handleSendMessage} isLoading={isLoading} />
          </div>
        ) : (
          <>
            <MessageList messages={messages} isLoading={isLoading} />
            <ChatInput onSend={handleSendMessage} isLoading={isLoading} />
          </>
        )}
      </ChatLayout>

      <SettingsPanel isOpen={isSettingsOpen} onClose={() => setIsSettingsOpen(false)} />
    </div>
  );
}
