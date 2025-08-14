// Example: src/components/DocumentList.js
import axios from "axios";
import React from "react";

function DocumentList({ documents, userId, refresh }) {
  const generateFlashcards = async (documentId) => {
    await axios.post(`/api/flashcards/generate?user_id=${userId}&document_id=${documentId}`);
    alert("Flashcards generated!");
    if (refresh) refresh();
  };

  return (
    <div>
      {documents.map(doc => (
        <div key={doc.id}>
          <span>{doc.filename}</span>
          <button onClick={() => generateFlashcards(doc.id)}>
            Generate Flashcards
          </button>
        </div>
      ))}
    </div>
  );
}

export default DocumentList;