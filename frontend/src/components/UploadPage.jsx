import React, { useState } from 'react';
import axios from 'axios';

export default function UploadPage({onProcessed}) {
  const [progress, setProgress] = useState(0);
  const [message, setMessage] = useState('Ready to process. Place question.pdf and answer.pdf in backend/extract_pdfs/ and click Process.');
  const [running, setRunning] = useState(false);

  const simulate = async (steps) => {
    for (let s of steps) {
      setMessage(s.msg);
      setProgress(s.p);
      await new Promise(r => setTimeout(r, s.wait));
    }
  };

  const processAll = async () => {
    setRunning(true);
    await simulate([
      {msg:"Starting processing...", p:20, wait:400},
      {msg:"Extracting questions...", p:45, wait:600},
      {msg:"Extracting answers...", p:65, wait:600},
      {msg:"Generating images...", p:85, wait:600},
    ]);
    try{
      let r = await axios.post('/process');
      setMessage("Loading into DB...");
      setProgress(95);
      await new Promise(r=>setTimeout(r,300));
      setProgress(100);
      setMessage("Processing complete! You can start the test.");
      setRunning(false);
      if (onProcessed) onProcessed();
    }catch(e){
      setRunning(false);
      setMessage("Processing failed: "+(e.response?.data?.detail || e.message));
      setProgress(0);
    }
  };

  return (
    <div style={{background:'#fff',padding:20,borderRadius:8}}>
      <h2>Process PDFs from backend/extract_pdfs</h2>
      <div style={{marginTop:12}}>
        <div style={{marginBottom:8,color:'#444'}}>{message}</div>
        <button onClick={processAll} disabled={running} style={{padding:'8px 12px',background:'#2563eb',color:'#fff',borderRadius:6}}>
          {running ? 'Processing...' : 'Process PDFs'}
        </button>
      </div>
      <div style={{marginTop:20}}>
        <div style={{height:10,background:'#e5e7eb',borderRadius:5}}>
          <div style={{
            width:progress+'%',
            height:'100%',
            background:'#3b82f6',
            transition:'0.3s'
          }}></div>
        </div>
      </div>
    </div>
  );
}
