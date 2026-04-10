import os, json, uuid
from flask import Flask, render_template, request, jsonify, session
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
            errors.append(f'{f.filename}: not a CSV')
            continue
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
    return jsonify({
        'success': True, 'files': filenames,
        'total_rows': len(combined), 'analytics': analytics,
        'warnings': errors
    })

@app.route('/filter', methods=['POST'])
def filter_data():
    sid = session.get('sid')
    if not sid or sid not in DATA_STORE:
        return jsonify({'error': 'No data loaded. Please upload a CSV first.'}), 400
    df = DATA_STORE[sid]
    body = request.get_json() or {}
    filtered = filter_df(
        df,
        dates=body.get('dates') or None,
        diseases=body.get('diseases') or None,
        agents=body.get('agents') or None,
        sources=body.get('sources') or None
    )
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
    analytics = body.get('analytics') or get_full_analytics(DATA_STORE[sid])
    question  = body.get('question', '').strip()
    context   = build_groq_context(analytics)
    try:
        from groq import Groq
        client = Groq(api_key=api_key)
        sys_prompt = """You are a senior CRM analytics expert for Jeevanya Ayurveda (ayurvedic healthcare).
Analyze CRM lead data and give sharp, actionable insights to management.
Be concise and direct. Use bullet points. Highlight what needs immediate action.
Format: 🔴 Critical Issues | 🟡 Watch Points | 🟢 What's Working | 💡 Recommendations
Keep response under 400 words."""
        user_msg = f"Analyze this CRM data:\n\n{context}"
        if question:
            user_msg += f"\n\nSpecific question: {question}"
        else:
            user_msg += "\n\nGive complete performance analysis with top 5 actionable recommendations."

        resp = client.chat.completions.create(
            model='llama-3.3-70b-versatile',
            messages=[{'role':'system','content':sys_prompt},{'role':'user','content':user_msg}],
            max_tokens=800, temperature=0.3
        )
        return jsonify({'success': True, 'insights': resp.choices[0].message.content})
    except Exception as e:
        return jsonify({'error': f'AI error: {str(e)}'}), 500

@app.route('/export', methods=['POST'])
def export_summary():
    """Export filtered summary as CSV"""
    sid = session.get('sid')
    if not sid or sid not in DATA_STORE:
        return jsonify({'error': 'No data loaded'}), 400
    body = request.get_json() or {}
    df = DATA_STORE[sid]
    filtered = filter_df(df,
        dates=body.get('dates') or None, diseases=body.get('diseases') or None,
        agents=body.get('agents') or None, sources=body.get('sources') or None)
    from io import StringIO
    out = StringIO()
    from utils.analytics import get_disease_breakdown, get_kpis
    dis = get_disease_breakdown(filtered)
    kpi = get_kpis(filtered)
    summary = pd.DataFrame(dis)
    csv_data = summary.to_csv(index=False)
    from flask import Response
    return Response(csv_data, mimetype='text/csv',
        headers={'Content-Disposition': 'attachment; filename=crm_summary.csv'})

@app.route('/health')
def health():
    return jsonify({'status': 'ok'})

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=False)
