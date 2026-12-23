# DataLensAI — Local Setup Guide

Everything runs on your machine. No paid APIs, no cloud subscriptions, no telemetry.

---

## Prerequisites

| Component | Minimum | Recommended |
|-----------|---------|-------------|
| RAM | 8 GB | 16 GB |
| Disk | 5 GB free | 15 GB free |
| OS | Ubuntu 20.04 / macOS 12 / Windows 10+ | Latest LTS |
| Python | 3.11+ | 3.12 |
| Node.js | 18+ | 20 LTS |
| MongoDB | 6.0+ Community | 7.0 Community |

No GPU required. CPU inference via Ollama works well with AVX2+ instruction sets (any modern Intel/AMD processor).

---

## 1. Install MongoDB Community Edition

### Ubuntu/Debian
```bash
# Import the public key
curl -fsSL https://www.mongodb.org/static/pgp/server-7.0.asc | \
  sudo gpg -o /usr/share/keyrings/mongodb-server-7.0.gpg --dearmor

# Add repo (Ubuntu 22.04 example — adjust for your release)
echo "deb [ signed-by=/usr/share/keyrings/mongodb-server-7.0.gpg ] \
  https://repo.mongodb.org/apt/ubuntu jammy/mongodb-org/7.0 multiverse" | \
  sudo tee /etc/apt/sources.list.d/mongodb-org-7.0.list

sudo apt update && sudo apt install -y mongodb-org
sudo systemctl start mongod
sudo systemctl enable mongod
```

### macOS
```bash
brew tap mongodb/brew
brew install mongodb-community@7.0
brew services start mongodb-community@7.0
```

### Windows
Download the MSI installer from https://www.mongodb.com/try/download/community and install as a service.

### Verify
```bash
mongosh --eval "db.runCommand({ ping: 1 })"
```

---

## 2. Install Ollama

### Linux
```bash
curl -fsSL https://ollama.com/install.sh | sh
```

### macOS
```bash
brew install ollama
```

### Windows
Download from https://ollama.com/download/windows

### Start the Ollama server
```bash
ollama serve
# (runs on http://localhost:11434 by default)
```

### Pull the base models and build `datalens-sql`

The app uses a custom model, `datalens-sql` (built on `qwen2.5:7b` with SQL-tuned parameters), plus `nomic-embed-text` for document search and the learned-answers example bank.

```bash
ollama pull qwen2.5:7b          # ~4.7 GB, needs ~8 GB free RAM at runtime
ollama pull nomic-embed-text    # ~270 MB

cd backend/ollama
chmod +x setup.sh
./setup.sh                      # creates the datalens-sql model from Modelfile
```

### Verify
```bash
ollama list                     # should show datalens-sql and nomic-embed-text
```

---

## 3. Set up the backend

```bash
cd backend

# Create and activate virtual environment
python -m venv venv
source venv/bin/activate   # Linux/macOS
# venv\Scripts\activate    # Windows

# Install dependencies
pip install -r requirements.txt

# Create your .env from the example
cp .env.example .env
```

### Configure `.env`

Edit `.env` with your values:

```env
# MongoDB
MONGODB_URL=mongodb://localhost:27017
DB_NAME=datalensai

# Data (per-user DuckDB files and uploads)
DATA_DIR=./data

# Session cookie (max age in seconds, default 7 days)
SESSION_COOKIE_NAME=session_id
SESSION_MAX_AGE=604800

# Server
HOST=0.0.0.0
PORT=8000
CORS_ORIGINS=http://localhost:5173

# Ollama
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=datalens-sql

# SMTP, required for sign-up OTP codes and password-reset emails
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_EMAIL=your_email@gmail.com
SMTP_PASSWORD=your_app_password

# Frontend base URL, used to build password-reset links
FRONTEND_URL=http://localhost:5173
```

**Render free tier:** outbound SMTP is blocked. Set `BREVO_API_KEY` (Brevo HTTPS API) and make `SMTP_EMAIL` a verified sender in Brevo.

**Gmail App Password:** enable 2-Step Verification on the Google account, open https://myaccount.google.com/apppasswords, create an app password for "Mail", and paste the 16 characters (no spaces) into `SMTP_PASSWORD`. Without SMTP, sign-up and password reset cannot deliver their emails (failures are only logged on the server).

