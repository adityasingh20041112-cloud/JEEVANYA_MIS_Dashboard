import pandas as pd
import numpy as np

DISEASE_MAP = {
    'Liver':              ['Liver', 'Liver Disease', 'Liver_WA'],
    'Kidney':             ['Kidney'],
    'Sexual Wellness':    ['Sexual Wellness', 'Wellness'],
    'Skin':               ['Skin Issues', 'Skin_Issues'],
    'Others':             ['Others', 'General Ayurvedic Consultation', 'Gollblader', 'General consultation'],
    'Joint Pain':         ['Joint Pain'],
    'Diabetes Issues':    ['Diabetes Issues'],
    'Gut Disease':        ['Gut Disease'],
    'Heart Disease':      ['Heart Disease'],
    'Respiratory Issues': ['Respiratory Issues'],
    'Mixed':              ['Mixed'],
    'Direct Query':       ['', 'Direct Query'],
}

CONNECTED = ['NO QUERY','Not Interested','Call Back','Closed','Report Required',
             'Price Issue','Payment Confimed','Waiting For Payment','Not Eligible',
             'Fake Call','Existing PT','Language Barrier','Positive','Voice Issues','DOCTOR APPOINTMENT']
CONVERTED    = ['Payment Confimed','Closed','Waiting For Payment']
FOLLOWUP     = ['Call Back','Report Required','Price Issue','Waiting For Payment']
HOT_PIPELINE = ['Call Back','Waiting For Payment','Report Required','Positive','DOCTOR APPOINTMENT']
NOT_REACHED  = ['Ringing','SWITCH OFF','INCOMING OFF','HANG UP','Busy','Invalid Number','No Disposition']

def map_disease(d):
    d = str(d).strip()
    for clean, variants in DISEASE_MAP.items():
        if d in variants:
            return clean
    return 'Others'

def process_csv(filepath):
    try:
        df = pd.read_csv(filepath, on_bad_lines='skip', dtype=str,
                         usecols=lambda c: True)
        # Keep only first 11 columns
        df = df.iloc[:, :11]
    except Exception:
        df = pd.read_csv(filepath, on_bad_lines='skip', dtype=str)

    df.columns = [str(c).strip() for c in df.columns[:11]]

    # Ensure required columns exist
    expected = ['Date','Lead ID','Source','Disease','Agent Name',
                'Full Name','Mobile','Email','City','State','Latest Disposition']
    if len(df.columns) == 11:
        df.columns = expected

    df['Latest Disposition'] = df['Latest Disposition'].fillna('No Disposition').str.strip()
    df['Disease']    = df['Disease'].fillna('').str.strip()
    df['Date']       = df['Date'].fillna('').str.strip()
    df['Agent Name'] = df['Agent Name'].fillna('Unassigned').str.strip()
    df['Source']     = df['Source'].fillna('Unknown').str.strip()

    df = df[df['Date'] != ''].copy()

    df['Disease_Clean']  = df['Disease'].apply(map_disease)
    df['is_connected']   = df['Latest Disposition'].isin(CONNECTED)
    df['is_converted']   = df['Latest Disposition'].isin(CONVERTED)
    df['is_followup']    = df['Latest Disposition'].isin(FOLLOWUP)
    df['is_hot']         = df['Latest Disposition'].isin(HOT_PIPELINE)
    df['is_untouched']   = df['Latest Disposition'].isin(['No Disposition','Ringing'])
    df['is_not_reached'] = df['Latest Disposition'].isin(NOT_REACHED)
    return df

def get_kpis(df):
    total = len(df)
    if total == 0: return {}
    connected   = int(df['is_connected'].sum())
    converted   = int(df['is_converted'].sum())
    followup    = int(df['is_followup'].sum())
    hot         = int(df['is_hot'].sum())
    untouched   = int(df['is_untouched'].sum())
    not_reached = int(df['is_not_reached'].sum())
    not_int     = int((df['Latest Disposition']=='Not Interested').sum())
    waiting_pay = int((df['Latest Disposition']=='Waiting For Payment').sum())
    callbacks   = int((df['Latest Disposition']=='Call Back').sum())
    duplicates  = int((df['Latest Disposition']=='DUPLICATE').sum())
    return {
        'total_leads': total, 'connected': connected, 'converted': converted,
        'followup': followup, 'hot_pipeline': hot, 'untouched': untouched,
        'not_reached': not_reached, 'not_interested': not_int,
        'waiting_payment': waiting_pay, 'callbacks': callbacks, 'duplicates': duplicates,
        'total_days': df['Date'].nunique(),
        'avg_daily_leads': round(total/max(df['Date'].nunique(),1),1),
        'connect_rate':     round(connected/total*100,1),
        'conv_rate':        round(converted/total*100,1),
        'followup_rate':    round(followup/total*100,1),
        'untouched_rate':   round(untouched/total*100,1),
        'not_int_rate':     round(not_int/total*100,1),
        'not_reached_rate': round(not_reached/total*100,1),
    }

