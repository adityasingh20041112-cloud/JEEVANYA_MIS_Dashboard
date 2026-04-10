# Jeevanya Ayurveda — CRM Intelligence Dashboard

A self-contained CRM analytics dashboard for Jeevanya Ayurveda. Upload your disposition-wise CSV exports and get instant analytics, charts, and AI-powered insights.

---

## Quick Start (New Machine)

### 1. Install dependencies
```cmd
pip install flask pandas groq python-dotenv gunicorn werkzeug numpy
```

### 2. Setup environment
```cmd
copy .env.example .env
```
Edit `.env` and fill in:
```
GROQ_API_KEY=your_key_from_console.groq.com
FLASK_SECRET_KEY=any_random_string_here
```

### 3. Run locally
```cmd
python app.py
```
Open: http://localhost:5000

---

## How to Use

1. Export CSV from portal → Reports → Disposition-wise Report → Download CSV
2. Open the dashboard → drag & drop your CSV(s) into the sidebar
3. Dashboard auto-populates with all KPIs, charts, and analysis
4. Use the 4 slicers (Date / Disease / Source / Agent) to filter
5. Click "Generate Insights" for AI analysis via Groq

---

## Deploy to Railway

1. Push this folder to a GitHub repository
2. Go to [railway.app](https://railway.app) → New Project → Deploy from GitHub
3. Add environment variables in Railway dashboard:
   - `GROQ_API_KEY`
   - `FLASK_SECRET_KEY`
4. Railway auto-deploys. Get your public URL.

---

## Features

- ✅ Upload multiple CSVs at once (multi-date support)
- ✅ Auto disease normalization (Liver/Liver Disease/Liver_WA → Liver)
- ✅ 4 interactive slicers: Date, Disease, Source, Agent
- ✅ 8 KPI cards with trend indicators
- ✅ 6 responsive charts (bar, line, doughnut, horizontal bar)
- ✅ Agent performance table with color-coded conv%
- ✅ AI insights via Groq (llama3-70b) — ask any question
- ✅ No Google Sheets dependency — fully independent
- ✅ Railway-ready deployment

---

## Get Free Groq API Key

1. Go to https://console.groq.com
2. Sign up (free)
3. Create API Key
4. Paste in your `.env` file
