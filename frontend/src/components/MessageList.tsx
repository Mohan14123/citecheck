import React, { useRef, useEffect } from 'react';
import { Message } from '../types';
import MessageBubble from './MessageBubble';

interface MessageListProps {
  messages: Message[];
  isLoading: boolean;
}

export default function MessageList({ messages, isLoading }: MessageListProps) {
  const bottomRef = useRef<HTMLDivElement>(null);

  // Auto-scroll to bottom
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isLoading]);

  return (
    <div style={{
      flex: 1,
      overflowY: 'auto',
      paddingBottom: '120px' // Space for input area
    }}>
      {messages.length === 0 ? (
        <div style={{
          height: '100%',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          flexDirection: 'column',
          color: 'var(--text-secondary)',
          textAlign: 'center'
        }}>
          <h2 style={{ marginBottom: '8px', color: 'var(--text-primary)' }}>Welcome to Legislative AI</h2>
          <p>Ask a legal question, check compliance, or search amendments.</p>
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column' }}>
          {messages.map((msg, index) => (
            <MessageBubble key={index} message={msg} />
          ))}
          {isLoading && (
            <div style={{ padding: '24px', display: 'flex', justifyContent: 'center' }}>
              <div className="animate-pulse" style={{
                height: '12px',
                width: '12px',
                backgroundColor: 'var(--text-secondary)',
                borderRadius: '50%'
              }}></div>
            </div>
          )}
          <div ref={bottomRef} />
        </div>
      )}
    </div>
  );
}
