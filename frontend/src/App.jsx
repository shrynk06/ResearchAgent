import { useState, useEffect, useRef } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { ToastContainer, toast } from "react-toastify";
import "react-toastify/dist/ReactToastify.css";
import "./App.css";

const API_BASE = "http://localhost:8000/api/v1";

async function submitResearch(question) {
  const res = await fetch(`${API_BASE}/research`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question }),
  });
  if (!res.ok) throw new Error(`${res.status}`);
  return res.json();
}

async function getHistory() {
  try {
    const res = await fetch(`${API_BASE}/history`);
    return res.json();
  } catch {
    return { sessions: [] };
  }
}

function useTypewriter(text, speed = 120) {
  const [displayed, setDisplayed] = useState("");
  const [done, setDone] = useState(false);
  const indexRef = useRef(0);
  const rafRef = useRef(null);

  useEffect(() => {
    if (!text) {
      setDisplayed("");
      setDone(false);
      indexRef.current = 0;
      return;
    }

    setDisplayed("");
    setDone(false);
    indexRef.current = 0;

    let lastTime = null;
    const msPerChar = 1000 / speed;

    function tick(timestamp) {
      if (!lastTime) lastTime = timestamp;
      const elapsed = timestamp - lastTime;
      const charsToAdd = Math.floor(elapsed / msPerChar);

      if (charsToAdd > 0) {
        indexRef.current = Math.min(indexRef.current + charsToAdd, text.length);
        setDisplayed(text.slice(0, indexRef.current));
        lastTime = timestamp;
      }

      if (indexRef.current < text.length) {
        rafRef.current = requestAnimationFrame(tick);
      } else {
        setDisplayed(text); 
        setDone(true);
      }
    }

    rafRef.current = requestAnimationFrame(tick);
    return () => {
      if (rafRef.current) cancelAnimationFrame(rafRef.current);
    };
  }, [text, speed]);

  return { displayed, done };
}

