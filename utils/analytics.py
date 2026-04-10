import pandas as pd
import numpy as np

DISEASE_MAP = {
    'Liver': ['Liver', 'Liver Disease', 'Liver_WA'],
    'Kidney': ['Kidney'],
    'Sexual Wellness': ['Sexual Wellness', 'Wellness'],
    'Skin': ['Skin Issues', 'Skin_Issues'],
    'Others': ['Others', 'General Ayurvedic Consultation', 'Gollblader', 'General consultation'],
    'Joint Pain': ['Joint Pain'],
    'Diabetes Issues': ['Diabetes Issues'],
    'Direct Query': ['Direct Query'],
    'Gut Disease': ['Gut Disease'],
    'Heart Disease': ['Heart Disease'],
    'Respiratory Issues': ['Respiratory Issues'],
    'Mixed': ['Mixed'],
    'No Disease / WA': [''],
}

CONNECTED = [
    'NO QUERY', 'Not Interested', 'Call Back', 'Closed', 'Report Required',
    'Price Issue', 'Payment Confimed', 'Waiting For Payment', 'Not Eligible',
    'Fake Call', 'Existing PT', 'Language Barrier', 'Positive', 'Voice Issues',
    'DOCTOR APPOINTMENT'
]
CONVERTED = ['Payment Confimed', 'Closed', 'Waiting For Payment']
FOLLOWUP  = ['Call Back', 'Report Required', 'Price Issue', 'Waiting For Payment']
HOT_PIPELINE = ['Call Back', 'Waiting For Payment', 'Report Required', 'Positive', 'DOCTOR APPOINTMENT']

def map_disease(d):
    d = str(d).strip()
    for clean, variants in DISEASE_MAP.items():
        if d in variants:
            return clean
    return 'Others'

def process_csv(filepath):
    df = pd.read_csv(filepath)
    df.columns = [c.strip() for c in df.columns]

    required = ['Date', 'Disease', 'Latest Disposition']
    for col in required:
        if col not in df.columns:
            raise ValueError(f"Missing column: {col}")

    df['Latest Disposition'] = df['Latest Disposition'].str.strip().fillna('No Disposition')
    df['Disease'] = df['Disease'].str.strip().fillna('')
    df['Date'] = df['Date'].str.strip()
    df['Agent Name'] = df['Agent Name'].str.strip().fillna('Unassigned') if 'Agent Name' in df.columns else 'Unassigned'
    df['Source'] = df['Source'].str.strip().fillna('Unknown') if 'Source' in df.columns else 'Unknown'

    df['Disease_Clean'] = df['Disease'].apply(map_disease)
    df['is_connected']  = df['Latest Disposition'].isin(CONNECTED)
    df['is_converted']  = df['Latest Disposition'].isin(CONVERTED)
    df['is_followup']   = df['Latest Disposition'].isin(FOLLOWUP)
    df['is_hot']        = df['Latest Disposition'].isin(HOT_PIPELINE)
    df['is_untouched']  = df['Latest Disposition'].isin(['No Disposition', 'Ringing'])

    return df

def get_kpis(df):
    total       = len(df)
    connected   = int(df['is_connected'].sum())
    converted   = int(df['is_converted'].sum())
    followup    = int(df['is_followup'].sum())
    hot         = int(df['is_hot'].sum())
    untouched   = int(df['is_untouched'].sum())
    not_int     = int((df['Latest Disposition'] == 'Not Interested').sum())
    waiting_pay = int((df['Latest Disposition'] == 'Waiting For Payment').sum())
    callbacks   = int((df['Latest Disposition'] == 'Call Back').sum())

    return {
        'total_leads':      total,
        'connected':        connected,
        'converted':        converted,
        'followup':         followup,
        'hot_pipeline':     hot,
        'untouched':        untouched,
        'not_interested':   not_int,
        'waiting_payment':  waiting_pay,
        'callbacks':        callbacks,
        'connect_rate':     round(connected / total * 100, 1) if total else 0,
        'conv_rate':        round(converted / total * 100, 1) if total else 0,
        'followup_rate':    round(followup  / total * 100, 1) if total else 0,
        'untouched_rate':   round(untouched / total * 100, 1) if total else 0,
        'not_int_rate':     round(not_int   / total * 100, 1) if total else 0,
    }

def get_disease_breakdown(df):
    grp = df.groupby('Disease_Clean').agg(
        total       =('is_connected', 'count'),
        connected   =('is_connected', 'sum'),
        converted   =('is_converted', 'sum'),
        followup    =('is_followup',  'sum'),
    ).reset_index()
    grp['connect_pct'] = (grp['connected'] / grp['total'] * 100).round(1)
    grp['conv_pct']    = (grp['converted'] / grp['total'] * 100).round(1)
    grp['followup_pct']= (grp['followup']  / grp['total'] * 100).round(1)
    return grp.sort_values('total', ascending=False).to_dict('records')

