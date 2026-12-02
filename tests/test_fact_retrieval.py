import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from fm_web.core import (Companion, Policy, UserError, birthplace_subject,
                         leadership_subject, search_query, relevance, excerpt)


class FactRetrievalTests(unittest.TestCase):
    def test_public_role_query_plans(self):
        for role in ['prime minister', 'president', 'king', 'queen', 'chancellor', 'foreign minister', 'minister of finance']:
            with self.subTest(role=role):
                self.assertEqual(leadership_subject(f'Who is the {role} of the Example Republic?'), ('Example Republic', role))
                self.assertEqual(search_query(f'Who is the {role} of Example Republic?'), f'Example Republic {role}')
        self.assertEqual(search_query('Who is the president of Example Republic right now?'), 'Example Republic president')

    def test_birthplace_plan_and_identity(self):
        self.assertEqual(search_query('Where was Jane Doe born?'), 'Jane Doe birthplace')
        for title in ['Jane Smith', 'John Doe', 'Janet Doe', 'Daughter of Jane Doe']:
            # Relatives may mention the person in the snippet, which is insufficient.
            self.assertEqual(relevance(dict(title=title, snippet='Jane Doe was her mother.'), 'Jane Doe birthplace'), 0)
        self.assertGreater(relevance(dict(title='Jane Doe'), 'Jane Doe birthplace'), 0.3)
        self.assertIsNone(birthplace_subject('Where did Jane Doe work?'))

    def test_role_page_ranks_above_list_and_excludes_deputy(self):
        query = 'Who is the prime minister of Example Republic?'
        self.assertGreater(relevance(dict(title='Prime Minister of Example Republic'), query),
                           relevance(dict(title='List of prime ministers of Example Republic'), query))
        for title in ['Deputy Prime Minister of Example Republic', 'Spouse of the prime minister of Example Republic']:
            self.assertEqual(relevance(dict(title=title), query), 0)

    def test_birthplace_retains_label_and_location(self):
        text = 'Jane Doe\nBorn\nJane Other Doe\n1 January 1900\nExample Town, Example Country\nOccupation\nScientist\n' + 'Jane Doe scientific discoveries.\n' * 50
        result = excerpt(text, 'Jane Doe birthplace')
        self.assertIn('Born', result)
        self.assertIn('Example Town, Example Country', result)
        self.assertLessEqual(len(result), 1400)

    def test_birthplace_prefers_person_not_parent(self):
        text = "Doe's father was born in Wrong Town. Jane Doe admired him.\n" * 20 + 'Jane Doe was born in Right Town.\n'
        result = excerpt(text, 'Jane Doe birthplace')
        self.assertIn('Right Town', result)
        self.assertNotIn('Wrong Town', result)

    def test_incumbent_field_keeps_name_and_date_together(self):
        text = 'Prime Minister of Example Republic\nIncumbent\nJane Doe\nsince 2025\nGovernment\n' + 'Former prime minister Old Name.\n' * 30
        result = excerpt(text, 'Example Republic prime minister')
        self.assertIn('Incumbent\nJane Doe\nsince 2025', result)

    def test_conditional_incumbency_does_not_displace_current_holder(self):
        text = ('If the incumbent prime minister resigns, parliament may vote.\n' * 20
                + 'Jane Doe is the current prime minister of Example Republic.\n')
        self.assertTrue(excerpt(text, 'Example Republic prime minister').startswith('Jane Doe'))

    def run_recovery(self, initial, fetched, recovery=None):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        app = Companion(Policy(Path(temp.name)), Mock())
        app.model.respond.return_value = 'Jane Doe [1].'
        result = dict(title='President of Example Republic', url='https://encyclopedia.test/president')
        with patch.dict('os.environ', {'BRAVE_SEARCH_API_KEY': '', 'FM_WEB_WIKIPEDIA_FALLBACK': '1'}), \
             patch('fm_web.core.search', side_effect=initial if isinstance(initial, Exception) else None, return_value=initial), \
             patch('fm_web.core.wikipedia_search', return_value=recovery if recovery is not None else [result]) as wiki, \
             patch('fm_web.core.PublicWeb.get', side_effect=fetched):
            answer = app.research('Who is the president of Example Republic?')
        return app, wiki, answer

    def test_recovery_after_relevant_search_page_is_unreadable(self):
        app, wiki, _ = self.run_recovery(
            [dict(title='Example Republic president', url='https://news.test')],
            [UserError('HTTP 403'), ('https://encyclopedia.test/president', 'Jane Doe is the current president of Example Republic.', 'text/plain')])
        wiki.assert_called_once()
        self.assertEqual(wiki.call_args.args[0], 'president of Example Republic')
        self.assertIn('Jane Doe', app.sources[0].text)

    def test_recovery_after_provider_error(self):
        app, wiki, _ = self.run_recovery(UserError('No search results'),
            [('https://encyclopedia.test/president', 'Jane Doe is the current president of Example Republic.', 'text/plain')])
        wiki.assert_called_once()
        self.assertEqual(len(app.sources), 1)

    def test_recovery_has_budget_after_eight_failed_fetches(self):
        initial = [dict(title='Example Republic president', url=f'https://news.test/{i}') for i in range(10)]
        app, wiki, _ = self.run_recovery(initial,
            [UserError('HTTP 403') for _ in range(8)] + [('https://encyclopedia.test/president', 'Jane Doe is the current president of Example Republic.', 'text/plain')])
        wiki.assert_called_once()
        self.assertEqual(len(app.sources), 1)

    def test_recovery_keeps_source_policy(self):
        with tempfile.TemporaryDirectory() as d:
            app = Companion(Policy(Path(d)), Mock()); app.policy.change('encyclopedia.test', True)
            with patch.dict('os.environ', {'BRAVE_SEARCH_API_KEY': '', 'FM_WEB_WIKIPEDIA_FALLBACK': '1'}), \
                 patch('fm_web.core.search', return_value=[]), \
                 patch('fm_web.core.wikipedia_search', return_value=[dict(title='Jane Doe',url='https://encyclopedia.test/Jane_Doe')]), \
                 patch('fm_web.core.PublicWeb.get') as get:
                with self.assertRaises(UserError): app.research('Where was Jane Doe born?')
            get.assert_not_called(); app.model.respond.assert_not_called()

    def test_different_public_office_is_not_a_candidate(self):
        self.assertEqual(relevance(dict(title='Prime Minister of Example Republic'),
                                   'Who is the president of Example Republic?'), 0)

    def test_grouped_citations_are_validated_individually(self):
        from fm_web.core import Source
        with tempfile.TemporaryDirectory() as d:
            app = Companion(Policy(Path(d)), Mock())
            app.sources = [Source('https://example.test', 'Example', 'Jane Doe', 'page excerpt', '')] * 2
            app.model.respond.return_value = 'Jane Doe [1, 2].'
            self.assertEqual(app.answer('Who?'), 'Jane Doe [1][2].')
            app.model.respond.return_value = 'Jane Doe [1, 99].'
            self.assertIn('Citation check failed', app.answer('Who?'))
