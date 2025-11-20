import React, { useEffect, useState, useRef } from "react";
import axios from "axios";

export default function TestPage() {
  const [questions, setQuestions] = useState([]);
  const [attemptId, setAttemptId] = useState(null);
  const [current, setCurrent] = useState(1);
  const [started, setStarted] = useState(false);
  const [finished, setFinished] = useState(false);
  const [result, setResult] = useState(null);

  // NEW: For OMR mode
  const [omrMode, setOmrMode] = useState(false);

  const timerRef = useRef(null);
  const [secondsLeft, setSecondsLeft] = useState(180 * 60);

  useEffect(() => {
    axios.get("/questions")
      .then((r) => {
        const qs = (r.data || []).map((q) => ({
          id: q.id,
          image: q.image,
          explanation: q.explanation,
          marked: null,
        }));
        setQuestions(qs);
      })
      .catch(() => setQuestions([]));
  }, []);

  const startTest = async () => {
    const resp = await axios.post(
      "/attempts",
      new URLSearchParams({ user_id: "user1" })
    );

    setAttemptId(resp.data.attempt_id);
    setStarted(true);
    setFinished(false);

    timerRef.current = setInterval(() => {
      setSecondsLeft((s) => {
        if (s <= 1) {
          clearInterval(timerRef.current);
          endTest();
          return 0;
        }
        return s - 1;
      });
    }, 1000);
  };

  const selectOption = async (qId, opt) => {
    if (!attemptId) {
      alert("Start test first");
      return;
    }

    await axios.post(
      `/attempts/${attemptId}/select`,
      new URLSearchParams({ question_id: qId, marked_option: opt })
    );

    setQuestions((prev) =>
      prev.map((q) => (q.id === qId ? { ...q, marked: opt } : q))
    );
  };

  const endTest = async () => {
    if (timerRef.current) clearInterval(timerRef.current);
    if (!attemptId) return;

    const resp = await axios.post(`/attempts/${attemptId}/submit`);
    setResult(resp.data);
    setFinished(true);
    setStarted(false);
  };

  // Navigate
  const goTo = (n) => {
    if (n < 1) n = 1;
    if (n > questions.length) n = questions.length;
    setCurrent(n);
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const next = () => goTo(current + 1);
  const prev = () => goTo(current - 1);

  // Timer
  const minutes = Math.floor(secondsLeft / 60);
  const seconds = secondsLeft % 60;

  // =====================================================
  // 📌 NEW: UPLOAD OMR SHEET
  // =====================================================
  const uploadOMR = async (event) => {
    const file = event.target.files[0];
    if (!file) return;

    const form = new FormData();
    form.append("file", file);

    await axios.post("/upload/omr", form);

    alert("OMR Sheet Uploaded Successfully!");
    setOmrMode(true); // enable evaluation button
  };

  // =====================================================
  // 📌 NEW: EVALUATE OMR SHEET
  // =====================================================
  const evaluateOMR = async () => {
    const resp = await axios.post("/evaluate_omr");
    setResult(resp.data);
    setFinished(true);
    setStarted(false);
    setOmrMode(false);
  };

  // =====================================================
  // RESULT PAGE
  // =====================================================
  if (finished) {
    return (
      <div>
        <h2>Result: {result.score}</h2>

        {result.details.map((d) => (
          <div
            key={d.question_id}
            style={{
              border: "1px solid #ddd",
              padding: 12,
              margin: "16px 0",
              background: "white",
              width: "100%",
            }}
          >
            <img
              src={d.question_image}
              style={{ width: "100%", objectFit: "contain" }}
              alt=""
            />

            <div style={{ marginTop: 10 }}>
              Selected: {d.selected || "-"} | Correct: {d.correct}
            </div>

            <img
              src={d.explanation_image}
              style={{
                marginTop: 10,
                width: "100%",
                height: "auto",
                objectFit: "contain",
              }}
              alt=""
            />
          </div>
        ))}
      </div>
    );
  }

  // =====================================================
  // MAIN TEST PAGE (WITH OMR BUTTONS)
  // =====================================================
  return (
    <div className="app">
      {/* HEADER */}
      <div className="header" style={{ display: "flex", justifyContent: "space-between" }}>
        <strong>Online Test</strong>
        <div>
          Time Left: {String(minutes).padStart(2, "0")}:
          {String(seconds).padStart(2, "0")}
        </div>
      </div>

      {/* CONTROL BUTTONS */}
      <div className="controls" style={{ marginTop: 8 }}>
        {!started && <button onClick={startTest}>Start Test</button>}
        {started && <button onClick={endTest}>End Test</button>}

        {/* NEW: OMR UPLOAD */}
        <input
          type="file"
          accept="image/*"
          onChange={uploadOMR}
          style={{ marginLeft: 20 }}
        />

        {/* NEW: OMR EVALUATION BUTTON */}
        {omrMode && (
          <button onClick={evaluateOMR} style={{ marginLeft: 10, background: "#333", color: "white" }}>
            Evaluate OMR
          </button>
        )}
      </div>

      {/* PAGE BODY: LEFT QUESTION & RIGHT NAV */}
      <div style={{ display: "flex", gap: 20, marginTop: 12 }}>
        <div style={{ flex: 3 }}>
          {questions.length > 0 && (
            <>
              <h3>Question {current}</h3>
              <img
                className="question-img"
                src={questions[current - 1].image}
                alt=""
              />
            </>
          )}

          <div style={{ marginTop: 8 }}>
            {["A", "B", "C", "D"].map((opt) => (
              <button
                key={opt}
                className={
                  "option-btn " +
                  (questions[current - 1]?.marked === opt ? "selected" : "")
                }
                onClick={() =>
                  selectOption(questions[current - 1].id, opt)
                }
              >
                {opt}
              </button>
            ))}
          </div>

          <div style={{ marginTop: 12 }}>
            <button onClick={prev}>Previous</button>
            <button onClick={next} style={{ marginLeft: 8 }}>
              Next
            </button>
          </div>
        </div>

        <div style={{ flex: 1 }}>
          <h4>Question List</h4>
          <div style={{ maxHeight: 520, overflowY: "auto" }}>
            {questions.map((q, idx) => (
              <button
                key={q.id}
                className={"nav-btn " + (q.marked ? "selected" : "")}
                onClick={() => goTo(idx + 1)}
              >
                {idx + 1}
              </button>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