### Start the backend
```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

On startup the backend connects to MongoDB, creates its indexes, and starts the background job that purges guest accounts inactive for 7+ days. No admin account or invitation code is needed.

---

## 4. Set up the frontend

```bash
cd frontend

# Install dependencies
npm install

# Start dev server
npm run dev
```

Open http://localhost:5173

The frontend needs no `.env`: it calls relative `/api/...` URLs, and the Vite dev server proxies `/api` to `http://localhost:8000` (see `frontend/vite.config.js`).

### For production build
```bash
npm run build
# Serve frontend/dist/ and reverse-proxy /api to the backend on the same origin
```

In production, serve the site over HTTPS and set `secure=True` on the session cookie in `backend/app/routes/auth.py`.

---

## 5. First use

1. Open http://localhost:5173. You start as a **guest** with your own isolated workspace.
2. Upload a file from the **Datasets** panel: CSV / XLSX / XLS (max 50 MB) for analytics, or PDF for document questions.
3. Ask questions in plain English. Answers come with a chart, a data table and **Export CSV**.
4. Click **Correct** under a good answer to teach the model. Review or remove these under **Settings → Learned answers**.
5. To keep your data, click **Sign Up**: enter name, email and a password, then the 6-digit code emailed to you. Your guest data moves to the new account.

**Password rules:** 8–16 characters with at least one uppercase letter, lowercase letter, number and special character. A reset password must differ from your last 3 passwords.

**Rate limits (per IP):** login 5/min; register and upgrade 5 per 10 min; verify-OTP 10 per 10 min; resend-OTP 3 per 10 min; forgot-password 3 per 15 min; reset-password 5 per 15 min. Exceeding them returns HTTP 429.

---

## How it works (offline)

```
User question (natural language)
    │
    ▼
┌─────────────┐     ┌──────────────┐
│ Ollama LLM  │────▶│ DuckDB SQL   │
│ (local CPU) │     │ (validated)  │
└─────────────┘     └──────┬───────┘
                           │
                    ┌──────▼───────┐
                    │   DuckDB     │  ← All computation happens here
                    │  (per-user)  │
                    └──────┬───────┘
                           │
                    ┌──────▼───────┐
                    │ Ollama LLM   │  ← Summarises DuckDB results
                    │ (formatting) │
                    └──────┬───────┘
                           │
                    ┌──────▼───────┐
                    │   Response   │  ← Answer + chart + data table
                    └──────────────┘
```

- The LLM **only** translates questions to SQL and summarises results
- **All calculations are done by DuckDB** — the LLM never computes numbers
- If Ollama is down, a pattern-matching fallback generates basic SQL for common queries (count, average, sum, min/max, show rows)
- Answers you mark **Correct** are stored and the most similar ones are added to the SQL prompt as examples
- MongoDB stores users, sessions, OTP codes, password-reset tokens, and dataset metadata
- Each user gets an isolated DuckDB database and upload directory

---

## Using a different model

`datalens-sql` (on `qwen2.5:7b`) is the default and what the accuracy evals in `backend/scripts/` were run against. On low-RAM machines you can point `OLLAMA_MODEL` at any pulled Ollama model instead, e.g. `qwen2.5-coder:1.5b` (~2 GB RAM, less accurate):

```
OLLAMA_MODEL=qwen2.5-coder:1.5b
```

Restart the backend after changing `.env`.

### Remote Ollama (hosted backend, models on your own machine)

Tailscale Funnel gives the machine a stable public HTTPS URL. Funnel does not check callers, so Caddy sits in between and requires a token:

`backend → https://<machine>.<tailnet>.ts.net → Caddy 127.0.0.1:11435 → Ollama 127.0.0.1:11434`

Never point Funnel at port 11434 directly: anyone could then use or delete your models.

