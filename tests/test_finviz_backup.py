from collectors.finviz_backup import fetch_finviz_fields, map_fundamentals, parse_number


def test_parse_finviz_units():
    assert parse_number('12.3M', shares=True) == 12_300_000
    assert parse_number('4.5%') == 4.5
    assert parse_number('2.1B') == 2_100_000_000
    assert parse_number('-', shares=True) is None


def test_map_only_compatible_financial_fields():
    result = map_fundamentals({
        'Float': '12.3M', 'Insider Own': '4.5%', 'Inst Own': '88.1%',
        'Short Float': '6.2%', 'Short Ratio': '2.1',
        'Insider Trans': '-1.2%', 'Inst Trans': '+3.4%', 'Short Interest': '900K',
    })
    assert result == {
        'Shares Float': 12_300_000,
        'Insider Ownership': 4.5,
        'Institutional Ownership': 88.1,
        'Short Float': 6.2,
        'Short Ratio': 2.1,
        'Insider Transactions': -1.2,
        'Institutional Transactions': 3.4,
    }
    assert 'Short Interest' not in result


def test_transactions_require_reported_percent_and_preserve_sign():
    assert map_fundamentals({'Insider Trans': '0%', 'Inst Trans': '-100%'}) == {
        'Insider Transactions': 0.0, 'Institutional Transactions': -100.0}
    assert map_fundamentals({'Insider Trans': '+150.5%', 'Inst Trans': '.5%'}) == {
        'Insider Transactions': 150.5, 'Institutional Transactions': 0.5}
    for invalid in ('-', 'nan%', 'inf%', '1M', '1', 1.0, '-100.01%', '1.5%%'):
        assert map_fundamentals({'Insider Trans': invalid, 'Inst Trans': invalid}) == {}


def test_no_inferred_transactions_or_all_time_from_other_data():
    assert map_fundamentals({'Insider Transactions % Est': '3%', 'Inst Own': '20%',
                            'All-Time High': '100', '52W High': '-5%',
                            'From All-Time High %': '-25%'}) == {'Institutional Ownership': 20.0}


def test_fetch_accepts_mock_and_rejects_bad_ticker():
    class Quote:
        def __init__(self, ticker):
            assert ticker == 'CTY'

        def ticker_fundament(self, **kwargs):
            assert kwargs == {'raw': True, 'output_format': 'dict'}
            return {'Float': '10M', 'Insider Own': '2%'}

    values, status = fetch_finviz_fields('CTY', quote_factory=Quote)
    assert status == 'OK'
    assert values == {'Shares Float': 10_000_000, 'Insider Ownership': 2.0}
    assert fetch_finviz_fields('../CTY', quote_factory=Quote) == ({}, 'INVALID_TICKER')
