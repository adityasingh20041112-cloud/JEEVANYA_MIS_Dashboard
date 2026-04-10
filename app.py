import os, json, uuid
from flask import Flask, render_template, request, jsonify, session, Response
from werkzeug.utils import secure_filename
from dotenv import load_dotenv
import pandas as pd

load_dotenv()
from utils.analytics import process_csv, get_full_analytics, filter_df, build_groq_context

app = Flask(__name__)
app.secret_key = os.getenv('FLASK_SECRET_KEY', 'dev-secret-change-in-prod')
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 32 * 1024 * 1024
os.makedirs('uploads', exist_ok=True)

DATA_STORE = {}

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/upload', methods=['POST'])
def upload():
    if 'files' not in request.files:
        return jsonify({'error': 'No files provided'}), 400
    files = request.files.getlist('files')
    if not files or all(f.filename == '' for f in files):
        return jsonify({'error': 'No files selected'}), 400

    dfs, filenames, errors = [], [], []
    for f in files:
        if not f.filename.lower().endswith('.csv'):
            errors.append(f'{f.filename}: not a CSV'); continue
        fname = secure_filename(f.filename)
        fpath = os.path.join(app.config['UPLOAD_FOLDER'], fname)
        f.save(fpath)
        try:
            df = process_csv(fpath)
            dfs.append(df)
            filenames.append(fname)
        except Exception as e:
            errors.append(f'{fname}: {str(e)}')

    if not dfs:
        return jsonify({'error': 'No valid CSV files. ' + ' | '.join(errors)}), 400

    combined = pd.concat(dfs, ignore_index=True)
    sid = str(uuid.uuid4())
    DATA_STORE[sid] = combined
    session['sid'] = sid
    analytics = get_full_analytics(combined)
    return jsonify({'success': True, 'files': filenames,
                    'total_rows': len(combined), 'analytics': analytics, 'warnings': errors})

@app.route('/filter', methods=['POST'])
def filter_data():
    sid = session.get('sid')
    if not sid or sid not in DATA_STORE:
        return jsonify({'error': 'No data loaded. Please upload a CSV first.'}), 400
    df = DATA_STORE[sid]
    body = request.get_json() or {}
    filtered = filter_df(df,
        dates=body.get('dates') or None, diseases=body.get('diseases') or None,
        agents=body.get('agents') or None, sources=body.get('sources') or None)
    if len(filtered) == 0:
        return jsonify({'error': 'No data matches selected filters'}), 400
    return jsonify({'success': True, 'analytics': get_full_analytics(filtered)})

