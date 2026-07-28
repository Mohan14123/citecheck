"use client";

import { useState, useEffect } from "react";

export type LLMProvider = "groq" | "grok" | "openai" | "ollama";

interface SettingsPanelProps {
  isOpen: boolean;
  onClose: () => void;
}

export default function SettingsPanel({ isOpen, onClose }: SettingsPanelProps) {
  const [provider, setProvider] = useState<LLMProvider>("ollama");
  const [apiKey, setApiKey] = useState("");
  const [model, setModel] = useState("");
  const [status, setStatus] = useState<"configured" | "missing" | "testing" | "error" | "success">("missing");
  const [statusMessage, setStatusMessage] = useState("");

  useEffect(() => {
    const savedProvider = localStorage.getItem("llm_provider") as LLMProvider | null;
    const savedKey = localStorage.getItem("llm_api_key");
    const savedModel = localStorage.getItem("llm_model");

    if (savedProvider) {
      if (savedProvider === "groq") {
        setProvider("ollama");
        localStorage.setItem("llm_provider", "ollama");
      } else {
        setProvider(savedProvider);
      }
    }
    if (savedKey) {
      setApiKey(savedKey);
      setStatus("configured");
    }
    if (savedModel) setModel(savedModel);
  }, []);

  const handleSave = () => {
    localStorage.setItem("llm_provider", provider);
    localStorage.setItem("llm_api_key", apiKey);
    localStorage.setItem("llm_model", model);
    
    if (provider !== "ollama" && !apiKey) {
      setStatus("missing");
      setStatusMessage("API Key required for cloud providers");
    } else {
      setStatus("configured");
      setStatusMessage("Settings saved successfully.");
    }
    
    setTimeout(() => {
      onClose();
    }, 1000);
  };

  const handleTestConnection = async () => {
    setStatus("testing");
    setStatusMessage("Testing connection...");
    
    try {
      const baseUrl = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
      const res = await fetch(`${baseUrl}/health`, {
        method: "GET",
        headers: {
          "X-LLM-Provider": provider,
          "X-LLM-Key": apiKey
        }
      });
      
      if (res.ok) {
        setStatus("success");
        setStatusMessage("Connection successful!");
      } else {
        setStatus("error");
        setStatusMessage(`Failed: ${res.statusText}`);
      }
    } catch (err) {
      setStatus("error");
      setStatusMessage(`Error: ${err instanceof Error ? err.message : 'Unknown error'}`);
    }
  };

  if (!isOpen) return null;

  return (
    <div className={`settings-panel ${isOpen ? 'open' : ''}`}>
      <div className="settings-header">
        <h2>AI Settings (BYOK)</h2>
        <button className="close-btn" onClick={onClose}>
          &times;
        </button>
      </div>

      <div className="settings-content">
        <div className="settings-group">
          <label>LLM Provider</label>
          <select 
            value={provider}
            onChange={(e) => setProvider(e.target.value as LLMProvider)}
          >
            <option value="groq">Groq (Free/Fast)</option>
            <option value="grok">xAI Grok</option>
            <option value="openai">OpenAI</option>
            <option value="ollama">Ollama (Local)</option>
          </select>
        </div>

        <div className="settings-group">
          <div className="label-row">
            <label>API Key</label>
            {provider === "ollama" && <span className="hint-text">Optional</span>}
          </div>
          <input 
            type="password"
            value={apiKey}
            onChange={(e) => setApiKey(e.target.value)}
            placeholder={provider === "ollama" ? "Not needed for local" : "sk-..."}
          />
          <p className="hint-text">Your key is stored locally in your browser.</p>
        </div>

        <div className="settings-group">
          <label>Custom Model (Optional)</label>
          <input 
            type="text"
            value={model}
            onChange={(e) => setModel(e.target.value)}
            placeholder="e.g. gpt-4o"
          />
          <p className="hint-text">Leave blank to use the provider default.</p>
        </div>

        <div className={`status-box status-${status}`}>
          <span className="status-indicator"></span>
          <span className="status-text">
            {status === 'missing' ? 'Configuration required' : 
             status === 'configured' ? 'Configured (Not tested)' : 
             statusMessage}
          </span>
        </div>
      </div>

      <div className="settings-footer">
        <button 
          className="btn-secondary"
          onClick={handleTestConnection}
          disabled={status === 'testing'}
        >
          {status === 'testing' ? 'Testing...' : 'Test Connection'}
        </button>
        <button 
          className="btn-primary"
          onClick={handleSave}
        >
          Save Settings
        </button>
      </div>
    </div>
  );
}
