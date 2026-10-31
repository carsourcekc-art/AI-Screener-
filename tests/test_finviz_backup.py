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
        'Insider Trans': '1.2%', 'Short Interest': '900K',
    })
    assert result == {
        'Shares Float': 12_300_000,
        'Insider Ownership': 4.5,
        'Institutional Ownership': 88.1,
        'Short Float': 6.2,
        'Short Ratio': 2.1,
    }
    assert 'Insider Transactions' not in result
    assert 'Institutional Transactions' not in result
    assert 'Short Interest' not in result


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
