import React, { useState } from 'react';
import { Citation } from '../types';

interface CitationBadgeProps {
  index: number;
  citation: Citation;
}

export default function CitationBadge({ index, citation }: CitationBadgeProps) {
  const [isOpen, setIsOpen] = useState(false);
  const isVerified = citation.verified !== false;
  const badgeColor = isVerified ? '#10a37f' : '#dc2626';
  const badgeBg = isVerified ? 'rgba(16, 163, 127, 0.1)' : 'rgba(220, 38, 38, 0.1)';

  return (
    <div style={{ position: 'relative' }}>
      <button 
        onClick={() => setIsOpen(!isOpen)}
        style={{
          background: badgeBg,
          border: `1px solid ${badgeColor}`,
          borderRadius: '12px',
          padding: '2px 8px',
          fontSize: '11px',
          cursor: 'pointer',
          color: badgeColor,
          fontWeight: 500,
          display: 'inline-flex',
          alignItems: 'center',
          gap: '4px'
        }}
        title={isVerified ? "Verified Citation" : "Unverified Citation"}
      >
        <span>[{index}]</span>
        {citation.section_number && <span>Sec {citation.section_number}</span>}
      </button>

      {/* Simple Popover for the source text */}
      {isOpen && (
        <div style={{
          position: 'absolute',
          bottom: '100%',
          left: 0,
          marginBottom: '8px',
          width: '300px',
          backgroundColor: 'var(--bg-color)',
          border: '1px solid var(--border-color)',
          borderRadius: '6px',
          padding: '12px',
          boxShadow: '0 4px 6px -1px rgba(0, 0, 0, 0.1)',
          zIndex: 10
        }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '4px' }}>
            <div style={{ fontSize: '12px', fontWeight: 600 }}>
              {citation.act_id}
            </div>
            {citation.relevance_score !== undefined && (
              <div style={{ fontSize: '10px', color: 'var(--text-secondary)', background: 'var(--bg-secondary)', padding: '2px 4px', borderRadius: '4px' }}>
                Score: {(citation.relevance_score * 100).toFixed(0)}%
              </div>
            )}
          </div>
          <div style={{ fontSize: '11px', color: 'var(--text-secondary)', marginBottom: '8px' }}>
            {citation.section_title}
          </div>
          <div style={{ fontSize: '12px', fontStyle: 'italic', backgroundColor: 'var(--bg-secondary)', padding: '8px', borderRadius: '4px' }}>
            "{citation.quote}"
          </div>
        </div>
      )}
    </div>
  );
}
