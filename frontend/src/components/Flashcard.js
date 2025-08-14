import React, { useState, useEffect } from "react";
import axios from "axios";

function Flashcard({ userId }) {
  const [flashcard, setFlashcard] = useState(null);
  const [showAnswer, setShowAnswer] = useState(false);
  const [progress, setProgress] = useState(null);

  useEffect(() => {
    fetchNext();
    // eslint-disable-next-line
  }, []);

  const fetchNext = async () => {
    const res = await axios.get(`/api/flashcards/next?user_id=${userId}`);
    setFlashcard(res.data.flashcard);
    setProgress(res.data.progress);
    setShowAnswer(false);
  };

  const handleAnswer = async (correct) => {
    await axios.post("/api/flashcards/answer", {
      flashcard_id: flashcard.id,
      user_id: userId,
      correct,
    });
    fetchNext();
  };

  if (!flashcard) return <div>No flashcards available.</div>;

  return (
    <div>
      <h3>Flashcard</h3>
      <div>
        <strong>Q:</strong> {flashcard.question}
        <button onClick={() => setShowAnswer(true)}>Show Answer</button>
        {showAnswer && <div><strong>A:</strong> {flashcard.answer}</div>}
        <div>
          <small>
            Source: {flashcard.document_name}, Page {flashcard.page_number}
          </small>
        </div>
        <button onClick={() => handleAnswer(true)}>Correct</button>
        <button onClick={() => handleAnswer(false)}>Wrong</button>
      </div>
      {progress && (
        <div>
          <span>Correct: {progress.correct_count}</span>
          <span>Wrong: {progress.wrong_count}</span>
        </div>
      )}
    </div>
  );
}

export default Flashcard;