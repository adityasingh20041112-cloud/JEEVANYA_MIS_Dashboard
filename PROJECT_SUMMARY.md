# JEEVANYA AYURVEDA — CRM DASHBOARD PROJECT SUMMARY
## (Read this first when starting a new chat)

---

## WHAT THIS PROJECT IS
A Flask web app that:
1. Accepts CSV uploads (CRM disposition-wise exports from portal)
2. Auto-processes all disease/disposition mappings
3. Shows a full analytics dashboard with 8 KPIs + 6 charts + agent table
4. Generates AI insights via Groq (llama3-70b)
5. Has 4 slicers: Date, Disease, Source, Agent
6. Deployable to Railway (PaaS hosting)

---

## FILE STRUCTURE
```
jeevanya_crm/
├── app.py                  ← Flask app, all routes
├── Procfile                ← Railway deployment command
├── railway.json            ← Railway config
├── requirements.txt        ← pip dependencies
├── .env.example            ← env template (copy to .env, fill keys)
├── .gitignore
├── utils/
│   ├── __init__.py
│   └── analytics.py        ← ALL data processing logic
├── templates/
│   └── index.html          ← Full frontend (vanilla JS + Chart.js)
└── uploads/                ← temp CSV storage (gitignored)
```

---

## KEY LOGIC — DISEASE MAPPING
CSV disease tags → clean display names:
- Liver / Liver Disease / Liver_WA → **Liver**
- Sexual Wellness / Wellness → **Sexual Wellness**
- Skin Issues / Skin_Issues → **Skin**
- Others / General Ayurvedic Consultation / Gollblader / General consultation → **Others**
- blank disease field → **No Disease / WA** (WhatsApp untagged leads)
- Mixed → **Mixed**

---

## KEY LOGIC — DISPOSITION CATEGORIES
**Connected** (agent spoke to patient):
NO QUERY, Not Interested, Call Back, Closed, Report Required, Price Issue,
Payment Confimed, Waiting For Payment, Not Eligible, Fake Call, Existing PT,
Language Barrier, Positive, Voice Issues, DOCTOR APPOINTMENT

**NOT Connected** (never reached):
HANG UP, Busy, Invalid Number, Ringing, SWITCH OFF, INCOMING OFF, No Disposition

**Converted**: Payment Confimed + Closed + Waiting For Payment
**Follow-up**: Call Back + Report Required + Price Issue + Waiting For Payment
**Hot Pipeline**: Call Back + Waiting For Payment + Report Required + Positive + DOCTOR APPOINTMENT

---

## API ROUTES
- GET  /           → Main dashboard page
- POST /upload     → Upload 1+ CSV files, returns full analytics JSON
- POST /filter     → Filter by {dates, diseases, agents, sources}, returns analytics JSON
- POST /insights   → Send analytics to Groq, returns AI insight text
- GET  /health     → Health check for Railway

---

## ENV VARIABLES NEEDED
```
GROQ_API_KEY=gsk_xxxxx          ← from console.groq.com (free)
FLASK_SECRET_KEY=random_string  ← any random string
```

---

## KPIs ON DASHBOARD (8 cards)
1. Total Leads
2. Connect Rate % = Connected / Total × 100
3. Conversion Rate % = Converted / Total × 100
4. Untouched Leads % = (No Disposition + Ringing) / Total × 100  ← NEW critical metric
5. Hot Pipeline count = Call Back + Waiting Payment + Report Required
6. Follow-up Rate %
7. Not Interested Rate %
8. Payment Pending count ← leads about to convert TODAY

---

## CHARTS (6 total)
1. Grouped bar: Total leads vs Connected by disease
2. Dual-axis line: Daily lead volume + Connect% trend
3. Horizontal bar: Conversion rate % by disease (color coded green/amber/red)
4. Doughnut: All dispositions breakdown with counts
5. Horizontal bar: Connect % by disease (color coded)
6. Grouped bar: Source comparison (FB vs WA) — leads + conv% + connect%

---

## DATA FINDINGS FROM EDA (across 2,755 leads, 10 days, Mar-Apr 2026)
- Connect rate: 38.9% (target should be 50%+)
- Conversion rate: 2.1% overall, Liver is best at 6.5%
- 41.5% leads WASTED (never called or still ringing) ← biggest issue
- WhatsApp converts 3× LESS than Facebook (0.9% vs 2.5%)
- 10-Mar anomaly: connect% crashed to 29.3% (48% untouched that day)
- Best agent: Abhishek — 8.4% conv, 62% connect
- Preeti: 258 leads, 0 conversions — needs coaching
- 15 payments pending at time of last export

---

## DEPLOYMENT TO RAILWAY
1. Push to GitHub
2. Go to railway.app → New Project → Deploy from GitHub repo
3. Add env variables: GROQ_API_KEY and FLASK_SECRET_KEY
4. Railway auto-detects Python, installs requirements.txt, starts gunicorn
5. Get public URL, share with senior

---

## LOCAL SETUP (new machine)
```cmd
pip install flask pandas groq python-dotenv gunicorn werkzeug numpy
copy .env.example .env
# edit .env with your keys
python app.py
# open http://localhost:5000
```

---

## THINGS TO IMPROVE LATER (if needed)
- Add date range picker instead of individual date tags
- Export filtered data as PDF report
- Add week-over-week comparison
- Store multiple CSV sessions with names
- Add login/auth for production use