def get_disease_breakdown(df):
    grp = df.groupby('Disease_Clean').agg(
        total=('is_connected','count'), connected=('is_connected','sum'),
        converted=('is_converted','sum'), followup=('is_followup','sum')
    ).reset_index()
    grp['connect_pct']  = (grp['connected']/grp['total']*100).round(1)
    grp['conv_pct']     = (grp['converted']/grp['total']*100).round(1)
    grp['followup_pct'] = (grp['followup'] /grp['total']*100).round(1)
    return grp.sort_values('total',ascending=False).to_dict('records')

def get_daily_trend(df):
    grp = df.groupby('Date').agg(
        total=('is_connected','count'), connected=('is_connected','sum'),
        converted=('is_converted','sum'), untouched=('is_untouched','sum'),
        ringing=('Latest Disposition', lambda x:(x=='Ringing').sum()),
    ).reset_index()
    grp['connect_pct']   = (grp['connected']/grp['total']*100).round(1)
    grp['untouched_pct'] = (grp['untouched']/grp['total']*100).round(1)
    grp['conv_pct']      = (grp['converted']/grp['total']*100).round(1)
    # Sort chronologically (DD-MM-YYYY format)
    def parse_date_safe(s):
        try:
            from datetime import datetime
            for fmt in ['%d-%m-%Y','%d/%m/%Y','%Y-%m-%d','%m/%d/%Y']:
                try: return datetime.strptime(str(s).strip(), fmt)
                except: pass
        except: pass
        return s
    grp['_sort_key'] = grp['Date'].apply(parse_date_safe)
    grp = grp.sort_values('_sort_key').drop(columns=['_sort_key'])
    return grp.to_dict('records')

def get_disposition_breakdown(df):
    grp = df['Latest Disposition'].value_counts().reset_index()
    grp.columns = ['disposition','count']
    grp['pct'] = (grp['count']/len(df)*100).round(1)
    return grp.to_dict('records')

def get_source_breakdown(df):
    grp = df.groupby('Source').agg(
        total=('is_connected','count'), connected=('is_connected','sum'),
        converted=('is_converted','sum')
    ).reset_index()
    grp['connect_pct'] = (grp['connected']/grp['total']*100).round(1)
    grp['conv_pct']    = (grp['converted']/grp['total']*100).round(1)
    return grp.sort_values('total',ascending=False).to_dict('records')

def get_agent_performance(df):
    grp = df.groupby('Agent Name').agg(
        total=('is_connected','count'), connected=('is_connected','sum'),
        converted=('is_converted','sum'), followup=('is_followup','sum')
    ).reset_index()
    grp['connect_pct']  = (grp['connected']/grp['total']*100).round(1)
    grp['conv_pct']     = (grp['converted']/grp['total']*100).round(1)
    grp['followup_pct'] = (grp['followup'] /grp['total']*100).round(1)
    return grp[grp['total']>=5].sort_values('conv_pct',ascending=False).to_dict('records')

def get_conversion_funnel(df):
    total     = len(df)
    reached   = int((~df['Latest Disposition'].isin(['No Disposition','Ringing'])).sum())
    connected = int(df['is_connected'].sum())
    followup  = int(df['is_followup'].sum())
    converted = int(df['is_converted'].sum())
    return [
        {'stage':'Total Leads', 'count':total,     'pct':100.0},
        {'stage':'Reached',     'count':reached,   'pct':round(reached/total*100,1)},
        {'stage':'Connected',   'count':connected, 'pct':round(connected/total*100,1)},
        {'stage':'Follow-up',   'count':followup,  'pct':round(followup/total*100,1)},
        {'stage':'Converted',   'count':converted, 'pct':round(converted/total*100,1)},
    ]

