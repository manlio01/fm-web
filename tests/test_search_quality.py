import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import ANY, Mock, patch
from urllib.parse import urlsplit, parse_qs

from fm_web.core import (Companion, Policy, PublicWeb, relevance, search_query,
                         search, leadership_links, excerpt, UserError, search_language)


class SearchQualityTests(unittest.TestCase):
    def setUp(self):
        recovery = patch('fm_web.core.wikipedia_search', return_value=[])
        recovery.start()
        self.addCleanup(recovery.stop)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.policy = Policy(Path(self.tmp.name))
        self.model = Mock()
        self.model.respond.return_value = 'The named leader [1].'
        self.app = Companion(self.policy, self.model)

    def test_entity_first_query_is_general_not_company_specific(self):
        self.assertEqual(search_query('Who is the CEO of OpenAi?'), 'OpenAi CEO')
        self.assertEqual(search_query('Who is the current CTO at Example Labs?'), 'Example Labs CTO')
        self.assertEqual(search_query('What is a CEO?'), 'CEO definition')

    def test_generic_role_pages_are_rejected(self):
        for title in ['CEO meaning and responsibilities', 'Chief executive officer']:
            self.assertEqual(relevance({'title': title, 'url': 'https://dictionary.test/ceo'}, 'Who is the CEO of OpenAi?'), 0)
        self.assertGreater(relevance({'title': 'OpenAI leadership', 'url': 'https://openai.com/'}, 'Who is the CEO of OpenAi?'), 0.3)

    def test_entity_boundaries_do_not_match_similar_names(self):
        self.assertEqual(relevance({'title': 'NotOpenAI CEO', 'url': 'https://other.test'}, 'Who is the CEO of OpenAI?'), 0)

    @patch.dict('os.environ', {'BRAVE_SEARCH_API_KEY': '', 'FM_WEB_SEARCH_PROVIDER': 'bing', 'FM_WEB_SEARCH_LANGUAGE': 'en'})
    def test_search_language_is_explicit_and_not_device_region(self):
        web = Mock()
        web.get.return_value = ('https://bing.com', '<rss><channel><item><title>Example</title><link>https://example.test</link></item></channel></rss>', 'text/xml')
        search('Example CEO', web)
        query = parse_qs(urlsplit(web.get.call_args.args[0]).query)
        self.assertEqual(query['setlang'], ['en'])
        self.assertNotIn('cc', query)
        self.assertNotIn('mkt', query)

    def test_leadership_links_are_same_site_and_bounded(self):
        links = ['/about/', '/our-structure/', 'https://evil.test/team/', '/news/story', '/team/?track=x']
        self.assertEqual(leadership_links('https://example.test/', links),
                         ['https://example.test/our-structure/', 'https://example.test/about/'])

    @patch.dict('os.environ', {'FM_WEB_SEARCH_LANGUAGE': 'en'})
    @patch('fm_web.core.search')
    @patch('fm_web.core.PublicWeb.get')
    def test_discovers_company_page_and_respects_block(self, get, search):
        search.return_value = [dict(url='https://examplelabs.test/', title='Example Labs')]
        home = '<html lang="en"><a href="/leadership/">Leadership</a><p>Example Labs builds things.</p></html>'
        leadership = '<html lang="en"><p>Example Labs CEO is Jane Example.</p></html>'
        get.side_effect = [('https://examplelabs.test/', home, 'text/html'),
                           ('https://examplelabs.test/leadership/', leadership, 'text/html')]
        self.app.research('Who is the CEO of Example Labs?')
        self.assertEqual(self.app.sources[0].url, 'https://examplelabs.test/leadership/')
        self.assertIn('Jane Example', self.model.respond.call_args.args[0])
        self.policy.change('https://examplelabs.test/leadership/', True)
        get.reset_mock()
        get.side_effect = [('https://examplelabs.test/', home, 'text/html')]
        with self.assertRaises(UserError):
            self.app.research('Who is the CEO of Example Labs?')
        get.assert_called_once()

    @patch.dict('os.environ', {'FM_WEB_SEARCH_LANGUAGE': 'en'})
    @patch('fm_web.core.search', return_value=[dict(url='https://shop.test/molecule', title='Molecule')])
    @patch('fm_web.core.PublicWeb.get', return_value=('https://shop.test/molecule', '<html lang="it"><p>Molecule definition</p></html>', 'text/html'))
    def test_declared_mismatched_language_is_reported(self, get, search):
        with self.assertRaises(UserError) as error:
            self.app.research('molecule definition')
        self.assertIn('Page language it', str(error.exception))

    def test_role_excerpt_prefers_entity_role_cooccurrence(self):
        generic = ('CEO role and CEO responsibilities. ' * 100)
        fact = 'Example Labs CEO is Jane Example.'
        text = generic + '\n' + fact + '\n' + ('Navigation ' * 100)
        self.assertIn(fact, excerpt(text, 'Example Labs CEO'))

    def test_italian_and_english_role_questions_share_a_plan(self):
        for question in ['chi è il presidente fifa', 'Chi è il presidente della FIFA?', 'Who is the president of FIFA?', 'presidente FIFA']:
            self.assertEqual(search_query(question).lower(), 'fifa president')
        self.assertEqual(search_query('Chi è il presidente di Example Union?'), 'Example Union president')
        self.assertEqual(search_query("Chi è l'amministratore delegato di Example Labs?"), 'Example Labs CEO')

    def test_nested_president_and_organisation_discovery(self):
        links = ['/organisation', '/organisation/president', '/about-fifa/presidency', 'https://other.test/president']
        found = leadership_links('https://inside.example.test/', links)
        self.assertEqual(len(found), 3)
        self.assertIn('https://inside.example.test/organisation/president', found)
        self.assertNotIn('https://other.test/president', found)

    def test_current_office_holder_is_not_lost_to_historical_keyword_matches(self):
        body = ('The first president of Example Union was Old Person in 1906.\n' * 30
                + 'President Current Person\n'
                + 'Current Person is the current president, elected by Example Union in 2020.\n'
                + 'Former Example Union president Old Person resigned.\n' * 30)
        selected = excerpt(body, 'Example Union president')
        self.assertIn('Current Person is the current president', selected)
        self.assertTrue(selected.startswith('Current Person is the current president'))
        self.assertLessEqual(len(selected), 1400)

    def test_winner_queries_preserve_event_and_year(self):
        self.assertEqual(search_query('who won the world cup in 2026?'), 'world cup 2026 winner')
        self.assertEqual(search_query('Who won the Example Science Prize in 2024?'), 'Example Science Prize 2024 winner')
        for title in ['South Korean won', 'WeWorld 2026', 'World news 2026', 'World Cup 2022 winner']:
            self.assertEqual(relevance({'title': title}, 'who won the world cup in 2026?'), 0)
        self.assertGreater(relevance({'title': '2026 FIFA World Cup', 'snippet': 'Final results'},
                                     'who won the world cup in 2026?'), 0.3)

    def test_general_topics_require_word_coverage(self):
        for question, bad, good in [
                ('James Webb telescope discoveries', 'James bond news', 'James Webb telescope discoveries'),
                ('electric car battery recycling', 'car rental', 'Electric car battery recycling methods'),
                ('Mars mission 2024', 'Mars mission 2020', 'Mars mission 2024')]:
            self.assertEqual(relevance({'title': bad}, question), 0)
            self.assertGreater(relevance({'title': good}, question), 0.3)

    @patch.dict('os.environ', {'BRAVE_SEARCH_API_KEY': '', 'FM_WEB_WIKIPEDIA_FALLBACK': '1'})
    @patch('fm_web.core.wikipedia_search')
    @patch('fm_web.core.search')
    @patch('fm_web.core.PublicWeb.get')
    def test_unrelated_currency_triggers_event_recovery(self, get, search, recovery):
        search.return_value = [dict(title='South Korean won', url='https://currency.test/won')]
        recovery.return_value = [dict(title='2026 Example Cup', url='https://event.test/cup')]
        get.return_value = ('https://event.test/cup', '2026 Example Cup was won by Team Alpha.', 'text/plain')
        self.app.research('Who won the Example Cup in 2026?')
        recovery.assert_called_once()
        self.assertEqual(recovery.call_args.args[0], 'Example Cup 2026')
        get.assert_called_once_with('https://event.test/cup', html_parser=ANY)
        self.assertNotIn('South Korean', self.model.respond.call_args.args[0])

    @patch('fm_web.core.search')
    @patch('fm_web.core.PublicWeb.get')
    def test_good_search_title_does_not_make_unrelated_page_evidence(self, get, search):
        search.return_value = [dict(title='2026 Example Cup', url='https://event.test/cup')]
        get.return_value = ('https://event.test/cup', 'South Korean won currency exchange rates in 2026.', 'text/plain')
        with self.assertRaises(UserError):
            self.app.research('Who won the Example Cup in 2026?')
        self.model.respond.assert_not_called()

    def test_only_exact_abstention_is_exempt_from_citations(self):
        from fm_web.core import Source
        self.app.sources = [Source('https://event.test', 'Event', 'Some evidence', 'page excerpt', '')]
        self.model.respond.return_value = 'Evidence is insufficient to answer this question.'
        self.assertNotIn('Citation check failed', self.app.answer('Who won?'))
        self.model.respond.return_value += ' Team Alpha won.'
        self.assertIn('Citation check failed', self.app.answer('Who won?'))

    def test_winner_excerpt_keeps_result_ahead_of_historical_overlap(self):
        history = 'The previous 2022 Example Cup winner was Team Beta. Before 2026, Team Beta won repeatedly.\n' * 20
        result = "Team Alpha's win earned its first Example Cup title."
        selected = excerpt(history + result, 'Example Cup 2026 winner')
        self.assertTrue(selected.startswith(result))

    def test_winner_excerpt_includes_event_context_and_avoids_bibliography(self):
        context = 'The final of the 2026 Example Cup was played on July 19 between Team Alpha and Team Beta in the national stadium.'
        result = "Team Alpha's win earned the country its first Example Cup title."
        bibliography = '↑ Other Cup winner won a prize. Archived 2026. Retrieved 2026.'
        selected = excerpt(context + '\n' + result + '\n' + bibliography * 30, 'Example Cup 2026 winner')
        self.assertIn(context, selected)
        self.assertIn(result, selected)
        self.assertTrue(selected.startswith(context))
