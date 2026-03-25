# 🧠 Research Agent (AI + Memory + Web Search)

A full-stack AI research system that:
- Answers questions using LLM knowledge
- Fetches live web data when needed
- Stores answers in local memory (ChromaDB)
- Displays results in a clean React UI with typewriter effect

Built with FastAPI + React + Groq + Tavily + ChromaDB

---

## 🚀 What this project does

You ask a question → system decides:

1. Check memory (ChromaDB)
2. If similar answer exists → return instantly
3. Else:
   - Needs web → fetch using Tavily
   - Else → answer using LLM
4. Save result for future reuse

---

## 🧩 Features

### 🧠 Smart Memory
- Stores previous answers locally
- Uses vector similarity search
- Avoids duplicate storage
- Returns cached answers instantly

### 🌐 Smart Routing
- Detects if question needs real-time data
- Uses:
  - Keyword heuristic (fast)
  - LLM fallback (accurate)

### ⚡ Fast AI (Groq)
- Ultra-fast LLM responses
- Models:
  - llama-3.1-8b-instant

### 🖥️ Frontend (React)

- Clean UI (Spotify-style dark theme)
- Typewriter effect for responses
- Markdown rendering
- Toast notifications
- Session history sidebar
- PDF download support

---

## 🛠️ Tech Stack

### Backend
- FastAPI
- Groq (LLM)
- Tavily (web search)
- ChromaDB (vector DB)
- SentenceTransformers (embeddings)

### Frontend
- React
- React Markdown
- React Toastify

---

## ⚙️ Setup

## 1. Clone repo
```bash
git clone <your-repo-url>
cd <project-folder>
