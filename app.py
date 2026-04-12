import os, uuid, time, threading
from flask import Flask, render_template, request, jsonify, session, Response
from werkzeug.utils import secure_filename
from dotenv import load_dotenv
import pandas as pd

load_dotenv()
from utils.analytics import process_csv, get_full_analytics, filter_df, build_groq_context
from utils.gsheet import fetch_sheet_as_df, get_sheet_metadata, parse_sheet_url

app = Flask(__name__)
app.secret_key = os.getenv('FLASK_SECRET_KEY', 'dev-secret-change-in-prod')
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 32 * 1024 * 1024
os.makedirs('uploads', exist_ok=True)

DATA_STORE   = {}
SHEET_CONFIG = {}
SHEET_LOCK   = threading.Lock()
REFRESH_INTERVAL = 1800  # 30 minutes

def process_df(df: pd.DataFrame):
    from utils.analytics import (map_disease, CONNECTED, CONVERTED,
                                  FOLLOWUP, HOT_PIPELINE, NOT_REACHED)
    df = df.copy()
    df.columns = [str(c).strip() for c in df.columns]
    expected = ['Date','Lead ID','Source','Disease','Agent Name',
                'Full Name','Mobile','Email','City','State','Latest Disposition']
    if len(df.columns) == 11:
        df.columns = expected
    df['Latest Disposition'] = df['Latest Disposition'].fillna('No Disposition').str.strip()
    df['Disease']    = df['Disease'].fillna('').str.strip()
    df['Date']       = df['Date'].fillna('').str.strip()
    df['Agent Name'] = df['Agent Name'].fillna('Unassigned').str.strip() if 'Agent Name' in df.columns else 'Unassigned'
    df['Source']     = df['Source'].fillna('Unknown').str.strip() if 'Source' in df.columns else 'Unknown'
    df = df[df['Date'] != ''].copy()
    df['Disease_Clean']  = df['Disease'].apply(map_disease)
    df['is_connected']   = df['Latest Disposition'].isin(CONNECTED)
    df['is_converted']   = df['Latest Disposition'].isin(CONVERTED)
    df['is_followup']    = df['Latest Disposition'].isin(FOLLOWUP)
    df['is_hot']         = df['Latest Disposition'].isin(HOT_PIPELINE)
    df['is_untouched']   = df['Latest Disposition'].isin(['No Disposition','Ringing'])
    df['is_not_reached'] = df['Latest Disposition'].isin(NOT_REACHED)
    return df

def bg_refresh_worker():
    while True:
        time.sleep(REFRESH_INTERVAL)
        with SHEET_LOCK:
            sids = list(SHEET_CONFIG.keys())
        for sid in sids:
            try:
                cfg = SHEET_CONFIG.get(sid)
                if not cfg: continue
                sheet_url = cfg.get('original_url') or os.getenv('GSHEET_URL', '')
                if not sheet_url: continue
                df_raw = fetch_sheet_as_df(sheet_url)
                df = process_df(df_raw)
                with SHEET_LOCK:
                    DATA_STORE[sid] = df
                    SHEET_CONFIG[sid]['last_fetched'] = time.time()
                    SHEET_CONFIG[sid]['row_count'] = len(df)
            except Exception:
                pass

_bg = threading.Thread(target=bg_refresh_worker, daemon=True)
_bg.start()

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
            dfs.append(df); filenames.append(fname)
        except Exception as e:
            errors.append(f'{fname}: {str(e)}')
    if not dfs:
        return jsonify({'error': 'No valid CSV files. ' + ' | '.join(errors)}), 400
    combined = pd.concat(dfs, ignore_index=True)
    sid = str(uuid.uuid4())
    DATA_STORE[sid] = combined
    SHEET_CONFIG.pop(sid, None)
    session['sid'] = sid
    session['source_type'] = 'csv'
    return jsonify({'success': True, 'files': filenames,
                    'total_rows': len(combined),
                    'analytics': get_full_analytics(combined),
                    'warnings': errors})

