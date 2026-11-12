"""Parse the same public quote page used by the 100 ticker comparison."""
from html.parser import HTMLParser

class QuoteParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.table = None
        self.depth = 0
        self.cell = None
        self.cells = []
        self.news_rows = []
        self.news_row = None
        self.anchor = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'table':
            if self.table:
                self.depth += 1
            elif 'snapshot-table2' in attrs.get('class', '').split():
                self.table, self.depth = 'snapshot', 1
            elif attrs.get('id') == 'news-table':
                self.table, self.depth = 'news', 1
        if not self.table:
            return
        if self.table == 'news' and tag == 'tr':
            self.news_row = {'cells': [], 'links': []}
        if tag == 'td':
            self.cell = []
        if self.table == 'news' and tag == 'a' and self.news_row is not None:
            self.anchor = {'url': attrs.get('href', ''), 'parts': []}

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)
        if self.anchor is not None:
            self.anchor['parts'].append(data)

    def handle_endtag(self, tag):
        if not self.table:
            return
        if tag == 'a' and self.anchor is not None:
            self.anchor['title'] = ' '.join(' '.join(self.anchor.pop('parts')).split())
            if self.news_row is not None:
                self.news_row['links'].append(self.anchor)
            self.anchor = None
        if tag == 'td' and self.cell is not None:
            value = ' '.join(' '.join(self.cell).split())
            if self.table == 'snapshot':
                self.cells.append(value)
            elif self.news_row is not None:
                self.news_row['cells'].append(value)
            self.cell = None
        if tag == 'tr' and self.table == 'news' and self.news_row is not None:
            self.news_rows.append(self.news_row)
            self.news_row = None
        if tag == 'table':
            self.depth -= 1
            if self.depth == 0:
                self.table = None

    def snapshot(self):
        return dict(zip(self.cells[0::2], self.cells[1::2]))


