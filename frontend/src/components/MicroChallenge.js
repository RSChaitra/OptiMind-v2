import React, { useState, useEffect } from "react";
import axios from "axios";

function MicroChallenge({ userId }) {
  const [challenge, setChallenge] = useState(null);
  const [selected, setSelected] = useState(null);
  const [feedback, setFeedback] = useState("");

  useEffect(() => {
    fetchChallenge();
    // eslint-disable-next-line
  }, []);

  const fetchChallenge = async () => {
    const res = await axios.get(`/api/challenges/next?user_id=${userId}`);
    setChallenge(res.data.challenge);
    setSelected(null);
    setFeedback("");
  };

  const handleSelect = async (choice) => {
    setSelected(choice);
    const correct = choice === challenge.correct;
    setFeedback(correct ? "Correct!" : "Wrong!");
    await axios.post("/api/flashcards/answer", {
      flashcard_id: challenge.flashcard_id,
      user_id: userId,
      correct,
    });
    setTimeout(fetchChallenge, 1000);
  };

  if (!challenge) return <div>No challenges available.</div>;

  return (
    <div>
      <h3>Micro-Challenge</h3>
      <div>
        <strong>Q:</strong> {challenge.question}
        <div>
          {challenge.choices.map((c, i) => (
            <button key={i} onClick={() => handleSelect(c)} disabled={!!selected}>
              {c}
            </button>
          ))}
        </div>
        <div>
          <small>
            Source: {challenge.document_name}, Page {challenge.page_number}
          </small>
        </div>
        {feedback && <div>{feedback}</div>}
      </div>
    </div>
  );
}

export default MicroChallenge;