@app.route('/connect_sheet', methods=['POST'])
def connect_sheet():
    url = os.getenv('GSHEET_URL', '').strip()
    if not url:
        return jsonify({'error': 'Live data source not configured. Set GSHEET_URL in .env file.'}), 400
    try:
        df_raw = fetch_sheet_as_df(url)
    except RuntimeError as e:
        return jsonify({'error': str(e)}), 400
    try:
        df = process_df(df_raw)
    except Exception as e:
        return jsonify({'error': f'Data processing error: {str(e)}'}), 400
    if len(df) == 0:
        return jsonify({'error': 'Sheet has no valid data rows.'}), 400
    meta = get_sheet_metadata(url)
    sid  = str(uuid.uuid4())
    with SHEET_LOCK:
        DATA_STORE[sid]   = df
        SHEET_CONFIG[sid] = {**meta, 'last_fetched': time.time(), 'row_count': len(df)}
    session['sid'] = sid
    session['source_type'] = 'sheet'
    return jsonify({'success': True, 'total_rows': len(df),
                    'analytics': get_full_analytics(df),
                    'last_fetched': time.time(),
                    'sheet_id': meta['sheet_id']})

@app.route('/sheet_status', methods=['GET'])
def sheet_status():
    sid = session.get('sid')
    if not sid or sid not in SHEET_CONFIG:
        return jsonify({'live': False})
    cfg = SHEET_CONFIG.get(sid, {})
    df  = DATA_STORE.get(sid)
    return jsonify({'live': True,
                    'last_fetched': cfg.get('last_fetched', 0),
                    'row_count': len(df) if df is not None else 0,
                    'next_refresh': max(0, int(REFRESH_INTERVAL - (time.time() - cfg.get('last_fetched', 0))))})

@app.route('/refresh_sheet', methods=['POST'])
def refresh_sheet():
    sid = session.get('sid')
    if not sid or sid not in SHEET_CONFIG:
        return jsonify({'error': 'No sheet connected'}), 400
    cfg = SHEET_CONFIG[sid]
    try:
        sheet_url = cfg.get('original_url') or os.getenv('GSHEET_URL', '')
        if not sheet_url:
            return jsonify({'error': 'No sheet URL configured'}), 400
        df_raw = fetch_sheet_as_df(sheet_url)
        df     = process_df(df_raw)
        with SHEET_LOCK:
            DATA_STORE[sid] = df
            SHEET_CONFIG[sid]['last_fetched'] = time.time()
            SHEET_CONFIG[sid]['row_count'] = len(df)
        return jsonify({'success': True, 'total_rows': len(df),
                        'analytics': get_full_analytics(df),
                        'last_fetched': time.time()})
    except RuntimeError as e:
        return jsonify({'error': str(e)}), 400

@app.route('/filter', methods=['POST'])
def filter_data():
    sid = session.get('sid')
    if not sid or sid not in DATA_STORE:
        return jsonify({'error': 'No data loaded.'}), 400
    df   = DATA_STORE[sid]
    body = request.get_json() or {}
    filtered = filter_df(df,
        dates=body.get('dates') or None, diseases=body.get('diseases') or None,
        agents=body.get('agents') or None, sources=body.get('sources') or None)
    if len(filtered) == 0:
        return jsonify({'error': 'No data matches selected filters'}), 400
    return jsonify({'success': True, 'analytics': get_full_analytics(filtered)})

