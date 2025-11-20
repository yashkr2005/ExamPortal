import React, { useState, useEffect } from 'react';
import UploadPage from './components/UploadPage';
import TestPage from './components/TestPage';
import './styles.css';

export default function App() {
  const [view, setView] = useState('upload'); // 'upload' or 'test'
  const [processed, setProcessed] = useState(false);

  useEffect(() => {
    // Check if backend has questions loaded
    fetch('/questions')
      .then((r) => r.json())
      .then((data) => {
        if (Array.isArray(data) && data.length > 0) setProcessed(true);
      })
      .catch(() => {});
  }, []);

  return (
    <div className="app">
      {/* Removed left sidebar completely */}

      {/* Show UploadPage first and automatically switch to test when done */}
      {view === 'upload' && (
        <UploadPage
          onProcessed={() => {
            setProcessed(true);
            setView('test');
          }}
        />
      )}

      {view === 'test' && <TestPage />}
    </div>
  );
}
