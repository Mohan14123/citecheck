'use client';

import React, { useState } from 'react';
import ChatLayout from '../components/ChatLayout';
import MessageList from '../components/MessageList';
import ChatInput from '../components/ChatInput';
import { Message } from '../types';
import Link from 'next/link';

export default function Home() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [isLoading, setIsLoading] = useState(false);

  const handleSendMessage = async (content: string) => {
    // 1. Add user message to UI immediately
    const userMsg: Message = { role: 'user', content };
    setMessages(prev => [...prev, userMsg]);
    setIsLoading(true);

    try {
      // 2. Call backend (placeholder URL, assuming running locally on port 8000)
      // We will add proper env variable for API base url later
      const res = await fetch('http://localhost:8000/v1/qa', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ query: content })
      });

      if (!res.ok) {
        throw new Error(`API error: ${res.status}`);
      }

      const data = await res.json();
      
      // 3. Map backend contract to our Message state
      const assistantMsg: Message = {
        role: 'assistant',
        content: data.answer,
        citations: data.citations,
        verified: data.verified
      };

      setMessages(prev => [...prev, assistantMsg]);
    } catch (error) {
      console.error(error);
      // fallback error message
      setMessages(prev => [...prev, {
        role: 'assistant',
        content: "Sorry, I encountered an error communicating with the backend API."
      }]);
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div style={{ position: 'relative' }}>
      <div style={{ position: 'absolute', top: '10px', right: '10px', zIndex: 10 }}>
        <Link href="/analyze" style={{ color: '#a8c7fa', textDecoration: 'none', background: '#1a1d24', padding: '8px 12px', borderRadius: '6px', border: '1px solid #30363d' }}>
          Document Analyzer &rarr;
        </Link>
      </div>
      <ChatLayout>
        <MessageList messages={messages} isLoading={isLoading} />
        <ChatInput onSend={handleSendMessage} isLoading={isLoading} />
      </ChatLayout>
    </div>
  );
}