def get_disease_source_split(df):
    """Disease breakdown by source — for stacked bar"""
    grp = df.groupby(['Disease_Clean','Source']).size().reset_index(name='count')
    return grp.to_dict('records')

def _sort_dates_chrono(dates):
    """Sort DD-MM-YYYY dates chronologically, not lexicographically."""
    from datetime import datetime
    def parse(s):
        for fmt in ['%d-%m-%Y','%d/%m/%Y','%Y-%m-%d','%m/%d/%Y']:
            try: return datetime.strptime(str(s).strip(), fmt)
            except: pass
        return s
    try:
        return sorted(dates, key=parse)
    except:
        return sorted(dates)

def get_full_analytics(df):
    return {
        'kpis':         get_kpis(df),
        'disease':      get_disease_breakdown(df),
        'daily':        get_daily_trend(df),
        'dispositions': get_disposition_breakdown(df),
        'sources':      get_source_breakdown(df),
        'agents':       get_agent_performance(df),
        'funnel':       get_conversion_funnel(df),
        'disease_source': get_disease_source_split(df),
        'dates':        _sort_dates_chrono(df['Date'].unique().tolist()),
        'disease_list': sorted(df['Disease_Clean'].unique().tolist()),
        'agent_list':   sorted(df['Agent Name'].unique().tolist()),
        'source_list':  sorted(df['Source'].unique().tolist()),
        'single_date':  df['Date'].nunique() == 1,
    }

def filter_df(df, dates=None, diseases=None, agents=None, sources=None):
    if dates:    df = df[df['Date'].isin(dates)]
    if diseases: df = df[df['Disease_Clean'].isin(diseases)]
    if agents:   df = df[df['Agent Name'].isin(agents)]
    if sources:  df = df[df['Source'].isin(sources)]
    return df.copy()

def build_groq_context(analytics):
    kpi   = analytics.get('kpis', {})
    dis   = analytics.get('disease', [])
    agt   = analytics.get('agents', [])
    src   = analytics.get('sources', [])
    daily = analytics.get('daily', [])
    fun   = analytics.get('funnel', [])
    best_dis  = max(dis, key=lambda x: x['conv_pct'],     default={})
    best_agt  = max(agt, key=lambda x: x['conv_pct'],     default={})
    worst_agt = min(agt, key=lambda x: x['conv_pct'],     default={})
    low_day   = min(daily, key=lambda x: x['connect_pct'], default={})
    lines = [
        "CRM DATA SUMMARY — Jeevanya Ayurveda", "",
        f"OVERALL: {kpi.get('total_leads',0)} leads | {kpi.get('connect_rate',0)}% connect | {kpi.get('conv_rate',0)}% conv | {kpi.get('untouched_rate',0)}% untouched | {kpi.get('avg_daily_leads',0)} avg/day",
        f"Pipeline: {kpi.get('hot_pipeline',0)} hot | {kpi.get('waiting_payment',0)} payment pending | {kpi.get('callbacks',0)} callbacks | {kpi.get('duplicates',0)} duplicates",
        "", "FUNNEL:",
    ] + [f"  {s['stage']}: {s['count']} ({s['pct']}%)" for s in fun] + [
        "", "DISEASE:",
    ] + [f"  {d['Disease_Clean']}: {d['total']} leads | {d['conv_pct']}% conv | {d['connect_pct']}% connect" for d in dis] + [
        "", "SOURCE:",
    ] + [f"  {s['Source']}: {s['total']} leads | {s['conv_pct']}% conv | {s['connect_pct']}% connect" for s in src] + [
        "", "AGENTS (top 10):",
    ] + [f"  {a['Agent Name']}: {a['total']} leads | {a['conv_pct']}% conv | {a['connect_pct']}% connect" for a in agt[:10]] + [
        "",
        f"BEST DISEASE: {best_dis.get('Disease_Clean','N/A')} — {best_dis.get('conv_pct',0)}% conv",
        f"BEST AGENT: {best_agt.get('Agent Name','N/A')} — {best_agt.get('conv_pct',0)}% conv",
        f"NEEDS COACHING: {worst_agt.get('Agent Name','N/A')} — {worst_agt.get('conv_pct',0)}% conv from {worst_agt.get('total',0)} leads",
        f"WORST DAY: {low_day.get('Date','N/A')} — {low_day.get('connect_pct',0)}% connect, {low_day.get('untouched_pct',0)}% untouched",
    ]
    return "\n".join(lines)
