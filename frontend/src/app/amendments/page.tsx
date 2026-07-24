"use client";

import React, { useState } from 'react';
import Link from 'next/link';
import DiffViewer from '../../components/DiffViewer';

interface AmendmentResponse {
  id: string;
  source_act_id: string;
  target_section_id: string;
  amendment_type: string;
  previous_text: string;
  new_text: string;
  effective_date: string;
}

export default function AmendmentsPage() {
  const [sectionId, setSectionId] = useState('');
  const [amendments, setAmendments] = useState<AmendmentResponse[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!sectionId.trim()) return;

    setIsLoading(true);
    setError(null);
    setAmendments([]);

    try {
      const baseUrl = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';
      const res = await fetch(`${baseUrl}/v1/amendments/${encodeURIComponent(sectionId)}`, {
        method: 'GET',
      });

      if (!res.ok) {
        throw new Error(`API error: ${res.status}`);
      }

      const data = await res.json();
      setAmendments(data);
      if (data.length === 0) {
        setError('No amendments found for this section.');
      }
    } catch (err: any) {
      setError(err.message || 'Failed to fetch amendments.');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div style={{ padding: '40px', maxWidth: '800px', margin: '0 auto', fontFamily: 'var(--font-family)' }}>
      <header style={{ marginBottom: '32px', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <div>
          <h1 style={{ fontSize: '24px', fontWeight: 600, marginBottom: '8px' }}>Amendment History</h1>
          <p style={{ color: 'var(--text-secondary)' }}>Track legislative changes over time.</p>
        </div>
        <Link href="/" style={{ color: '#a8c7fa', textDecoration: 'none', background: '#1a1d24', padding: '8px 12px', borderRadius: '6px', border: '1px solid #30363d' }}>
          Back to Chat &rarr;
        </Link>
      </header>

      <form onSubmit={handleSearch} style={{ display: 'flex', gap: '12px', marginBottom: '32px' }}>
        <input
          type="text"
          value={sectionId}
          onChange={(e) => setSectionId(e.target.value)}
          placeholder="Enter Section ID (e.g., it_act_2000_sec_66)"
          style={{
            flex: 1,
            padding: '12px',
            borderRadius: '6px',
            border: '1px solid var(--border-color)',
            background: 'var(--bg-secondary)',
            color: 'var(--text-primary)',
            fontSize: '16px',
            outline: 'none'
          }}
        />
        <button
          type="submit"
          disabled={isLoading || !sectionId.trim()}
          style={{
            padding: '0 24px',
            backgroundColor: 'var(--accent-color)',
            color: 'white',
            border: 'none',
            borderRadius: '6px',
            fontSize: '16px',
            fontWeight: 500,
            cursor: isLoading || !sectionId.trim() ? 'not-allowed' : 'pointer',
            opacity: isLoading || !sectionId.trim() ? 0.6 : 1
          }}
        >
          {isLoading ? 'Searching...' : 'Search'}
        </button>
      </form>

      {error && (
        <div style={{ padding: '16px', background: 'rgba(220, 38, 38, 0.1)', color: '#ef4444', border: '1px solid #ef4444', borderRadius: '6px', marginBottom: '24px' }}>
          {error}
        </div>
      )}

      {amendments.length > 0 && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '24px' }}>
          {amendments.map((amendment) => (
            <div key={amendment.id} style={{ border: '1px solid var(--border-color)', borderRadius: '8px', overflow: 'hidden' }}>
              <div style={{ background: 'var(--bg-secondary)', padding: '16px', borderBottom: '1px solid var(--border-color)' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <h3 style={{ fontSize: '16px', fontWeight: 600 }}>{amendment.amendment_type.toUpperCase()}</h3>
                  <span style={{ fontSize: '14px', color: 'var(--text-secondary)' }}>Effective: {amendment.effective_date}</span>
                </div>
                <p style={{ fontSize: '14px', color: 'var(--text-secondary)', marginTop: '4px' }}>
                  Source: {amendment.source_act_id}
                </p>
              </div>
              <div style={{ padding: '16px' }}>
                <DiffViewer oldText={amendment.previous_text || ''} newText={amendment.new_text || ''} />
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
