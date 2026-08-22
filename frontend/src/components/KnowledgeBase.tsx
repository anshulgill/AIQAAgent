import { useState, useEffect } from 'react';
import type { KtFile } from '../types';
import { uploadKtFile, listKtFiles, deleteKtFile } from '../api/client';

export default function KnowledgeBase() {
  const [files, setFiles] = useState<KtFile[]>([]);
  const [uploading, setUploading] = useState(false);
  const [dragActive, setDragActive] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    loadFiles();
  }, []);

  async function loadFiles() {
    try {
      const list = await listKtFiles();
      setFiles(list);
    } catch (err) {
      setError('Failed to fetch files from knowledge base.');
    }
  }

  async function handleFileChange(e: React.ChangeEvent<HTMLInputElement>) {
    if (e.target.files && e.target.files[0]) {
      await handleUpload(e.target.files[0]);
    }
  }

  async function handleUpload(file: File) {
    // Only text-based or json files for context
    const validExtensions = ['.txt', '.md', '.json', '.csv', '.xml'];
    const fileExt = file.name.slice(file.name.lastIndexOf('.')).toLowerCase();
    
    if (!validExtensions.includes(fileExt)) {
      setError('Unsupported file type. Please upload plain text (.txt, .md, .json) files.');
      return;
    }

    setUploading(true);
    setError(null);
    try {
      await uploadKtFile(file);
      await loadFiles();
    } catch (err) {
      setError('Failed to upload document.');
    } finally {
      setUploading(false);
    }
  }

  async function handleDelete(name: string) {
    if (!confirm(`Are you sure you want to delete ${name}?`)) return;
    try {
      await deleteKtFile(name);
      await loadFiles();
    } catch (err) {
      setError('Failed to delete document.');
    }
  }

  function formatBytes(bytes: number) {
    if (bytes === 0) return '0 Bytes';
    const k = 1024;
    const dm = 2;
    const sizes = ['Bytes', 'KB', 'MB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(dm)) + ' ' + sizes[i];
  }

  function handleDrag(e: React.DragEvent) {
    e.preventDefault();
    e.stopPropagation();
    if (e.type === 'dragenter' || e.type === 'dragover') {
      setDragActive(true);
    } else if (e.type === 'dragleave') {
      setDragActive(false);
    }
  }

  async function handleDrop(e: React.DragEvent) {
    e.preventDefault();
    e.stopPropagation();
    setDragActive(false);
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      await handleUpload(e.dataTransfer.files[0]);
    }
  }

  return (
    <div className="panel fade-in">
      <header className="panel-header">
        <h1>Knowledge Base</h1>
        <p className="panel-subtitle">
          Upload reference documents (business requirements, functionality rules, user flows) for Gemini to use as context when generating test cases.
        </p>
      </header>

      {error && (
        <div className="alert alert-error" style={{ marginBottom: '20px' }}>
          <span>⚠️ {error}</span>
          <button className="btn-close" onClick={() => setError(null)}>&times;</button>
        </div>
      )}

      <div className="scanner-layout" style={{ display: 'grid', gridTemplateColumns: '1fr', gap: '24px' }}>
        <div 
          className={`card dropzone ${dragActive ? 'active' : ''}`}
          onDragEnter={handleDrag}
          onDragOver={handleDrag}
          onDragLeave={handleDrag}
          onDrop={handleDrop}
          style={{
            border: '2px dashed var(--border)',
            borderRadius: '12px',
            padding: '40px',
            textAlign: 'center',
            background: 'var(--card-bg)',
            backdropFilter: 'blur(12px)',
            cursor: 'pointer',
            transition: 'all 0.2s ease',
            position: 'relative'
          }}
        >
          <input 
            type="file" 
            id="file-upload" 
            style={{ display: 'none' }} 
            onChange={handleFileChange}
            accept=".txt,.md,.json,.csv,.xml"
          />
          <label htmlFor="file-upload" style={{ cursor: 'pointer' }}>
            <div style={{ fontSize: '32px', marginBottom: '12px' }}>
              {uploading ? '⏳' : '📤'}
            </div>
            <h3>{uploading ? 'Uploading Document...' : 'Drag & drop business rules or click to upload'}</h3>
            <p style={{ color: 'var(--text-muted)', fontSize: '14px', marginTop: '6px' }}>
              Supported formats: .txt, .md, .json, .csv, .xml (Max 1MB)
            </p>
          </label>
        </div>

        <div className="card">
          <h2 style={{ marginBottom: '16px', fontSize: '18px', display: 'flex', alignItems: 'center', gap: '8px' }}>
            📁 Uploaded Documents 
            <span style={{ fontSize: '12px', padding: '2px 8px', borderRadius: '999px', background: 'var(--border)', color: 'var(--text-muted)' }}>
              {files.length}
            </span>
          </h2>
          
          {files.length === 0 ? (
            <div style={{ textAlign: 'center', padding: '40px 20px', color: 'var(--text-muted)' }}>
              No documents uploaded yet. Upload a .txt or .md business specification file to get started.
            </div>
          ) : (
            <div style={{ overflowX: 'auto' }}>
              <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left' }}>
                <thead>
                  <tr style={{ borderBottom: '1px solid var(--border)', color: 'var(--text-muted)', fontSize: '14px' }}>
                    <th style={{ padding: '12px' }}>Name</th>
                    <th style={{ padding: '12px' }}>Size</th>
                    <th style={{ padding: '12px' }}>Uploaded</th>
                    <th style={{ padding: '12px', textAlign: 'right' }}>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {files.map((file) => (
                    <tr key={file.name} style={{ borderBottom: '1px solid var(--border)', fontSize: '14px' }}>
                      <td style={{ padding: '12px', fontWeight: 500 }}>{file.name}</td>
                      <td style={{ padding: '12px', color: 'var(--text-muted)' }}>{formatBytes(file.size)}</td>
                      <td style={{ padding: '12px', color: 'var(--text-muted)' }}>
                        {new Date(file.uploaded_at).toLocaleString()}
                      </td>
                      <td style={{ padding: '12px', textAlign: 'right' }}>
                        <button 
                          className="btn-action btn-danger-hover" 
                          onClick={() => handleDelete(file.name)}
                          style={{
                            background: 'transparent',
                            border: 'none',
                            color: '#ef4444',
                            cursor: 'pointer',
                            fontSize: '16px',
                            padding: '4px 8px',
                            borderRadius: '4px'
                          }}
                        >
                          🗑️ Delete
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