@app.route('/insights', methods=['POST'])
def get_insights():
    api_key = os.getenv('GROQ_API_KEY')
    if not api_key:
        return jsonify({'error': 'GROQ_API_KEY not set in .env file'}), 400

    body         = request.get_json() or {}
    question     = body.get('question', '').strip()
    chat_history = body.get('history', [])
    source_label = body.get('source_label', 'CRM Data')  # 'Live Dashboard' or 'CSV Upload'

    # Use analytics from request body (frontend always sends it)
    # Fall back to session data only if body analytics missing
    analytics = body.get('analytics')
    if not analytics:
        sid = session.get('sid')
        if not sid or sid not in DATA_STORE:
            return jsonify({'error': 'No data loaded — please connect a data source first'}), 400
        analytics = get_full_analytics(DATA_STORE[sid])

    kpi   = analytics.get('kpis', {})
    dis   = analytics.get('disease', [])
    agt   = analytics.get('agents', [])
    src   = analytics.get('sources', [])
    daily = analytics.get('daily', [])
    fun   = analytics.get('funnel', [])

    best_dis  = max(dis, key=lambda x: x['conv_pct'], default={})
    best_agt  = max(agt, key=lambda x: x['conv_pct'], default={})
    zero_agts = [a for a in agt if a['conv_pct'] == 0]
    low_day   = min(daily, key=lambda x: x['connect_pct'], default={})

    data_context = f"""=== JEEVANYA AYURVEDA LIVE CRM DATA ===
Period: {analytics.get('dates',[None])[0]} to {analytics.get('dates',[None])[-1] if analytics.get('dates') else 'N/A'}
Total leads: {kpi.get('total_leads',0):,} | Days: {kpi.get('total_days',0)} | Avg/day: {kpi.get('avg_daily_leads',0)}

KPIs: Connect={kpi.get('connect_rate',0)}% ({kpi.get('connected',0):,}) | Conv={kpi.get('conv_rate',0)}% ({kpi.get('converted',0):,}) | Untouched={kpi.get('untouched_rate',0)}% ({kpi.get('untouched',0):,}) | Hot={kpi.get('hot_pipeline',0)} | PaymentPending={kpi.get('waiting_payment',0)} | Callbacks={kpi.get('callbacks',0)} | Duplicates={kpi.get('duplicates',0)} | NotInterested={kpi.get('not_interested',0)} ({kpi.get('not_int_rate',0)}%)

FUNNEL: """ + " → ".join([f"{s['stage']}:{s['count']}({s['pct']}%)" for s in fun]) + """

DISEASE: """ + " | ".join([f"{d['Disease_Clean']}:{d['total']}leads,{d['conv_pct']}%conv,{d['connect_pct']}%conn,{d['converted']}converted" for d in dis]) + """

SOURCE: """ + " | ".join([f"{s['Source']}:{s['total']}leads,{s['conv_pct']}%conv,{s['connect_pct']}%conn" for s in src]) + """

AGENTS: """ + " | ".join([f"{a['Agent Name']}:{a['total']}leads,{a['conv_pct']}%conv,{a['connect_pct']}%conn,{a['converted']}converted,{a['followup']}followup" for a in agt]) + f"""

BEST: disease={best_dis.get('Disease_Clean','N/A')}({best_dis.get('conv_pct',0)}%conv) | agent={best_agt.get('Agent Name','N/A')}({best_agt.get('conv_pct',0)}%conv,{best_agt.get('total',0)}leads)
ZERO-CONV AGENTS: {', '.join([a['Agent Name'] for a in zero_agts]) or 'None'}
WORST DAY: {low_day.get('Date','N/A')} ({low_day.get('connect_pct',0)}% connect)"""

    sys_prompt = f"""You are Aditya's personal MIS analyst at Jeevanya Ayurveda. You have full access to the {source_label} data below.

RULES:
1. ALWAYS start your first reply (and only first) with "Hi Aditya," — never repeat it in follow-ups
2. Use ONLY exact numbers from the data — never guess or hallucinate
3. Speak like a sharp, friendly colleague — conversational, direct, actionable
4. Be specific: name agents, diseases, percentages, counts
5. Keep responses focused — max 200 words
6. Build on previous conversation — reference earlier points when relevant
7. If data doesn't answer the question, say so honestly
8. End with one concrete next action when relevant

DATA SOURCE: {source_label}
{data_context}"""

    messages = [{'role': 'system', 'content': sys_prompt}]
    for turn in chat_history[-8:]:
        if turn.get('role') in ('user', 'assistant') and turn.get('content'):
            messages.append({'role': turn['role'], 'content': turn['content']})

    user_msg = question if question else 'Give me the key performance highlights — best agent, best disease, and what needs attention right now.'
    messages.append({'role': 'user', 'content': user_msg})

    try:
        from groq import Groq
        client = Groq(api_key=api_key)
        resp = client.chat.completions.create(
            model='llama-3.3-70b-versatile',
            messages=messages,
            max_tokens=400,
            temperature=0.2
        )
        answer = resp.choices[0].message.content
        return jsonify({'success': True, 'insights': answer})
    except Exception as e:
        return jsonify({'error': f'AI error: {str(e)}'}), 500

@app.route('/export', methods=['POST'])
def export_summary():
    sid = session.get('sid')
    if not sid or sid not in DATA_STORE:
        return jsonify({'error': 'No data loaded'}), 400
    body     = request.get_json() or {}
    df       = DATA_STORE[sid]
    filtered = filter_df(df,
        dates=body.get('dates') or None, diseases=body.get('diseases') or None,
        agents=body.get('agents') or None, sources=body.get('sources') or None)
    from utils.analytics import get_disease_breakdown
    return Response(pd.DataFrame(get_disease_breakdown(filtered)).to_csv(index=False),
        mimetype='text/csv',
        headers={'Content-Disposition': 'attachment; filename=mis_summary.csv'})

@app.route('/health')
def health():
    return jsonify({'status': 'ok'})

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=False)
