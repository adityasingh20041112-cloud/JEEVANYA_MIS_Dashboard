import urllib.request
import urllib.error
import io
import re
import pandas as pd

def parse_sheet_url(url: str):
    m = re.search(r'/spreadsheets/d/([a-zA-Z0-9_-]+)', url)
    if not m:
        raise ValueError("Not a valid Google Sheets URL")
    sheet_id = m.group(1)
    gm = re.search(r'[#&?]gid=(\d+)', url)
    gid = gm.group(1) if gm else '0'
    return sheet_id, gid

def build_csv_url(sheet_id: str, gid: str) -> str:
    return f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=csv&gid={gid}"

def fetch_sheet_as_df(url: str) -> pd.DataFrame:
    """
    Fetch a public Google Sheet as a DataFrame.
    Data starts at row A3 (A1=title, A2=header, A3=first data row).
    """
    try:
        sheet_id, gid = parse_sheet_url(url)
    except ValueError as e:
        raise RuntimeError(str(e))

    csv_url = build_csv_url(sheet_id, gid)

    try:
        req = urllib.request.Request(
            csv_url,
            headers={
                'User-Agent': 'Mozilla/5.0 (compatible; MIS-Dashboard/1.0)',
                'Accept': 'text/csv,text/plain,*/*',
            }
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            if resp.status == 200:
                content = resp.read().decode('utf-8-sig')
                # A1 = title row (skip), A2 = header row, A3+ = data
                # skiprows=1 skips title row, row index 0 of remaining becomes header (A2)
                df = pd.read_csv(
                    io.StringIO(content),
                    skiprows=1,          # skip A1 (title row)
                    on_bad_lines='skip',
                    dtype=str
                )
                df = df.iloc[:, :11]    # keep first 11 columns
                if len(df) == 0:
                    raise RuntimeError("Sheet appears empty after skipping title row")
                return df
            else:
                raise RuntimeError(f"HTTP {resp.status}")
    except urllib.error.HTTPError as e:
        if e.code == 403:
            raise RuntimeError(
                "Sheet is private (403). Please share: Click Share → 'Anyone with the link' → Viewer."
            )
        elif e.code == 404:
            raise RuntimeError("Sheet not found (404). Check the URL.")
        else:
            raise RuntimeError(f"HTTP error {e.code}: {e.reason}")
    except urllib.error.URLError as e:
        raise RuntimeError(f"Network error: {str(e.reason)}")
    except Exception as e:
        raise RuntimeError(f"Failed to fetch sheet: {str(e)}")

def get_sheet_metadata(url: str) -> dict:
    sheet_id, gid = parse_sheet_url(url)
    return {
        'sheet_id': sheet_id,
        'gid': gid,
        'csv_url': build_csv_url(sheet_id, gid),
        'original_url': url,
    }
