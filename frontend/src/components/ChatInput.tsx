import React, { useState, useRef, useEffect } from 'react';
import { Send } from 'lucide-react';

interface ChatInputProps {
  onSend: (message: string) => void;
  isLoading: boolean;
}

export default function ChatInput({ onSend, isLoading }: ChatInputProps) {
  const [text, setText] = useState('');
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  // Auto-resize logic
  useEffect(() => {
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto';
      textareaRef.current.style.height = `${Math.min(textareaRef.current.scrollHeight, 200)}px`;
    }
  }, [text]);

  const handleSend = () => {
    if (text.trim() && !isLoading) {
      onSend(text.trim());
      setText('');
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  return (
    <div style={{
      position: 'absolute',
      bottom: 0,
      left: 0,
      right: 0,
      background: 'linear-gradient(180deg, rgba(255,255,255,0) 0%, var(--bg-color) 20%)',
      padding: '32px 15% 24px',
    }}>
      <div style={{
        maxWidth: '800px',
        margin: '0 auto',
        position: 'relative',
        boxShadow: '0 0 15px rgba(0,0,0,0.1)',
        borderRadius: '12px',
        backgroundColor: 'var(--bg-color)',
        border: '1px solid var(--border-color)',
      }}>
        <textarea
          ref={textareaRef}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Ask a legal question..."
          disabled={isLoading}
          style={{
            width: '100%',
            maxHeight: '200px',
            resize: 'none',
            border: 'none',
            background: 'transparent',
            padding: '16px 48px 16px 16px',
            fontSize: '15px',
            fontFamily: 'inherit',
            color: 'var(--text-primary)',
            outline: 'none',
            lineHeight: '1.5'
          }}
          rows={1}
        />
        <button 
          onClick={handleSend}
          disabled={!text.trim() || isLoading}
          style={{
            position: 'absolute',
            right: '8px',
            bottom: '8px',
            background: text.trim() && !isLoading ? 'var(--accent-color)' : 'transparent',
            color: text.trim() && !isLoading ? '#fff' : 'var(--text-secondary)',
            border: 'none',
            borderRadius: '8px',
            padding: '8px',
            cursor: text.trim() && !isLoading ? 'pointer' : 'not-allowed',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            transition: 'all 0.2s ease'
          }}
        >
          <Send size={18} />
        </button>
      </div>
      <div style={{
        textAlign: 'center',
        fontSize: '11px',
        color: 'var(--text-secondary)',
        marginTop: '12px'
      }}>
        Legislative AI can make mistakes. Verify important information.
      </div>
    </div>
  );
}
