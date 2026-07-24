'use client';

import React, { useState } from 'react';
import styles from './page.module.css';
import Link from 'next/link';
import { useToast } from '../../components/ToastProvider';

interface Violation {
  act_id: string;
  section: string;
  reason: string;
  penalty: string;
}

interface AnalyzeResponse {
  summary: string;
  cause: string;
  violations: Violation[];
}

export default function DocumentAnalyzer() {
  const [text, setText] = useState('');
  const [file, setFile] = useState<File | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [result, setResult] = useState<AnalyzeResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const { addToast } = useToast();

  const handleAnalyze = async () => {
    if (!text && !file) {
      setError("Please paste a document or upload a file.");
      addToast("Please paste a document or upload a file.", "error");
      return;
    }
    
    setIsLoading(true);
    setError(null);
    setResult(null);

    try {
      const baseUrl = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';
      const provider = localStorage.getItem('llm_provider') || 'groq';
      const key = localStorage.getItem('llm_api_key') || '';
      
      let res;
      if (file) {
        const formData = new FormData();
        formData.append("file", file);
        
        res = await fetch(`${baseUrl}/v1/analyze/upload`, {
          method: 'POST',
          headers: {
            'X-LLM-Provider': provider,
            'X-LLM-Key': key
          },
          body: formData
        });
      } else {
        res = await fetch(`${baseUrl}/v1/analyze`, {
          method: 'POST',
          headers: { 
            'Content-Type': 'application/json',
            'X-LLM-Provider': provider,
            'X-LLM-Key': key
          },
          body: JSON.stringify({ document_text: text })
        });
      }

      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        throw new Error(errData.detail || `API error: ${res.status}`);
      }

      const data = await res.json();
      setResult(data);
    } catch (err: any) {
      setError(err.message || "Failed to analyze document.");
      addToast("Analysis failed. Please try again.", "error");
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className={styles.container}>
      <header className={styles.header}>
        <h1>Legal Document Analyzer</h1>
        <p>Paste a bill or legal document to extract cause, summary, and violations.</p>
        <Link href="/" className={styles.navLink}>Back to Chat</Link>
      </header>

      <main className={styles.main}>
        <div className={styles.inputSection}>
          <textarea
            className={styles.textArea}
            placeholder="Paste your legal document text here..."
            value={text}
            onChange={(e) => setText(e.target.value)}
            disabled={isLoading}
          />
          <div className={styles.fileUploadStub}>
            <label htmlFor="file-upload" className={styles.fileLabel}>
              Or upload a file (Stub)
            </label>
            <input
              id="file-upload"
              type="file"
              onChange={(e) => setFile(e.target.files ? e.target.files[0] : null)}
              disabled={isLoading}
            />
            {file && <span className={styles.fileName}>{file.name}</span>}
          </div>
          <button 
            className={styles.analyzeButton} 
            onClick={handleAnalyze} 
            disabled={isLoading || (!text && !file)}
          >
            {isLoading ? 'Analyzing...' : 'Analyze Document'}
          </button>
          {error && <div className={styles.error}>{error}</div>}
        </div>

        {result && (
          <div className={styles.resultsSection}>
            <h2>Analysis Results</h2>
            
            <div className={styles.card}>
              <h3>Primary Cause / Legal Issue</h3>
              <p>{result.cause}</p>
            </div>

            <div className={styles.card}>
              <h3>Document Summary</h3>
              <p>{result.summary}</p>
            </div>

            <div className={styles.card}>
              <h3>Violations Identified</h3>
              {result.violations.length === 0 ? (
                <p>No violations identified.</p>
              ) : (
                <ul className={styles.violationsList}>
                  {result.violations.map((v, i) => (
                    <li key={i} className={styles.violationItem}>
                      <h4>{v.act_id} - Section {v.section}</h4>
                      <p><strong>Reason:</strong> {v.reason}</p>
                      <p className={styles.penalty}><strong>Penalty:</strong> {v.penalty}</p>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