export default function App() {
  const [question, setQuestion] = useState("");
  const [currentReport, setCurrentReport] = useState(null);
  const [history, setHistory] = useState([]);
  const [isLoading, setIsLoading] = useState(false);
  const [activeSession, setActiveSession] = useState(null);
  const [activeNav, setActiveNav] = useState("new");
  const textareaRef = useRef(null);
  const reportEndRef = useRef(null);

  const { displayed, done } = useTypewriter(currentReport?.report ?? "", 120);

  useEffect(() => {
    getHistory().then((data) => setHistory(data.sessions || []));
  }, []);

  useEffect(() => {
    if (!done && reportEndRef.current) {
      reportEndRef.current.scrollIntoView({ behavior: "smooth", block: "end" });
    }
  }, [displayed, done]);

  const handleSubmit = async () => {
    if (question.trim().length < 10) {
      toast.warning("Ask something more specific");
      return;
    }
    setIsLoading(true);
    setCurrentReport(null);
    try {
      const result = await submitResearch(question);
      setCurrentReport(result);
      setActiveSession(result.session_id);
      setHistory((prev) => [
        { session_id: result.session_id, question, timestamp: new Date().toISOString() },
        ...prev,
      ]);
      if (result.from_memory) {
        toast.success("Answered from memory");
      } else {
        toast.success("Report ready — fetched from web");
      }
    } catch (err) {
      if (err.message === "422") toast.warning("That query can't be processed");
      else if (err.message === "0" || err.name === "TypeError")
        toast.error("Can't reach the backend. Is it running?");
      else toast.error("Something went wrong. Try again.");
    } finally {
      setIsLoading(false);
    }
  };

  const handleKeyDown = (e) => {
    if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) handleSubmit();
  };

  const loadSession = (session) => {
    setActiveSession(session.session_id);
    setActiveNav("history");
  };

  const handlePdfDownload = () => {
    toast.info("Preparing your PDF...");
  };

  return (
    <div className="app">
      <aside className="sidebar">
        <div className="sidebar-logo">
          <span className="logo-text">Research Agent</span>
        </div>

        <nav className="sidebar-nav">
          <button
            className={`nav-item ${activeNav === "new" ? "active" : ""}`}
            onClick={() => {
              setActiveNav("new");
              setCurrentReport(null);
              setQuestion("");
            }}
          >
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <circle cx="11" cy="11" r="8" />
              <path d="m21 21-4.35-4.35" />
            </svg>
            New Research
          </button>
          <button
            className={`nav-item ${activeNav === "history" ? "active" : ""}`}
            onClick={() => setActiveNav("history")}
          >
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M12 8v4l3 3m6-3a9 9 0 1 1-18 0 9 9 0 0 1 18 0z" />
            </svg>
            History
          </button>
        </nav>

        <div className="sidebar-divider" />

        <div className="sidebar-section-label">Recent</div>
        <div className="history-list">
          {history.length === 0 ? (
            <p className="history-empty">No research yet</p>
          ) : (
            history.map((session) => (
              <button
                key={session.session_id}
                className={`history-item ${
                  activeSession === session.session_id ? "active" : ""
                }`}
                onClick={() => loadSession(session)}
                title={session.question}
              >
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                  <path d="M9 12h6m-6 4h6m2 5H7a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5.586a1 1 0 0 1 .707.293l5.414 5.414a1 1 0 0 1 .293.707V19a2 2 0 0 1-2 2z" />
                </svg>
                <span>{session.question}</span>
              </button>
            ))
          )}
        </div>
      </aside>

      <main className="main">
        <div className="main-inner">

          <div className="input-section">
            <div className="input-label">What do you want to research?</div>
            <textarea
              ref={textareaRef}
              className="query-textarea"
              placeholder="Ask anything — the agent will search, synthesize, and remember..."
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              onKeyDown={handleKeyDown}
              rows={3}
              disabled={isLoading}
            />
            <div className="input-hint">⌘ + Enter to submit</div>
            <button
              className={`research-btn ${isLoading ? "loading" : ""}`}
              onClick={handleSubmit}
              disabled={isLoading}
            >
              {isLoading ? (
                <>
                  <span className="btn-spinner" />
                  Researching...
                </>
              ) : (
                <>
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                    <path d="M5 12h14M12 5l7 7-7 7" />
                  </svg>
                  Research
                </>
              )}
            </button>
          </div>

          {currentReport && (
            <div className="report-section">
              <div className="report-header">
                <div className="report-badges">
                  <span className="report-badge">
                    <svg viewBox="0 0 24 24" fill="currentColor" width="10" height="10">
                      <circle cx="12" cy="12" r="12" />
                    </svg>
                    Report ready
                  </span>
                  {currentReport.from_memory ? (
                    <span className="memory-badge">
                      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" width="10" height="10">
                        <path d="M12 2a10 10 0 1 0 0 20A10 10 0 0 0 12 2zm0 6v6l4 2" />
                      </svg>
                      From memory
                    </span>
                  ) : (
                    <span className="web-badge">
                      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" width="10" height="10">
                        <circle cx="12" cy="12" r="10" />
                        <path d="M2 12h20M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z" />
                      </svg>
                      Fetched from web
                    </span>
                  )}
                </div>

                {done && (
                  <a
                    href={`${API_BASE}/report/${currentReport.session_id}/pdf`}
                    download
                    className="pdf-btn"
                    onClick={handlePdfDownload}
                  >
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                      <path d="M12 15V3m0 12-4-4m4 4 4-4M2 17l.621 2.485A2 2 0 0 0 4.561 21h14.878a2 2 0 0 0 1.94-1.515L22 17" />
                    </svg>
                    Download PDF
                  </a>
                )}
              </div>

              <div className={`report-body ${!done ? "typing" : ""}`}>
                <ReactMarkdown remarkPlugins={[remarkGfm]}>
                  {displayed}
                </ReactMarkdown>
                {!done && <span className="cursor">▋</span>}
              </div>

              <div ref={reportEndRef} />

              {done && currentReport.sources && currentReport.sources.length > 0 && (
                <div className="sources-section sources-fadein">
                  <div className="sources-label">Sources</div>
                  <div className="sources-list">
                    {currentReport.sources.map((source, i) => (
                      <a
                        key={i}
                        href={source.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="source-card"
                      >
                        <div className="source-index">{i + 1}</div>
                        <div className="source-info">
                          <div className="source-title">{source.title}</div>
                          <div className="source-url">
                            {new URL(source.url).hostname.replace("www.", "")}
                          </div>
                        </div>
                        <svg className="source-arrow" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                          <path d="M7 17 17 7M7 7h10v10" />
                        </svg>
                      </a>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}

          {!currentReport && !isLoading && (
            <div className="empty-state">
              <div className="empty-icon">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1">
                  <circle cx="11" cy="11" r="8" />
                  <path d="m21 21-4.35-4.35" />
                  <path d="M11 8v6M8 11h6" />
                </svg>
              </div>
              <p className="empty-title">Start researching</p>
              <p className="empty-sub">
                Type a question above and hit Research. New topics fetch from
                the web and get stored. Known topics answer instantly from memory.
              </p>
            </div>
          )}

        </div>
      </main>

      <ToastContainer
        position="bottom-right"
        theme="dark"
        autoClose={3000}
        hideProgressBar={false}
        closeOnClick
        pauseOnHover
      />
    </div>
  );
}