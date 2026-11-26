"""Fixed sections for the workbook market report. No AI summaries or paid feeds."""
from html.parser import HTMLParser
from html import unescape
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

SECTOR_URL = "https://finviz.com/groups.ashx?g=sector&v=140"
FEEDS = [
    ("US News", "https://feeds.bbci.co.uk/news/world/us_and_canada/rss.xml"),
    ("Global News", "https://feeds.bbci.co.uk/news/world/rss.xml"),
]

class _Tables(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows, self.row, self.cell = [], None, None
    def handle_starttag(self, tag, attrs):
        if tag == "thead" and self.row is None: self.row = []
        elif tag == "tr": self.row = []
        elif tag in ("td", "th") and self.row is not None: self.cell = [tag, ""]
    def handle_data(self, data):
        if self.cell is not None: self.cell[1] += data
    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cell is not None:
            self.row.append((self.cell[0], " ".join(unescape(self.cell[1]).split())))
            self.cell = None
        elif tag in ("tr", "thead") and self.row is not None:
            if self.row: self.rows.append(self.row)
            self.row = None

def collect(client):
    now = datetime.now(timezone.utc).isoformat()
    rows, errors = [], []
    try:
        body, observed = client.get("Finviz", SECTOR_URL)
        parser = _Tables(); parser.feed(body)
        headers = None
        for row in parser.rows:
            aliases = {"performance (week)": "perf week", "performance (month)": "perf month",
                       "change": "change %"}
            labels = [aliases.get(v.lower(), v.lower()) for _, v in row]
            if all(key in labels for key in ("name", "perf week", "perf month", "change %")):
                headers = {v: i for i, v in enumerate(labels)}
                continue
            if not headers: continue
            values = [v for _, v in row]
            if len(values) <= max(headers.values()): continue
            name = values[headers["name"]]
            if not name or name.lower() in ("name", "sector"): continue
            for period, key in (("Daily", "change %"), ("Weekly", "perf week"), ("Monthly", "perf month")):
                idx = headers.get(key)
                if idx is not None and idx < len(values):
                    rows.append({"Category":"Sector Performance","Period":period,"Item":name,
                        "Value":values[idx],"Source":"Finviz Groups","URL":SECTOR_URL,
                        "Observed At":observed,"Status":"OK"})
        if not any(r["Category"] == "Sector Performance" for r in rows):
            errors.append({"source":"Finviz Groups","error":"Sector table format not recognized"})
            for p in ("Daily","Weekly","Monthly"):
                rows.append({"Category":"Sector Performance","Period":p,"Item":"All sectors",
                    "Value":None,"Source":"Finviz Groups","URL":SECTOR_URL,
                    "Observed At":observed,"Status":"FORMAT_UNRECOGNIZED"})
    except Exception as exc:
        errors.append({"source":"Finviz Groups","error":str(exc)[:180]})
        for p in ("Daily","Weekly","Monthly"):
            rows.append({"Category":"Sector Performance","Period":p,"Item":"All sectors",
                "Value":None,"Source":"Finviz Groups","URL":SECTOR_URL,"Observed At":now,"Status":"SOURCE_UNAVAILABLE"})
    for category, url in FEEDS:
        try:
            body, observed = client.get(category, url)
            root = ET.fromstring(body)
            if root.tag != "rss" or root.find("channel") is None:
                raise ValueError("RSS feed format not recognized")
            items = root.findall("./channel/item")
            count = 0
            for item in items[:10]:
                title = item.findtext("title")
                link = item.findtext("link")
                pub = item.findtext("pubDate")
                if title and link:
                    rows.append({"Category":category,"Period":"Latest","Item":title,
                        "Value":pub,"Source":"BBC News RSS","URL":link,
                        "Observed At":observed,"Status":"OK"})
                    count += 1
            if not count:
                rows.append({"Category":category,"Period":"Latest","Item":"No headlines returned",
                    "Value":None,"Source":"BBC News RSS","URL":url,
                    "Observed At":observed,"Status":"NO_ITEMS"})
        except Exception as exc:
            errors.append({"source":category,"error":str(exc)[:180]})
            rows.append({"Category":category,"Period":"Latest","Item":"News feed unavailable",
                "Value":None,"Source":"BBC News RSS","URL":url,
                "Observed At":now,"Status":"SOURCE_UNAVAILABLE"})
    return rows, errors

