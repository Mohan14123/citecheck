import React, { useState } from 'react';
import ReactMarkdown from 'react-markdown';
import { Message, Citation } from '../types';
import { AlertCircle } from 'lucide-react';
import CitationBadge from './CitationBadge';

interface MessageBubbleProps {
  message: Message;
}

export default function MessageBubble({ message }: MessageBubbleProps) {
  const isUser = message.role === 'user';
  
  return (
    <div className="animate-fade-in" style={{
      padding: '24px 15%',
      backgroundColor: isUser ? 'var(--bg-color)' : 'var(--bg-secondary)',
      borderBottom: '1px solid var(--border-color)',
    }}>
      <div style={{
        maxWidth: '800px',
        margin: '0 auto',
        display: 'flex',
        gap: '24px'
      }}>
        {/* Avatar Placeholder */}
        <div style={{
          width: '30px',
          height: '30px',
          borderRadius: '4px',
          flexShrink: 0,
          backgroundColor: isUser ? '#5e5e5e' : 'var(--accent-color)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          color: 'white',
          fontWeight: 600,
          fontSize: '14px'
        }}>
          {isUser ? 'U' : 'AI'}
        </div>

        {/* Content */}
        <div style={{ flex: 1, minWidth: 0, overflowWrap: 'break-word' }}>
          
          {/* Warning for unverified citations */}
          {!isUser && message.verified === false && (
            <div style={{
              display: 'flex',
              alignItems: 'center',
              gap: '8px',
              padding: '12px',
              backgroundColor: 'rgba(220, 38, 38, 0.1)',
              border: '1px solid #ef4444',
              borderRadius: '6px',
              color: '#ef4444',
              fontSize: '14px',
              marginBottom: '16px'
            }}>
              <AlertCircle size={16} />
              <span>Warning: Citations could not be completely verified against the retrieved legal text.</span>
            </div>
          )}

          {/* Confidence Score Bar */}
          {!isUser && message.confidence !== undefined && (
            <div style={{ marginBottom: '16px', display: 'flex', alignItems: 'center', gap: '8px' }}>
              <div style={{ fontSize: '12px', color: 'var(--text-secondary)' }}>Confidence:</div>
              <div style={{ flex: 1, height: '6px', backgroundColor: 'var(--bg-secondary)', borderRadius: '3px', overflow: 'hidden' }}>
                <div style={{ 
                  height: '100%', 
                  width: `${message.confidence * 100}%`, 
                  backgroundColor: message.confidence > 0.8 ? '#10a37f' : message.confidence > 0.5 ? '#f59e0b' : '#ef4444',
                  transition: 'width 0.5s ease-out'
                }} />
              </div>
              <div style={{ fontSize: '12px', fontWeight: 600, color: 'var(--text-primary)' }}>
                {(message.confidence * 100).toFixed(0)}%
              </div>
            </div>
          )}

          {/* Markdown renderer for assistant, raw text for user */}
          <div style={{ fontSize: '15px', lineHeight: '1.6' }}>
            {isUser ? (
              <div style={{ whiteSpace: 'pre-wrap' }}>{message.content}</div>
            ) : (
              <ReactMarkdown>{message.content}</ReactMarkdown>
            )}
          </div>

          {/* Citation Badges */}
          {!isUser && message.citations && message.citations.length > 0 && (
            <div style={{ marginTop: '16px', display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
              {message.citations.map((citation, idx) => (
                <CitationBadge key={idx} index={idx + 1} citation={citation} />
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