def get_daily_trend(df):
    grp = df.groupby('Date').agg(
        total       =('is_connected', 'count'),
        connected   =('is_connected', 'sum'),
        converted   =('is_converted', 'sum'),
        untouched   =('is_untouched', 'sum'),
    ).reset_index()
    grp['connect_pct']  = (grp['connected'] / grp['total'] * 100).round(1)
    grp['untouched_pct']= (grp['untouched'] / grp['total'] * 100).round(1)
    grp['conv_pct']     = (grp['converted'] / grp['total'] * 100).round(1)
    return grp.sort_values('Date').to_dict('records')

def get_disposition_breakdown(df):
    grp = df['Latest Disposition'].value_counts().reset_index()
    grp.columns = ['disposition', 'count']
    grp['pct'] = (grp['count'] / len(df) * 100).round(1)
    return grp.to_dict('records')

def get_source_breakdown(df):
    if 'Source' not in df.columns:
        return []
    grp = df.groupby('Source').agg(
        total     =('is_connected', 'count'),
        connected =('is_connected', 'sum'),
        converted =('is_converted', 'sum'),
    ).reset_index()
    grp['connect_pct'] = (grp['connected'] / grp['total'] * 100).round(1)
    grp['conv_pct']    = (grp['converted'] / grp['total'] * 100).round(1)
    return grp.sort_values('total', ascending=False).to_dict('records')

def get_agent_performance(df):
    if 'Agent Name' not in df.columns:
        return []
    grp = df.groupby('Agent Name').agg(
        total     =('is_connected', 'count'),
        connected =('is_connected', 'sum'),
        converted =('is_converted', 'sum'),
    ).reset_index()
    grp['connect_pct'] = (grp['connected'] / grp['total'] * 100).round(1)
    grp['conv_pct']    = (grp['converted'] / grp['total'] * 100).round(1)
    grp = grp[grp['total'] >= 5]
    return grp.sort_values('conv_pct', ascending=False).to_dict('records')

def get_full_analytics(df):
    return {
        'kpis':          get_kpis(df),
        'disease':       get_disease_breakdown(df),
        'daily':         get_daily_trend(df),
        'dispositions':  get_disposition_breakdown(df),
        'sources':       get_source_breakdown(df),
        'agents':        get_agent_performance(df),
        'dates':         sorted(df['Date'].unique().tolist()),
        'disease_list':  sorted(df['Disease_Clean'].unique().tolist()),
        'agent_list':    sorted(df['Agent Name'].unique().tolist()) if 'Agent Name' in df.columns else [],
        'source_list':   sorted(df['Source'].unique().tolist()) if 'Source' in df.columns else [],
    }

def filter_df(df, dates=None, diseases=None, agents=None, sources=None):
    if dates:
        df = df[df['Date'].isin(dates)]
    if diseases:
        df = df[df['Disease_Clean'].isin(diseases)]
    if agents:
        df = df[df['Agent Name'].isin(agents)]
    if sources:
        df = df[df['Source'].isin(sources)]
    return df

def build_groq_context(analytics):
    kpi = analytics['kpis']
    dis = analytics['disease']
    agt = analytics['agents']
    src = analytics['sources']
    daily = analytics['daily']

    best_disease = max(dis, key=lambda x: x['conv_pct']) if dis else {}
    worst_agent  = min(agt, key=lambda x: x['conv_pct']) if agt else {}
    best_agent   = max(agt, key=lambda x: x['conv_pct']) if agt else {}

    low_day = min(daily, key=lambda x: x['connect_pct']) if daily else {}

    context = f"""
CRM DATA SUMMARY — Jeevanya Ayurveda

OVERALL KPIs:
- Total Leads: {kpi['total_leads']}
- Connected: {kpi['connected']} ({kpi['connect_rate']}%)
- Converted: {kpi['converted']} ({kpi['conv_rate']}%)
- Untouched (never reached): {kpi['untouched']} ({kpi['untouched_rate']}%)
- Hot Pipeline: {kpi['hot_pipeline']} leads
- Waiting for Payment: {kpi['waiting_payment']} leads
- Call Back scheduled: {kpi['callbacks']} leads
- Not Interested: {kpi['not_interested']} ({kpi['not_int_rate']}%)

DISEASE PERFORMANCE:
{chr(10).join([f"- {d['Disease_Clean']}: {d['total']} leads, {d['conv_pct']}% conv, {d['connect_pct']}% connect, {d['followup_pct']}% follow-up" for d in dis])}

SOURCE PERFORMANCE:
{chr(10).join([f"- {s['Source']}: {s['total']} leads, {s['conv_pct']}% conv, {s['connect_pct']}% connect" for s in src])}

AGENT PERFORMANCE (top/bottom):
Best: {best_agent.get('Agent Name','N/A')} — {best_agent.get('conv_pct',0)}% conv, {best_agent.get('connect_pct',0)}% connect from {best_agent.get('total',0)} leads
Worst: {worst_agent.get('Agent Name','N/A')} — {worst_agent.get('conv_pct',0)}% conv from {worst_agent.get('total',0)} leads
{chr(10).join([f"- {a['Agent Name']}: {a['total']} leads, {a['conv_pct']}% conv, {a['connect_pct']}% connect" for a in agt[:8]])}

ANOMALY: Lowest connect day: {low_day.get('Date','N/A')} — {low_day.get('connect_pct',0)}% connect, {low_day.get('untouched_pct',0)}% untouched
"""
    return context.strip()
