"""Read complete headlines from public TradingView ticker pages."""
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urljoin
from urllib.request import urlopen

BASE = "https://www.tradingview.com/"


class NewsCards(HTMLParser):
    def __init__(self):
        super().__init__()
        self.card = None
        self.cards = {}

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if tag == "a":
            href = attrs.get("href", "") or ""
            self.card = {"url": urljoin(BASE, href)} if href.startswith("/news/") else None
        elif self.card is not None:
            if tag == "time" and attrs.get("datetime"):
                try:
                    self.card["published_at"] = parsedate_to_datetime(attrs["datetime"]).isoformat()
                except (TypeError, ValueError, OverflowError):
                    pass
            if attrs.get("data-qa-id") == "news-headline-title":
                self.card["title"] = (attrs.get("data-overflow-tooltip-text") or "").strip()

    def handle_endtag(self, tag):
        if tag == "a" and self.card is not None:
            if self.card.get("title") and self.card.get("published_at"):
                self.cards.setdefault(self.card["url"], self.card)
            self.card = None


def read_ticker(symbol):
    exchange, ticker = symbol.split(":")
    url = urljoin(BASE, f"symbols/{quote(exchange + '-' + ticker, safe='/')}/news/")
    try:
        with urlopen(url, timeout=15) as response:
            page = response.read().decode("utf-8", errors="replace")
    except HTTPError as exc:
        return [{"symbol": symbol, "status": "http_error", "detail": str(exc.code)}]
    except (OSError, URLError) as exc:
        return [{"symbol": symbol, "status": "request_error", "detail": str(exc)}]

    parser = NewsCards()
    parser.feed(page)
    cards = sorted(parser.cards.values(), key=lambda card: card["published_at"], reverse=True)
    if not cards:
        return [{"symbol": symbol, "status": "no_complete_cards"}]
    return [dict(card, symbol=symbol, status="ok") for card in cards]

