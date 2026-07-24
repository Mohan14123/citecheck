"use client";

import React, { createContext, useContext, useState, useCallback, ReactNode } from 'react';

type ToastType = 'success' | 'error' | 'warning' | 'info';

interface Toast {
  id: string;
  message: string;
  type: ToastType;
}

interface ToastContextType {
  addToast: (message: string, type: ToastType) => void;
}

const ToastContext = createContext<ToastContextType | undefined>(undefined);

export function useToast() {
  const context = useContext(ToastContext);
  if (!context) {
    throw new Error('useToast must be used within a ToastProvider');
  }
  return context;
}

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);

  const addToast = useCallback((message: string, type: ToastType) => {
    const id = Math.random().toString(36).substr(2, 9);
    setToasts((prev) => [...prev, { id, message, type }]);

    // Auto dismiss after 5 seconds
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 5000);
  }, []);

  const removeToast = (id: string) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  };

  return (
    <ToastContext.Provider value={{ addToast }}>
      {children}
      <div style={{
        position: 'fixed',
        bottom: '24px',
        right: '24px',
        zIndex: 9999,
        display: 'flex',
        flexDirection: 'column',
        gap: '8px'
      }}>
        {toasts.map((toast) => {
          let bgColor = 'var(--bg-secondary)';
          let borderColor = 'var(--border-color)';
          let textColor = 'var(--text-primary)';
          
          if (toast.type === 'success') {
            bgColor = 'rgba(16, 163, 127, 0.1)';
            borderColor = '#10a37f';
            textColor = '#10a37f';
          } else if (toast.type === 'error') {
            bgColor = 'rgba(220, 38, 38, 0.1)';
            borderColor = '#dc2626';
            textColor = '#dc2626';
          } else if (toast.type === 'warning') {
            bgColor = 'rgba(217, 119, 6, 0.1)';
            borderColor = '#d97706';
            textColor = '#d97706';
          } else if (toast.type === 'info') {
            bgColor = 'rgba(37, 99, 235, 0.1)';
            borderColor = '#2563eb';
            textColor = '#2563eb';
          }

          return (
            <div
              key={toast.id}
              style={{
                backgroundColor: bgColor,
                border: `1px solid ${borderColor}`,
                color: textColor,
                padding: '12px 16px',
                borderRadius: '6px',
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                minWidth: '300px',
                boxShadow: '0 4px 6px -1px rgba(0, 0, 0, 0.1)',
                animation: 'fadeIn 0.3s ease-out forwards',
                fontSize: '14px'
              }}
            >
              <span>{toast.message}</span>
              <button 
                onClick={() => removeToast(toast.id)}
                style={{
                  background: 'none',
                  border: 'none',
                  color: 'inherit',
                  cursor: 'pointer',
                  fontSize: '18px',
                  opacity: 0.7,
                  padding: '0 0 0 12px'
                }}
              >
                &times;
              </button>
            </div>
          );
        })}
      </div>
    </ToastContext.Provider>
  );
}
