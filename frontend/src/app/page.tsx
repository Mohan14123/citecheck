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
  const { addToast } = useToast();

  useEffect(() => {
    // Check if configuration is needed on mount
    const provider = localStorage.getItem("llm_provider");
    const key = localStorage.getItem("llm_api_key");
    if (!provider || (provider !== 'ollama' && !key)) {
      setNeedsConfig(true);
    }
  }, []);

  const handleSendMessage = async (content: string) => {
    const userMsg: Message = { role: 'user', content };
    setMessages(prev => [...prev, userMsg]);
    setIsLoading(true);

    try {
      const baseUrl = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';
      const provider = localStorage.getItem('llm_provider') || 'groq';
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
  };

  return (
    <div style={{ position: 'relative', overflow: 'hidden' }}>
      <div style={{ position: 'absolute', top: '10px', right: '10px', zIndex: 10, display: 'flex', gap: '10px', alignItems: 'center' }}>
        {needsConfig && (
          <span style={{ color: '#d97706', fontSize: '12px', background: 'rgba(217,119,6,0.1)', padding: '4px 8px', borderRadius: '4px' }}>
            Setup required
          </span>
        )}
        <button 
          onClick={() => { setIsSettingsOpen(true); setNeedsConfig(false); }}
          style={{ background: 'none', border: 'none', cursor: 'pointer', color: 'var(--text-secondary)', fontSize: '20px' }}
          title="Settings"
        >
          ⚙️
        </button>
        <Link href="/analyze" style={{ color: '#a8c7fa', textDecoration: 'none', background: '#1a1d24', padding: '8px 12px', borderRadius: '6px', border: '1px solid #30363d' }}>
          Document Analyzer &rarr;
        </Link>
      </div>
      
      <ChatLayout>
        <MessageList messages={messages} isLoading={isLoading} />
        <ChatInput onSend={handleSendMessage} isLoading={isLoading} />
      </ChatLayout>

      <SettingsPanel isOpen={isSettingsOpen} onClose={() => setIsSettingsOpen(false)} />
    </div>
  );
}
