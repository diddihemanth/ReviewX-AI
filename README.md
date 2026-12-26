# ReviewX AI — Intelligent Code Review Platform

🔗 **Live Demo:** https://reviewx-ai.vercel.app/

🔗 **GitHub Repository:** https://github.com/diddihemanth/ReviewX-AI

![Python](https://img.shields.io/badge/Python-3.11+-blue?logo=python)
![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688?logo=fastapi)
![React](https://img.shields.io/badge/React-Frontend-61DAFB?logo=react)
![TypeScript](https://img.shields.io/badge/TypeScript-Frontend-3178C6?logo=typescript)
![Gemini](https://img.shields.io/badge/AI-Google%20Gemini-8E75B2)
![Release](https://img.shields.io/badge/Release-v1.0-success)

ReviewX AI is a full-stack intelligent code review platform that combines **static analysis, Google Gemini AI, repository intelligence, multi-agent verification, and reproducible benchmarking** to identify, explain, and assess potential software defects.

The platform is designed to help developers discover bugs, security vulnerabilities, runtime risks, and code quality issues before they reach production.

---

## Live Application

**Try ReviewX AI:** https://reviewx-ai.vercel.app/

Explore the portfolio showcase, run the deterministic demonstration, review sample findings, and explore the platform's architecture and benchmark results.

> Note: The public deployment currently provides deterministic static-analysis demos. Live Gemini analysis is protected by a backend API-key access guard to prevent unauthorized API usage.

---

## Key Features

### 1. Intelligent Code Review
- Python AST-based static analysis
- Gemini-powered semantic code review
- Security vulnerability detection
- Runtime exception and logic error detection
- Code quality and complexity analysis
- Unified review reports with source-level findings

### 2. Security Analysis
Detects potential security issues such as:
- SQL injection
- Command injection
- Unsafe shell execution
- Weak cryptographic algorithms
- Unsafe deserialization
- Risky dynamic code execution

### 3. Repository Intelligence
- Multi-file repository indexing
- AST-based symbol extraction
- Import and dependency resolution
- Dependency and call graph analysis
- Semantic code retrieval
- Cross-file context-aware review

### 4. Multi-Agent Review System
Specialized review agents focus on:
- Logic and correctness
- Security vulnerabilities
- Performance issues
- Test generation
- Finding verification

A verification layer evaluates AI-generated findings to reduce false positives and improve finding quality.

### 5. Benchmarking & Evaluation
ReviewX AI includes an experimental benchmarking platform for evaluating code-review performance.

- BugsInPy real-world bug dataset
- Ground-truth-based evaluation
- Precision, recall, and F1-score calculation
- Strict line-level and function-level matching
- False-positive and false-negative analysis
- Reproducible experiment tracking
- CSV and JSON result exports

### 6. Developer Dashboard
- Review statistics
- Severity distribution
- Finding categories
- Review history
- File-level breakdown
- Source code explorer
- Detailed explanations and suggested fixes

---

## Tech Stack

| Layer | Technologies |
|---|---|
| Frontend | React, TypeScript, Vite, Tailwind CSS |
| Backend | Python, FastAPI |
| AI Engine | Google Gemini API |
| Static Analysis | Python AST, Semgrep integration |
| Repository Intelligence | AST indexing, semantic retrieval, dependency graphs |
| Database | SQLite, PostgreSQL support |
| ORM | SQLAlchemy |
| Validation | Pydantic |
| Testing | Pytest, frontend build validation |
| Frontend Deployment | Vercel |
| Backend Deployment | Render |

---

## System Architecture

```text
                 Developer
                     |
                     v
          React + TypeScript UI
                 Vercel
                     |
               REST API
                     |
                     v
             FastAPI Backend
                 Render
                     |
          +----------+----------+
          |                     |
          v                     v
    Static Analysis       Gemini AI Review
      Python AST          Semantic Analysis
          |                     |
          +----------+----------+
                     |
                     v
           Multi-Agent Review
                     |
                     v
           Finding Verification
                     |
                     v
         Unified Review Results
                     |
          +----------+----------+
          |                     |
          v                     v
     Review History       Benchmark Engine
          |                     |
          v                     v
       Database          Evaluation Reports
```

---

## Benchmark Results

ReviewX AI has been experimentally evaluated using **26 authentic BugsInPy bugs across 5 Python repositories**.

The benchmark uses strict ground-truth matching and separates line-level results from function-level results.

The platform tracks:
- True positives
- False positives
- False negatives
- Precision
- Recall
- F1-score
- Detection stability
- Verification behavior

Benchmark results are experimental and dataset-specific. They should not be interpreted as a guarantee of performance on arbitrary repositories or production code.

---

## Security Design

ReviewX AI incorporates security-focused engineering practices:

- Uploaded code is analyzed without executing it
- ZIP extraction protections
- Path traversal and archive-bomb safeguards
- Secret redaction
- Prompt-injection delimiters
- Public live-LLM access guard
- API rate limiting
- HTTP security headers
- Environment-based secret configuration

**Never commit API keys, `.env` files, or private credentials to GitHub.**

---

## Run Locally

### Prerequisites

- Python 3.11+
- Node.js and npm
- Git
- Google Gemini API key (only for live AI analysis)

### 1. Clone the repository

```bash
git clone https://github.com/diddihemanth/ReviewX-AI.git
cd ReviewX-AI
```

### 2. Setup the backend

```bash
cd backend
python -m venv .venv
```

Activate the virtual environment on Windows:

```powershell
.venv\Scripts\Activate.ps1
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Configure your environment variables using the project's environment example file.

Add your Gemini API key locally if you want to use live AI analysis. Do not commit it.

Start the backend:

```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8081
```

Backend API:

http://127.0.0.1:8081

API Documentation:

http://127.0.0.1:8081/docs

### 3. Setup the frontend

Open another terminal:

```bash
cd frontend
npm install
npm run dev
```

Frontend:

http://localhost:5173

Ensure the frontend API base URL points to your local backend before starting Vite.

---

##  Testing

Backend tests:

```bash
cd backend
pytest
```

Frontend production build:

```bash
cd frontend
npm run build
```

---

##  Project Status

**Release v1.0 — Public Portfolio Deployment**

- Full-stack frontend and backend
- Static code analysis engine
- Gemini AI integration
- Repository intelligence
- Multi-agent review and verification
- Benchmarking and evaluation framework
- Deployment configuration
- Security hardening
- Portfolio showcase and documentation

---

##  Project Objective

The objective of ReviewX AI is to explore how deterministic static analysis and AI-powered reasoning can complement each other to improve automated software defect detection.

Rather than treating AI-generated findings as automatically correct, the platform incorporates verification and benchmarking to assess the reliability of its review process.

---

##  Author

**Hemanth Diddi**

B.Tech — Computer Science & Engineering (AI & ML)

GitHub: https://github.com/diddihemanth

LinkedIn: https://www.linkedin.com/in/hemanth-diddi-81797731a/

---

⭐ If you find this project interesting, consider starring the repository.

