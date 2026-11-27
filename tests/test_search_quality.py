import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from urllib.parse import urlsplit, parse_qs

from fm_web.core import (Companion, Policy, PublicWeb, relevance, search_query,
                         search, leadership_links, excerpt, UserError, search_language)


class SearchQualityTests(unittest.TestCase):
    def setUp(self):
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