@app.route('/insights', methods=['POST'])
def get_insights():
    sid = session.get('sid')
    if not sid or sid not in DATA_STORE:
        return jsonify({'error': 'No data loaded'}), 400
    api_key = os.getenv('GROQ_API_KEY')
    if not api_key:
        return jsonify({'error': 'GROQ_API_KEY not set in .env file'}), 400

    body = request.get_json() or {}
    question = body.get('question', '').strip()
    analytics = body.get('analytics') or get_full_analytics(DATA_STORE[sid])

    # Build rich context with ALL data
    kpi   = analytics.get('kpis', {})
    dis   = analytics.get('disease', [])
    agt   = analytics.get('agents', [])
    src   = analytics.get('sources', [])
    daily = analytics.get('daily', [])
    fun   = analytics.get('funnel', [])

    # Full detailed context — every number Groq needs
    context = f"""
=== JEEVANYA AYURVEDA CRM DATA — COMPLETE ANALYSIS ===
Date range: {analytics.get('dates', [])}
Total leads: {kpi.get('total_leads', 0)}
Total days: {kpi.get('total_days', 0)}
Avg leads/day: {kpi.get('avg_daily_leads', 0)}

=== OVERALL KPIs ===
Connect Rate: {kpi.get('connect_rate', 0)}% ({kpi.get('connected', 0)} leads connected)
Conversion Rate: {kpi.get('conv_rate', 0)}% ({kpi.get('converted', 0)} leads converted)
Untouched Rate: {kpi.get('untouched_rate', 0)}% ({kpi.get('untouched', 0)} leads never reached)
Follow-up Rate: {kpi.get('followup_rate', 0)}% ({kpi.get('followup', 0)} leads)
Not Interested: {kpi.get('not_int_rate', 0)}% ({kpi.get('not_interested', 0)} leads)
Hot Pipeline: {kpi.get('hot_pipeline', 0)} leads (callbacks + awaiting payment)
Payment Pending: {kpi.get('waiting_payment', 0)} leads (close today!)
Callbacks Scheduled: {kpi.get('callbacks', 0)} leads
Duplicates Detected: {kpi.get('duplicates', 0)} leads

=== CONVERSION FUNNEL ===
""" + "\n".join([f"  {s['stage']}: {s['count']} leads ({s['pct']}%)" for s in fun]) + f"""

=== DISEASE-WISE PERFORMANCE ===
""" + "\n".join([f"  {d['Disease_Clean']}: Total={d['total']}, Conv={d['conv_pct']}%, Connect={d['connect_pct']}%, FollowUp={d['followup_pct']}%, Converted={d['converted']}" for d in dis]) + f"""

=== SOURCE PERFORMANCE ===
""" + "\n".join([f"  {s['Source']}: Total={s['total']}, Conv={s['conv_pct']}%, Connect={s['connect_pct']}%, Converted={s['converted']}" for s in src]) + f"""

=== EVERY AGENT PERFORMANCE (ALL AGENTS) ===
""" + "\n".join([f"  {a['Agent Name']}: Total={a['total']}, Connected={a['connected']} ({a['connect_pct']}%), Converted={a['converted']} ({a['conv_pct']}%), FollowUp={a['followup']} ({a['followup_pct']}%)" for a in agt]) + f"""

=== DAILY TREND ===
""" + "\n".join([f"  {d['Date']}: Total={d['total']}, Connect={d['connect_pct']}%, Conv={d['conv_pct']}%, Untouched={d['untouched_pct']}%" for d in daily]) + f"""

=== KEY FACTS ===
Best disease by conversion: {max(dis, key=lambda x: x['conv_pct'], default={}).get('Disease_Clean','N/A')} ({max(dis, key=lambda x: x['conv_pct'], default={}).get('conv_pct',0)}% conv)
Best agent by conversion: {max(agt, key=lambda x: x['conv_pct'], default={}).get('Agent Name','N/A')} ({max(agt, key=lambda x: x['conv_pct'], default={}).get('conv_pct',0)}% conv, {max(agt, key=lambda x: x['conv_pct'], default={}).get('total',0)} leads)
Worst agent (0% conv, high leads): {next((a['Agent Name'] for a in sorted(agt, key=lambda x: x['total'], reverse=True) if a['conv_pct']==0), 'N/A')}
Agents with 0% conversion: {', '.join([a['Agent Name'] for a in agt if a['conv_pct']==0])}
Lowest connect day: {min(daily, key=lambda x: x['connect_pct'], default={}).get('Date','N/A')} ({min(daily, key=lambda x: x['connect_pct'], default={}).get('connect_pct',0)}% connect)
"""

    try:
        from groq import Groq
        client = Groq(api_key=api_key)

        sys_prompt = """You are an expert MIS (Management Information Systems) analyst for Jeevanya Ayurveda.
You have been given COMPLETE and ACCURATE CRM data. Use ONLY this data to answer questions.
NEVER make up numbers. ALWAYS refer to the exact figures provided.
Start every response with exactly: "Hi Aditya,"
Then a blank line, then your answer.
Be specific, use actual names and numbers from the data.
Format: bullet points, concise, max 300 words."""

        user_msg = f"""Here is the complete CRM data:

{context}

User question: {question if question else 'Give a complete performance summary. Who is the best agent? Which disease converts best? What needs immediate action?'}

Answer using ONLY the numbers above. Be specific with agent names, percentages, and counts."""

        resp = client.chat.completions.create(
            model='llama-3.3-70b-versatile',
            messages=[
                {'role': 'system', 'content': sys_prompt},
                {'role': 'user',   'content': user_msg}
            ],
            max_tokens=600, temperature=0.1
        )
        return jsonify({'success': True, 'insights': resp.choices[0].message.content})
    except Exception as e:
        return jsonify({'error': f'AI error: {str(e)}'}), 500

@app.route('/export', methods=['POST'])
def export_summary():
    sid = session.get('sid')
    if not sid or sid not in DATA_STORE:
        return jsonify({'error': 'No data loaded'}), 400
    body = request.get_json() or {}
    df = DATA_STORE[sid]
    filtered = filter_df(df,
        dates=body.get('dates') or None, diseases=body.get('diseases') or None,
        agents=body.get('agents') or None, sources=body.get('sources') or None)
    from utils.analytics import get_disease_breakdown
    summary = pd.DataFrame(get_disease_breakdown(filtered))
    return Response(summary.to_csv(index=False), mimetype='text/csv',
        headers={'Content-Disposition': 'attachment; filename=crm_summary.csv'})

@app.route('/health')
def health():
    return jsonify({'status': 'ok'})

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=False)
