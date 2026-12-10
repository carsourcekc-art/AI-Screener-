"""Local web portal. Starts one manual run and serves completed weekly workbooks."""
import argparse
from datetime import datetime, timezone
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
from threading import Lock, Thread
from urllib.parse import parse_qs, urlsplit

from screener import CENTRAL, run

STYLE = """
*{box-sizing:border-box} body{margin:0;background:#f5f6f8;color:#141414;font:16px system-ui,sans-serif}
main{max-width:760px;margin:0 auto;padding:30px 18px} h1{margin:10px 0 20px;color:#111;font-size:2rem}
h2{font-size:1.2rem;margin-top:0} a{color:#174779} a:focus,button:focus,input:focus{outline:3px solid #183b65;outline-offset:3px}
.card{display:block;background:white;border:1px solid #c7cdd5;border-radius:10px;padding:18px;margin:12px 0}
.card p{margin:8px 0 0} .nav a{display:block;color:#141414;font-weight:650;font-size:1.2rem;text-decoration:none}
.nav a:hover{text-decoration:underline} .nav span{display:block;font-size:1rem;font-weight:400;margin-top:5px}
label{display:block;margin-bottom:6px} input,button{font:inherit;padding:9px;border:1px solid #596978;border-radius:5px}
button{background:#183b65;color:white;cursor:pointer;margin:6px 0} progress{width:100%;height:18px}
small{color:#393f46} .list li{margin:9px 0} .back{display:inline-block;margin-bottom:8px}
"""


def timestamp(value):
    try:
        return datetime.fromisoformat(value).astimezone(CENTRAL).strftime("%b %d, %Y %I:%M %p CT")
    except (ValueError, TypeError):
        return value or ""


class RunState:
    def __init__(self, folder):
        self.folder = folder
        self.folder.mkdir(parents=True, exist_ok=True)
        self.path = folder / "portal_runs.json"
        self.lock = Lock()
        self.history = json.loads(self.path.read_text()) if self.path.exists() else []
        for receipt in self.history:
            if receipt["status"] == "Running":
                receipt.update(status="Interrupted", stage="Server stopped")
        if self.path.exists():
            self.save()

    def save(self):
        pending = self.path.with_suffix(".tmp")
        pending.write_text(json.dumps(self.history, ensure_ascii=False))
        pending.replace(self.path)

    def snapshot(self):
        with self.lock:
            return [dict(record) for record in self.history]

    def start(self, limit):
        with self.lock:
            if self.history and self.history[0]["status"] == "Running":
                return False
            started = datetime.now(timezone.utc)
            receipt = dict(started=started.isoformat(), status="Running", stage="Starting",
                           done=0, total=0, limit=limit)
            self.history.insert(0, receipt)
            self.save()

        def update(stage, done, total):
            with self.lock:
                receipt.update(stage=stage, done=done, total=total)
                self.save()

        def task():
            try:
                result = run(self.folder, update, limit=limit, started=started)
            except Exception as exc:
                result = dict(status="Failed", stage=str(exc)[:300])
            with self.lock:
                receipt.update(result)
                self.save()

        Thread(target=task, daemon=True).start()
        return True


def page(title, body, *, refresh=False, home=False):
    back = "" if home else '<a class="back" href="/">Home</a>'
    auto = '<meta http-equiv="refresh" content="5">' if refresh else ""
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width, initial-scale=1">{auto}'
            f'<title>{escape(title)}</title><style>{STYLE}</style></head>'
            f'<body><main>{back}<h1>{escape(title)}</h1>{body}</main></body></html>')


def run_page(history):
    active = bool(history and history[0]["status"] == "Running")
    body = ""
    if active:
        current = history[0]
        body += f'<section class="card"><h2>Current run</h2><p>{escape(current["stage"])}</p>'
        if current["total"]:
            body += f'<progress value="{current["done"]}" max="{current["total"]}"></progress>'
            body += f'<p>{current["done"]} of {current["total"]}</p>'
        body += '</section>'
    else:
        body += ('<form class="card" method="post" action="/runs"><label for="limit">'
                 'Ticker limit for a test (optional)</label><input id="limit" name="limit" type="number" '
                 'min="1" step="1" inputmode="numeric"><div><button type="submit">Start run</button></div></form>')
    body += '<h2>Run history</h2>'
    if not history:
        body += '<p>No runs yet.</p>'
    for row in history[:30]:
        body += f'<section class="card"><strong>{escape(timestamp(row["started"]))}</strong>'
        body += f'<p>{escape(row["status"])}</p>'
        if row["status"] in {"Failed", "Interrupted"}:
            body += f'<small>{escape(row["stage"])}</small>'
        body += '</section>'
    return page("Screener Runs", body, refresh=active)


