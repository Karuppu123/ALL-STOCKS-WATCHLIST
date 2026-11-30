import csv
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import urllib3
import requests
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, Response

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

app = FastAPI()

NSE_CACHE = []

def fetch_nse_stocks_from_github() -> list:
    """Fetches the official NSE equity master list hosted on GitHub."""
    global NSE_CACHE
    if NSE_CACHE:
        return NSE_CACHE

    github_urls = [
        "https://githubusercontent.com",
        "https://githubusercontent.com",
        "https://githubusercontent.com"
    ]

    headers = {"User-Agent": "Mozilla/5.0"}

    for url in github_urls:
        try:
            res = requests.get(url, headers=headers, timeout=10, verify=False)
            if res.status_code == 200 and "SYMBOL" in res.text:
                reader = csv.DictReader(res.text.splitlines())
                watchlist = []
                seen = set()

                for row in reader:
                    symbol = row.get("SYMBOL", "").strip()
                    series = row.get(" SERIES", row.get("SERIES", "")).strip()
                    name = row.get("NAME OF COMPANY", "").strip()

                    if symbol and series in ("EQ", "BE") and symbol not in seen:
                        seen.add(symbol)
                        watchlist.append({"symbol": symbol, "name": name})

                if watchlist:
                    NSE_CACHE = watchlist
                    return watchlist
        except Exception:
            continue

    return []

def fetch_single_quote(symbol: str):
    """Fetches live NSE price directly from Yahoo Chart API without heavy yfinance."""
    url = f"https://yahoo.com{symbol}.NS?interval=1d&range=2d"
    headers = {"User-Agent": "Mozilla/5.0"}
    try:
        res = requests.get(url, headers=headers, timeout=5)
        if res.status_code == 200:
            data = res.json()
            meta = data["chart"]["result"][0]["meta"]
            ltp = round(float(meta["regularMarketPrice"]), 2)
            prev = round(float(meta.get("chartPreviousClose", ltp)), 2)
            chg = round(((ltp - prev) / prev) * 100, 2) if prev else 0.0
            return symbol, {"ltp": ltp, "chg": chg}
    except Exception:
        pass
    return symbol, None

@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return Response(status_code=204)

@app.get("/", response_class=HTMLResponse)
def serve_home():
    """Safely locates and serves index.html on Vercel and local environments."""
    base_dir = Path(__file__).resolve().parent
    html_file = base_dir / "index.html"
    if not html_file.exists():
        html_file = Path.cwd() / "api" / "index.html"
    return html_file.read_text(encoding="utf-8")

@app.get("/api/watchlist")
def get_watchlist():
    return fetch_nse_stocks_from_github()[:3000]

@app.get("/api/quotes")
def get_batch_quotes(symbols: str):
    """Fetches live NSE prices concurrently in parallel threads."""
    raw_list = [s.strip().upper() for s in symbols.split(",") if s.strip()][:100]
    if not raw_list:
        return {}

    result = {}
    with ThreadPoolExecutor(max_workers=20) as executor:
        for sym, quote in executor.map(fetch_single_quote, raw_list):
            if quote:
                result[sym] = quote

    return result
