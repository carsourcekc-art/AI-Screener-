import unittest
from streamlined_screener.market_overview import compact_report, clipped
from streamlined_screener.market_report import row, briefing_rows
from datetime import datetime, timezone


def brief(text, heading='Overview', period='Daily', status='OK'):
    return row('Market Briefing',period,heading,text,'Publisher','https://example.org/brief','2026-11-27T22:00:00Z',status,**{'Data Date':'2026-11-27'})


class OverviewTests(unittest.TestCase):
    def test_thousand_rows_are_reduced_to_fixed_short_page(self):
        data=[]
        for i in range(180):
            for period in ('Daily','Weekly','Monthly'):
                for category in ('Sector Performance','Industry Performance'):
                    data.append(row(category,period,'Group '+str(i),i-90,'Finviz','https://finviz.com','now'))
        data += [brief('Stocks advanced as broad buying supported the overall market and improved investor sentiment. '*100)]
        report=compact_report(data)
        self.assertEqual(len(report),14)
        self.assertLessEqual(sum(len(r['Overview'].split()) for r in report),500)
        best=next(r['Overview'] for r in report if r['Section']=='Leading industries')
        self.assertIn('Group 179',best)
        self.assertIn('Group 178',best)
        self.assertIn('Group 177',best)
        self.assertNotIn('Group 176',best)
        weak=next(r['Overview'] for r in report if r['Section']=='Weakest industries')
        self.assertIn('Group 0',weak)
        self.assertNotIn('Group 3 ',weak)
        self.assertFalse(any('https://' in r['Overview'] for r in report))

    def test_company_geopolitical_and_upcoming_coverage_get_own_sections(self):
        data=[brief('Stocks rose broadly as investors welcomed stronger economic activity across the market.'),
              brief('Nvidia shares rallied after the company raised its annual earnings outlook, lifting chipmakers.', 'On the move'),
              brief('Inflation slowed while employment remained steady, changing expectations for Federal Reserve rates.', 'Economy'),
              brief('New tariffs announced by the government added uncertainty for global trade and imported goods.', 'Policy'),
              brief('Next week the jobs report is due and traders will watch the scheduled release closely.', 'Things to watch')]
        r={r['Section']:r for r in compact_report(data)}
        self.assertIn('Nvidia',r['Major company news']['Overview'])
        self.assertIn('tariffs',r['Global and policy news']['Overview'])
        self.assertIn('Next week',r['Next things to watch']['Overview'])
        self.assertIn('Inflation',r['Economic news']['Overview'])

    def test_stale_news_does_not_become_daily_commentary(self):
        report=compact_report([brief('Nvidia announced a leadership change that caused shares to surge in the prior month.',status='STALE')])
        self.assertNotIn('leadership change',str(report))
        self.assertEqual(report[1]['Status'],'NO_CURRENT_COVERAGE')

    def test_all_negative_market_does_not_claim_buying(self):
        data=[row('Sector Performance','Daily','Technology',-4,'Finviz','url','now')]
        report={r['Section']:r for r in compact_report(data)}
        self.assertIn('No qualifying',report['Leading sectors']['Overview'])
        self.assertIn('-4.00%',report['Weakest sectors']['Overview'])
        self.assertIn('not measured fund flows',report['Weakest sectors']['Overview'])

    def test_company_sections_beyond_old_eight_paragraph_limit_are_collected(self):
        html='<meta property="article:published_time" content="2026-11-27T12:00:00Z"><h1>Market Update</h1>'
        html+=''.join('<p>'+('Markets were active during this trading session. '*4)+'</p>' for _ in range(12))
        html+='<h2>On the move</h2><p>Nvidia shares rose after a major earnings announcement changed the outlook for the whole semiconductor sector.</p>'
        items=briefing_rows(html,'Daily','Publisher','url','now',datetime(2026,11,28,tzinfo=timezone.utc))
        result={r['Section']:r for r in compact_report(items)}
        self.assertIn('Nvidia',result['Major company news']['Overview'])

    def test_word_limits_including_ellipsis(self):
        self.assertEqual(clipped('one two three',0),'')
        self.assertLessEqual(len(clipped('one two three',2).split()),2)
