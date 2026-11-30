import os
import csv
import requests
import yfinance as yf
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel

load_dotenv()

app = FastAPI()

NSE_CACHE = []

def fetch_all_nse_symbols() -> list:
    """Fetches active NSE equity symbols directly from NSE or verified mirrors."""
    global NSE_CACHE
    if NSE_CACHE:
        return NSE_CACHE

    # 1. Try NSE's official NIFTY 500 / Total Market JSON API with session cookies
    try:
        session = requests.Session()
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
            "Accept": "*/*",
            "Accept-Language": "en-US,en;q=0.9",
            "Referer": "https://nseindia.com"
        }
        session.get("https://nseindia.com", headers=headers, timeout=8)
        # Fetch NIFTY TOTAL MARKET (750+ top liquid NSE stocks)
        res = session.get(
            "https://nseindia.com/api/equity-stockIndices?index=NIFTY%20TOTAL%20MARKET",
            headers=headers,
            timeout=10
        )
        if res.status_code == 200:
            data = res.json().get("data", [])
            watchlist = [
                {"symbol": item["symbol"]}
                for item in data
                if item.get("symbol") and "NIFTY" not in item["symbol"]
            ]
            if watchlist:
                print(f"SUCCESS: Loaded {len(watchlist)} stocks directly from NSE API")
                NSE_CACHE = watchlist
                return watchlist
    except Exception as e:
        print(f"NSE JSON API failed: {e}")

    # 2. Fallback: NSE Official EQUITY_L.csv Archive
    try:
        csv_headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Referer": "https://nseindia.com/"
        }
        res = requests.get(
            "https://nseindia.com",
            headers=csv_headers,
            timeout=10
        )
        if res.status_code == 200 and "SYMBOL" in res.text:
            reader = csv.DictReader(res.text.splitlines())
            watchlist = []
            for row in reader:
                sym = row.get("SYMBOL", "").strip()
                series = row.get(" SERIES", row.get("SERIES", "")).strip()
                if sym and series in ("EQ", "BE"):
                    watchlist.append({"symbol": sym})
            if watchlist:
                print(f"SUCCESS: Loaded {len(watchlist)} stocks from NSE EQUITY_L.csv")
                NSE_CACHE = watchlist
                return watchlist
    except Exception as e:
        print(f"NSE CSV Archive failed: {e}")

    print("WARNING: All NSE sources failed. Returning empty list.")
    return []

@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    """Prevents 404 Not Found logs for favicon.ico."""
    return Response(status_code=204)

@app.get("/", response_class=HTMLResponse)
def serve_home():
    """Serves index.html on both VS Code local server and Vercel."""
    html_path = os.path.join(os.path.dirname(__file__), "index.html")
    with open(html_path, "r", encoding="utf-8") as f:
        return f.read()

@app.get("/api/watchlist")
def get_watchlist():
    """Loads live NSE stock symbols."""
    return fetch_all_nse_symbols()[:3000]

@app.get("/api/quotes")
def get_batch_quotes(symbols: str):
    """Fetches live NSE prices in parallel batches of up to 500 stocks."""
    raw_list = [s.strip().upper() for s in symbols.split(",") if s.strip()][:500]
    if not raw_list:
        return {}

    nse_tickers = [f"{s}.NS" for s in raw_list]
    df = yf.download(nse_tickers, period="2d", interval="1m", progress=False, threads=True)
    result = {}

    if df.empty:
        return result

    closes = df["Close"]
    for s in raw_list:
        ticker = f"{s}.NS"
        try:
            series = closes[ticker].dropna() if len(nse_tickers) > 1 else closes.dropna()
            if not series.empty:
                ltp = round(float(series.iloc[-1]), 2)
                prev = round(float(series.iloc[0]), 2)
                chg = round(((ltp - prev) / prev) * 100, 2) if prev else 0.0
                result[s] = {"ltp": ltp, "chg": chg}
        except Exception:
            pass

    return result

class StockItemReq(BaseModel):
    symbol: str
    note: str = ""

@app.post("/api/watchlist/save")
def save_stock_or_note(req: StockItemReq):
    return {"status": "Live NSE mode active"}

@app.post("/api/watchlist/delete")
def delete_stock(req: StockItemReq):
    return {"status": "Live NSE mode active"}
