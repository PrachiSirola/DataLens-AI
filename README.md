# DataLensAI

Ask questions about your spreadsheets and documents in plain English. DataLensAI turns the question into SQL with a local LLM (Ollama), runs it in DuckDB, and answers with a summary, a chart and the result table. Everything runs on your machine: no paid APIs, no cloud.

## Features

- **Chat with your data**: upload CSV / XLSX / XLS for SQL analytics, or PDF for document Q&A with page references, summaries and follow-up questions (hybrid full-text + embedding search). Scanned pages are read with OCR (English).
- **Accurate numbers**: the LLM only writes SQL and summarises; DuckDB does every calculation. Only read-only `SELECT` queries are executed.
- **Learns from you**: mark an answer **Correct** and the question/SQL pair is reused as a few-shot example for similar questions. Manage these under **Settings → Learned answers**.
- **Export**: download any result as CSV.
- **Guest-first**: every visitor gets an isolated guest workspace; signing up keeps the guest's data. Inactive guests are purged after 7 days.
- **Accounts**: email sign-up with OTP verification, login, logout confirmation, forgot/reset password via emailed single-use link.
- **Security**: bcrypt password hashing, password policy (8–16 chars with uppercase, lowercase, number and special character), no reuse of the last 3 passwords on reset, per-IP rate limiting on all auth endpoints, HTTP-only session cookies.
- **Light / dark theme**.

## Stack

| Layer | Tech |
|---|---|
| Frontend | React 19, Vite, Tailwind CSS 4, Recharts |
| Backend | FastAPI, Motor (MongoDB), DuckDB, pandas |
| AI | Ollama with the custom `datalens-sql` model (built on `qwen2.5:7b`) + `nomic-embed-text` embeddings |
| OCR | Tesseract through `tesserocr`, on the backend |
| Storage | MongoDB (users, sessions, dataset metadata), per-user DuckDB files, local uploads |

## Project layout

```
backend/
  app/
    routes/      auth, datasets, query, dashboard
    services/    query engine, DuckDB, file/document processing, auth, OTP, email, password reset, example bank
    middleware/  session auth, rate limiting
    models/      Pydantic request/response models
  ollama/        Modelfile + setup.sh for the datalens-sql model
  scripts/       accuracy evaluation scripts
  tests/         pytest suite
frontend/
  src/
    pages/       Dashboard, Settings, VerifyOTP, ResetPassword
    components/  ChatInterface, AuthModal, Layout, Sidebar, DatasetsPanel, charts, tables
    contexts/    AuthContext
```

## Quick start

See **[SETUP.md](SETUP.md)** for full instructions. In short:

```bash
# 1. MongoDB and Ollama running locally, then build the model
cd backend/ollama && ./setup.sh

# 2. Backend
cd backend
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # fill in SMTP_EMAIL / SMTP_PASSWORD
uvicorn app.main:app --reload --port 8000

# 3. Frontend
cd frontend
npm install
npm run dev                 # http://localhost:5173
```

## License

Private.