```bash
# Caddy, with the token in a root-only file
sudo apt install caddy
echo "OLLAMA_PROXY_TOKEN=$(openssl rand -hex 32)" | sudo install -m 600 /dev/stdin /etc/caddy/ollama-proxy.env
sudo cp backend/ollama/Caddyfile /etc/caddy/Caddyfile
sudo mkdir -p /etc/systemd/system/caddy.service.d
printf '[Service]\nEnvironmentFile=/etc/caddy/ollama-proxy.env\n' | sudo tee /etc/systemd/system/caddy.service.d/ollama-proxy.conf
sudo systemctl daemon-reload
sudo systemctl enable caddy
sudo systemctl restart caddy     # use restart, not reload, after config changes

# Tailscale (https://tailscale.com/download/linux), then publish Caddy
sudo tailscale up --hostname=<neutral-name>
sudo tailscale funnel --bg 11435
```

In the Tailscale admin console, disable key expiry for the machine, or the link stops after 180 days. Then set these on the backend host:

```env
OLLAMA_BASE_URL=https://<machine>.<tailnet>.ts.net
OLLAMA_API_KEY=<the token>
```

The machine must be on, awake and online; otherwise the offline SQL generator answers. To close public access, run `sudo tailscale funnel reset`.

---

## PDF documents

PDFs are read in the background, one at a time, so a long scan never blocks other requests. The Datasets panel shows when a document is ready.

- Headings, paragraphs and tables are split into passages that stay within one page. A PDF that is mostly a table can also be queried with SQL.
- Pages without text are read with OCR on the backend. `tesserocr` includes Tesseract, and `backend/tessdata/` holds the English data, so the host needs no system packages. Handwriting is unreliable.
- If Ollama is offline during the upload, keyword search still works. The missing embeddings are added after the next document question that reaches the model.
- A restart ends unfinished PDFs. They are marked as failed and must be uploaded again.

---

## Sharing one Ollama between projects

`datalens-sql` is `qwen2.5:7b` with other parameters, so Ollama keeps one copy in memory for both, as long as both use the same context size. With `nomic-embed-text` that is about 5 GB of VRAM in total. In your other projects:

- Use `qwen2.5:7b` or `datalens-sql`, and `nomic-embed-text`.
- Leave `num_ctx` unset or set it to 4096. Any other value makes Ollama reload the model on every switch between projects.

Set host-wide limits with `sudo systemctl edit ollama`, then `sudo systemctl restart ollama`:

```ini
[Service]
Environment="OLLAMA_NUM_PARALLEL=1"
Environment="OLLAMA_MAX_LOADED_MODELS=2"
Environment="OLLAMA_CONTEXT_LENGTH=4096"
Environment="OLLAMA_KEEP_ALIVE=5m"
Environment="OLLAMA_MAX_QUEUE=64"
```

Models leave VRAM after 5 idle minutes. DataLens AI sends one call at a time (`OLLAMA_MAX_CONCURRENCY`), and further calls wait in its own queue.

---

## Running tests

```bash
cd backend
pip install pytest pytest-asyncio mongomock-motor
python -m pytest tests/ -v
```

API tests use the fixtures in `tests/conftest.py`: `mongomock_motor` (in-memory MongoDB, no server needed), a seeded test user, and an automatic reset of the rate-limit counters between tests. Some query-engine tests call Ollama, so keep `ollama serve` running for the full suite.

---

## Troubleshooting

**"Connection refused" on queries**: Make sure Ollama is running (`ollama serve`). The app still works without it using the fallback SQL generator, but with limited query understanding.

**Slow first query**: Ollama loads the model into RAM on the first request. Subsequent queries are much faster.

**"No datasets uploaded"**: Upload a CSV, XLSX or PDF file first. The file is parsed and loaded into your personal DuckDB database.

**No OTP / reset email arrives**: Check `SMTP_EMAIL` and `SMTP_PASSWORD` in `backend/.env` (must be a Gmail App Password) and look for SMTP errors in the backend console.

**"Too many attempts. Please try again in N seconds."**: An auth rate limit was hit. Wait, or restart the backend in development (counters are in memory).

**MongoDB connection error**: Verify MongoDB is running: `mongosh --eval "db.runCommand({ ping: 1 })"`.

**Out of memory**: Switch to a smaller model in `.env` or close other applications. The 1.5B model uses ~2 GB RAM at runtime.
