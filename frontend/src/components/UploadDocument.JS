// Example: src/components/UploadDocument.js
import axios from "axios";
import React, { useState } from "react";

function UploadDocument({ userId, onUpload }) {
  const [file, setFile] = useState(null);

  const handleUpload = async () => {
    const formData = new FormData();
    formData.append("file", file);
    // Upload PDF
    const res = await axios.post("/api/documents/upload", formData, {
      headers: { "Content-Type": "multipart/form-data" },
    });
    const documentId = res.data.document.id;
    // Auto-generate flashcards
    await axios.post(`/api/flashcards/generate?user_id=${userId}&document_id=${documentId}`);
    if (onUpload) onUpload();
    alert("Document uploaded and flashcards generated!");
  };

  return (
    <div>
      <input type="file" accept="application/pdf" onChange={e => setFile(e.target.files[0])} />
      <button onClick={handleUpload} disabled={!file}>Upload Document</button>
    </div>
  );
}

export default UploadDocument;