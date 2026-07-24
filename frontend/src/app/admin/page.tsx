"use client";

import React, { useState, useEffect } from 'react';
import Link from 'next/link';

interface SystemStats {
  database?: {
    total_sections: number;
    acts: Array<{ act_id: string; sections: number }>;
    error?: string;
  };
  qdrant?: {
    collection: string;
    vectors_count: number;
    status: string;
    error?: string;
  };
  neo4j?: {
    nodes: number;
    edges: number;
    error?: string;
  };
  cache?: {
    size: number;
    max_size: number;
    hits_exact: number;
    hits_semantic: number;
    misses: number;
    hit_rate: number;
    error?: string;
  };
}

export default function AdminDashboard() {
  const [stats, setStats] = useState<SystemStats | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  
  // Ingest form state
  const [ingestFile, setIngestFile] = useState('');
  const [ingestActId, setIngestActId] = useState('');
  const [ingestActName, setIngestActName] = useState('');
  const [ingestYear, setIngestYear] = useState('');
  const [ingestStatus, setIngestStatus] = useState<{ type: 'success' | 'error', message: string } | null>(null);

  const fetchStats = async () => {
    setIsLoading(true);
    setError(null);
    try {
      const baseUrl = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';
      const res = await fetch(`${baseUrl}/v1/admin/stats`);
      if (!res.ok) throw new Error('Failed to fetch stats');
      const data = await res.json();
      setStats(data);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    fetchStats();
  }, []);

  const handleIngest = async (e: React.FormEvent) => {
    e.preventDefault();
    setIngestStatus(null);
    try {
      const baseUrl = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';
      const res = await fetch(`${baseUrl}/v1/admin/ingest`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          file_path: ingestFile,
          act_id: ingestActId,
          act_name: ingestActName,
          year: parseInt(ingestYear, 10)
        })
      });
      if (!res.ok) throw new Error('Failed to trigger ingestion');
      const data = await res.json();
      setIngestStatus({ type: 'success', message: data.message });
      setIngestFile('');
      setIngestActId('');
      setIngestActName('');
      setIngestYear('');
    } catch (err: any) {
      setIngestStatus({ type: 'error', message: err.message });
    }
  };

  const handleClearCache = async () => {
    try {
      const baseUrl = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';
      const res = await fetch(`${baseUrl}/v1/admin/cache/clear`, { method: 'POST' });
      if (!res.ok) throw new Error('Failed to clear cache');
      fetchStats();
    } catch (err: any) {
      alert(`Error clearing cache: ${err.message}`);
    }
  };

  return (
    <div style={{ padding: '40px', maxWidth: '1000px', margin: '0 auto', fontFamily: 'var(--font-family)' }}>
      <header style={{ marginBottom: '32px', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <div>
          <h1 style={{ fontSize: '24px', fontWeight: 600, marginBottom: '8px' }}>Admin Dashboard</h1>
          <p style={{ color: 'var(--text-secondary)' }}>System overview and data ingestion management.</p>
        </div>
        <Link href="/" style={{ color: '#a8c7fa', textDecoration: 'none', background: '#1a1d24', padding: '8px 12px', borderRadius: '6px', border: '1px solid #30363d' }}>
          Back to Chat &rarr;
        </Link>
      </header>

      {error && (
        <div style={{ padding: '16px', background: 'rgba(220, 38, 38, 0.1)', color: '#ef4444', border: '1px solid #ef4444', borderRadius: '6px', marginBottom: '24px' }}>
          {error}
        </div>
      )}

      {isLoading ? (
        <div style={{ textAlign: 'center', padding: '40px', color: 'var(--text-secondary)' }}>Loading system statistics...</div>
      ) : stats ? (
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '24px', marginBottom: '40px' }}>
          
          {/* Database Stats */}
          <div style={{ background: 'var(--bg-secondary)', padding: '24px', borderRadius: '8px', border: '1px solid var(--border-color)' }}>
            <h2 style={{ fontSize: '18px', fontWeight: 600, marginBottom: '16px' }}>PostgreSQL (Documents)</h2>
            {stats.database?.error ? (
              <p style={{ color: '#ef4444' }}>{stats.database.error}</p>
            ) : (
              <>
                <div style={{ fontSize: '32px', fontWeight: 700, color: 'var(--accent-color)' }}>{stats.database?.total_sections || 0}</div>
                <p style={{ color: 'var(--text-secondary)', marginBottom: '16px' }}>Total Sections Indexed</p>
                <ul style={{ listStyle: 'none', padding: 0 }}>
                  {stats.database?.acts.map((act) => (
                    <li key={act.act_id} style={{ display: 'flex', justifyContent: 'space-between', padding: '8px 0', borderTop: '1px solid var(--border-color)' }}>
                      <span style={{ fontWeight: 500 }}>{act.act_id}</span>
                      <span style={{ color: 'var(--text-secondary)' }}>{act.sections} sections</span>
                    </li>
                  ))}
                </ul>
              </>
            )}
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: '24px' }}>
            {/* Qdrant Stats */}
            <div style={{ background: 'var(--bg-secondary)', padding: '24px', borderRadius: '8px', border: '1px solid var(--border-color)' }}>
              <h2 style={{ fontSize: '18px', fontWeight: 600, marginBottom: '16px' }}>Qdrant (Vectors)</h2>
              {stats.qdrant?.error ? (
                <p style={{ color: '#ef4444' }}>{stats.qdrant.error}</p>
              ) : (
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <div>
                    <div style={{ fontSize: '24px', fontWeight: 700, color: 'var(--accent-color)' }}>{stats.qdrant?.vectors_count || 0}</div>
                    <p style={{ color: 'var(--text-secondary)' }}>Embeddings in '{stats.qdrant?.collection}'</p>
                  </div>
                  <div style={{ padding: '4px 8px', background: 'rgba(16, 163, 127, 0.1)', color: '#10a37f', borderRadius: '4px', fontSize: '12px', fontWeight: 600 }}>
                    {stats.qdrant?.status.toUpperCase()}
                  </div>
                </div>
              )}
            </div>

            {/* Neo4j Stats */}
            <div style={{ background: 'var(--bg-secondary)', padding: '24px', borderRadius: '8px', border: '1px solid var(--border-color)' }}>
              <h2 style={{ fontSize: '18px', fontWeight: 600, marginBottom: '16px' }}>Neo4j (Knowledge Graph)</h2>
              {stats.neo4j?.error ? (
                <p style={{ color: '#ef4444' }}>{stats.neo4j.error}</p>
              ) : (
                <div style={{ display: 'flex', gap: '24px' }}>
                  <div>
                    <div style={{ fontSize: '24px', fontWeight: 700, color: 'var(--accent-color)' }}>{stats.neo4j?.nodes || 0}</div>
                    <p style={{ color: 'var(--text-secondary)' }}>Nodes</p>
                  </div>
                  <div>
                    <div style={{ fontSize: '24px', fontWeight: 700, color: 'var(--accent-color)' }}>{stats.neo4j?.edges || 0}</div>
                    <p style={{ color: 'var(--text-secondary)' }}>Relationships</p>
                  </div>
                </div>
              )}
            </div>
            
            {/* Cache Stats */}
            <div style={{ background: 'var(--bg-secondary)', padding: '24px', borderRadius: '8px', border: '1px solid var(--border-color)' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '16px' }}>
                <h2 style={{ fontSize: '18px', fontWeight: 600 }}>Semantic Cache</h2>
                <button onClick={handleClearCache} style={{ background: 'transparent', color: '#ef4444', border: '1px solid #ef4444', borderRadius: '4px', padding: '4px 8px', fontSize: '12px', cursor: 'pointer' }}>Clear Cache</button>
              </div>
              {stats.cache?.error ? (
                <p style={{ color: '#ef4444' }}>{stats.cache.error}</p>
              ) : (
                <div>
                  <div style={{ display: 'flex', gap: '24px', marginBottom: '12px' }}>
                    <div>
                      <div style={{ fontSize: '20px', fontWeight: 700, color: 'var(--text-primary)' }}>{stats.cache?.size}/{stats.cache?.max_size}</div>
                      <p style={{ color: 'var(--text-secondary)', fontSize: '12px' }}>Items Cached</p>
                    </div>
                    <div>
                      <div style={{ fontSize: '20px', fontWeight: 700, color: 'var(--text-primary)' }}>{(stats.cache?.hit_rate ? (stats.cache.hit_rate * 100).toFixed(1) : 0)}%</div>
                      <p style={{ color: 'var(--text-secondary)', fontSize: '12px' }}>Hit Rate</p>
                    </div>
                  </div>
                  <div style={{ fontSize: '12px', color: 'var(--text-secondary)' }}>
                    Exact Hits: {stats.cache?.hits_exact} | Semantic Hits: {stats.cache?.hits_semantic} | Misses: {stats.cache?.misses}
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      ) : null}

      <div style={{ background: 'var(--bg-secondary)', padding: '32px', borderRadius: '8px', border: '1px solid var(--border-color)' }}>
        <h2 style={{ fontSize: '20px', fontWeight: 600, marginBottom: '8px' }}>Trigger Data Ingestion</h2>
        <p style={{ color: 'var(--text-secondary)', marginBottom: '24px' }}>Run the ingestion pipeline in the background for a new act.</p>
        
        {ingestStatus && (
          <div style={{ padding: '16px', borderRadius: '6px', marginBottom: '24px', 
            background: ingestStatus.type === 'success' ? 'rgba(16, 163, 127, 0.1)' : 'rgba(220, 38, 38, 0.1)',
            color: ingestStatus.type === 'success' ? '#10a37f' : '#ef4444',
            border: `1px solid ${ingestStatus.type === 'success' ? '#10a37f' : '#ef4444'}`
          }}>
            {ingestStatus.message}
          </div>
        )}

        <form onSubmit={handleIngest} style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '16px' }}>
          <div>
            <label style={{ display: 'block', marginBottom: '8px', fontSize: '14px', fontWeight: 500 }}>File Path (Relative to backend/)</label>
            <input 
              type="text" 
              required
              value={ingestFile}
              onChange={(e) => setIngestFile(e.target.value)}
              placeholder="data/raw/new_act.pdf"
              style={{ width: '100%', padding: '10px', borderRadius: '6px', border: '1px solid var(--border-color)', background: 'var(--bg-color)', color: 'var(--text-primary)', outline: 'none' }}
            />
          </div>
          <div>
            <label style={{ display: 'block', marginBottom: '8px', fontSize: '14px', fontWeight: 500 }}>Act ID (Slug)</label>
            <input 
              type="text" 
              required
              value={ingestActId}
              onChange={(e) => setIngestActId(e.target.value)}
              placeholder="e.g. companies_act_2013"
              style={{ width: '100%', padding: '10px', borderRadius: '6px', border: '1px solid var(--border-color)', background: 'var(--bg-color)', color: 'var(--text-primary)', outline: 'none' }}
            />
          </div>
          <div>
            <label style={{ display: 'block', marginBottom: '8px', fontSize: '14px', fontWeight: 500 }}>Full Act Name</label>
            <input 
              type="text" 
              required
              value={ingestActName}
              onChange={(e) => setIngestActName(e.target.value)}
              placeholder="e.g. The Companies Act, 2013"
              style={{ width: '100%', padding: '10px', borderRadius: '6px', border: '1px solid var(--border-color)', background: 'var(--bg-color)', color: 'var(--text-primary)', outline: 'none' }}
            />
          </div>
          <div>
            <label style={{ display: 'block', marginBottom: '8px', fontSize: '14px', fontWeight: 500 }}>Enactment Year</label>
            <input 
              type="number" 
              required
              value={ingestYear}
              onChange={(e) => setIngestYear(e.target.value)}
              placeholder="e.g. 2013"
              style={{ width: '100%', padding: '10px', borderRadius: '6px', border: '1px solid var(--border-color)', background: 'var(--bg-color)', color: 'var(--text-primary)', outline: 'none' }}
            />
          </div>
          <div style={{ gridColumn: '1 / -1', marginTop: '8px' }}>
            <button 
              type="submit"
              style={{ padding: '12px 24px', backgroundColor: 'var(--accent-color)', color: 'white', border: 'none', borderRadius: '6px', fontWeight: 500, cursor: 'pointer' }}
            >
              Start Ingestion Pipeline
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
