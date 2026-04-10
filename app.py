import os, json, uuid
from flask import Flask, render_template, request, jsonify, session
from werkzeug.utils import secure_filename
from dotenv import load_dotenv
import pandas as pd

load_dotenv()

from utils.analytics import (
    process_csv, get_full_analytics, filter_df, build_groq_context
)

app = Flask(__name__)
app.secret_key = os.getenv('FLASK_SECRET_KEY', 'dev-secret-change-in-prod')
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024
ALLOWED = {'csv'}

os.makedirs('uploads', exist_ok=True)

# In-memory store: session_id -> DataFrame
DATA_STORE = {}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED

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

    dfs = []
    filenames = []
    for f in files:
        if f and allowed_file(f.filename):
            fname = secure_filename(f.filename)
            fpath = os.path.join(app.config['UPLOAD_FOLDER'], fname)
            f.save(fpath)
            try:
                df = process_csv(fpath)
                dfs.append(df)
                filenames.append(fname)
            except Exception as e:
                return jsonify({'error': f'Error in {fname}: {str(e)}'}), 400
        else:
            return jsonify({'error': f'Invalid file type: {f.filename}'}), 400

    if not dfs:
        return jsonify({'error': 'No valid CSV files'}), 400

    combined = pd.concat(dfs, ignore_index=True)
    sid = str(uuid.uuid4())
    DATA_STORE[sid] = combined
    session['sid'] = sid

    analytics = get_full_analytics(combined)
    return jsonify({
        'success': True,
        'files': filenames,
        'total_rows': len(combined),
        'analytics': analytics
    })

@app.route('/filter', methods=['POST'])
def filter_data():
    sid = session.get('sid')
    if not sid or sid not in DATA_STORE:
        return jsonify({'error': 'No data loaded'}), 400

    df = DATA_STORE[sid]
    body = request.get_json()

    dates    = body.get('dates') or None
    diseases = body.get('diseases') or None
    agents   = body.get('agents') or None
    sources  = body.get('sources') or None

    filtered = filter_df(df, dates=dates, diseases=diseases, agents=agents, sources=sources)

    if len(filtered) == 0:
        return jsonify({'error': 'No data matches filters'}), 400

    analytics = get_full_analytics(filtered)
    return jsonify({'success': True, 'analytics': analytics})

@app.route('/insights', methods=['POST'])
def get_insights():
    sid = session.get('sid')
    if not sid or sid not in DATA_STORE:
        return jsonify({'error': 'No data loaded'}), 400

    api_key = os.getenv('GROQ_API_KEY')
    if not api_key:
        return jsonify({'error': 'GROQ_API_KEY not set in .env'}), 400

    body = request.get_json()
    analytics = body.get('analytics', {})
    user_question = body.get('question', '')

    df = DATA_STORE[sid]
    context = build_groq_context(analytics if analytics else get_full_analytics(df))

    try:
        from groq import Groq
        client = Groq(api_key=api_key)

        system_prompt = """You are a senior CRM analytics expert for Jeevanya Ayurveda, an ayurvedic healthcare company.
Your job is to analyze CRM lead data and give sharp, actionable insights to management.
Be concise, direct, and professional. Use bullet points. Highlight what needs immediate action.
Focus on: conversion opportunities, agent performance gaps, waste/inefficiency, and revenue impact.
Format as: 🔴 Critical Issues | 🟡 Watch Points | 🟢 What's Working | 💡 Recommendations"""

        user_msg = f"""Analyze this CRM data and provide insights:

{context}

{f'Specific question: {user_question}' if user_question else 'Give a complete performance analysis with actionable recommendations.'}"""

        response = client.chat.completions.create(
            model='llama3-70b-8192',
            messages=[
                {'role': 'system', 'content': system_prompt},
                {'role': 'user',   'content': user_msg}
            ],
            max_tokens=1000,
            temperature=0.3
        )
        insight_text = response.choices[0].message.content
        return jsonify({'success': True, 'insights': insight_text})

    except Exception as e:
        return jsonify({'error': f'Groq API error: {str(e)}'}), 500

@app.route('/health')
def health():
    return jsonify({'status': 'ok'})

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=False)