def results_page(history):
    completed = [row for row in history if "file" in row]
    body = "" if completed else '<p>No completed runs yet.</p>'
    if completed:
        body = '<p><a href="/market">Market Summary</a></p>'
    displayed = set()
    for row in completed:
        first = row["file"] not in displayed
        displayed.add(row["file"])
        body += (f'<section class="card"><h2>{escape(row["trading_date"])} · {escape(row["status"])}</h2>'
                 f'<p>{escape(timestamp(row["started"]))} · {row["stocks"]:,} stocks · '
                 f'{row["news"]:,} headlines in the weekly workbook</p>')
        if row["news_errors"]:
            body += f'<p>{row["news_errors"]} news requests failed.</p>'
        if first:
            body += f'<p><a href="/download/{escape(row["file"], quote=True)}">Download weekly Excel</a></p>'
        body += '</section>'
    return page("Recent Results", body)


def market_page(history):
    latest = next((entry for entry in history if entry.get("market")), {})
    body = '<p>No market summary yet.</p>'
    if latest:
        body = f'<p>{escape(latest["trading_date"])} · {escape(timestamp(latest["started"]))}</p>'
        groups = {}
        for section, item, change, details, url in latest["market"]:
            label = escape(item)
            if url and urlsplit(url).hostname == "www.tradingview.com" and urlsplit(url).scheme == "https":
                label = f'<a href="{escape(url, quote=True)}">{label}</a>'
            text = f'{label} · {change:+.2f}%' if change is not None else label
            groups.setdefault(section, []).append(f'<li>{text}</li>')
        body += "".join(f'<section class="card"><h2>{escape(key)}</h2><ul class="list">{"".join(items)}</ul></section>'
                        for key, items in groups.items())
    return page("Market Summary", body)


class Handler(BaseHTTPRequestHandler):
    def respond(self, content, status=200, mime="text/html; charset=utf-8", filename=None):
        data = content.encode("utf-8") if isinstance(content, str) else content
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = urlsplit(self.path).path
        history = self.server.state.snapshot()
        if path == "/":
            self.respond(page("TradingView Screener",
                '<nav class="nav"><a class="card" href="/runs">Screener Runs<span>Start a run or check progress and history.</span></a>'
                '<a class="card" href="/results">Recent Results<span>See completed runs and download the weekly Excel file.</span></a></nav>',
                home=True))
        elif path == "/runs":
            self.respond(run_page(history))
        elif path == "/results":
            self.respond(results_page(history))
        elif path == "/market":
            self.respond(market_page(history))
        elif re.fullmatch(r"/download/TradingView_Week_\d{4}_\d{2}_\d{2}\.xlsx", path):
            file = self.server.state.folder / path.rsplit("/", 1)[-1]
            if file.is_file() and any(row.get("file") == file.name for row in history):
                self.respond(file.read_bytes(), mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             filename=file.name)
            else:
                self.respond(page("File unavailable", ""), 404)
        else:
            self.respond(page("Page unavailable", ""), 404)

    def do_POST(self):
        if self.path != "/runs":
            self.respond(page("Page unavailable", ""), 404)
            return
        host = self.headers.get("Host", "")
        origin = self.headers.get("Origin")
        if host not in {f"localhost:{self.server.server_port}", f"127.0.0.1:{self.server.server_port}"} or (
                origin and origin != f"http://{host}"):
            self.respond(page("Request rejected", ""), 403)
            return
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 1 <= size <= 256:
                raise ValueError
            raw = parse_qs(self.rfile.read(size).decode(), keep_blank_values=True).get("limit", [""])[0]
            limit = int(raw) if raw else None
            if limit is not None and limit < 1:
                raise ValueError
        except ValueError:
            self.respond(page("Enter a positive ticker limit", ""), 400)
            return
        self.server.state.start(limit)
        self.send_response(303)
        self.send_header("Location", "/runs")
        self.end_headers()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--output", type=Path, default=Path("weekly_results"))
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        server.state = RunState(args.output)
        print(f"http://127.0.0.1:{server.server_port}", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
