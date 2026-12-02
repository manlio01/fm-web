import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from fm_web.core import (Companion, Policy, PageText, PublicWeb, UserError,
                         read_web_body, MAX_HTML_DOWNLOAD_BYTES, MAX_RESPONSE_BYTES,
                         MAX_PAGE_TEXT_BYTES)


class ShortReads(io.BytesIO):
    def read(self, size=-1):
        return super().read(min(size, 1))


class HTMLStreamingTests(unittest.TestCase):
    def parse(self, raw, kind='text/html; charset=utf-8', reader=io.BytesIO):
        parser = PageText()
        body = read_web_body(reader(raw), kind, parser)
        self.assertEqual(body, '')
        return parser

    def test_large_html_small_text_is_accepted_and_metadata_retained(self):
        raw = (b'<html lang="en"><script>' + b'x' * 1_600_000 +
               b'</script><style>hidden</style><p>A useful fact.</p><a href="/about">About</a></html>')
        parser = self.parse(raw)
        self.assertEqual(parser.text(), 'A useful fact.\nAbout')
        self.assertEqual(parser.language, 'en')
        self.assertEqual(parser.links, ['/about'])
        self.assertEqual(parser.download_bytes, len(raw))
        self.assertLess(parser.text_bytes, 100)

    def test_large_visible_text_is_rejected_after_extraction(self):
        with self.assertRaisesRegex(UserError, 'Extracted page text'):
            self.parse(b'<p>' + b'a' * MAX_PAGE_TEXT_BYTES + b'</p>')

    def test_download_bound_still_applies_to_hidden_text(self):
        with self.assertRaisesRegex(UserError, 'HTML download exceeds'):
            self.parse(b'<script>' + b'a' * MAX_HTML_DOWNLOAD_BYTES)

    def test_unicode_entities_and_tags_survive_chunk_boundaries(self):
        parser = self.parse('<p>Caffè &amp; tea café</p><p>€25</p>'.encode(), reader=ShortReads)
        self.assertEqual(parser.text(), 'Caffè & tea café\n€25')

    def test_unknown_charset_falls_back_to_utf8(self):
        parser = self.parse('<p>caffè</p>'.encode(), 'text/html; charset=not-a-charset')
        self.assertEqual(parser.text(), 'caffè')

    def test_quoted_charset_and_xhtml(self):
        parser = self.parse('<p>caffè</p>'.encode('latin-1'), 'application/xhtml+xml; charset="iso-8859-1"')
        self.assertEqual(parser.text(), 'caffè')

    def test_plain_text_and_api_responses_keep_raw_limit(self):
        for kind, parser in [('text/plain', PageText()), ('application/json', None), ('text/html', None)]:
            with self.subTest(kind=kind), self.assertRaisesRegex(UserError, 'raw-data limit'):
                read_web_body(io.BytesIO(b'x' * (MAX_RESPONSE_BYTES + 1)), kind, parser)
        self.assertEqual(read_web_body(io.BytesIO(b'{"ok":true}'), 'application/json'), '{"ok":true}')

    def test_byte_budget_measures_utf8_not_characters(self):
        parser = PageText(max_text_bytes=5)
        with self.assertRaises(UserError): parser.feed('€€')

    def test_search_html_is_not_converted(self):
        raw = b'<a href="https://example.test">Result</a>'
        self.assertEqual(read_web_body(io.BytesIO(raw), 'text/html'), raw.decode())

    def test_public_fetch_research_converts_before_model(self):
        raw = b'<html lang="en"><script>' + b'x' * 1_600_000 + b'</script><p>A useful fact.</p></html>'
        response = Mock(status=200)
        response.getheader.side_effect = lambda name, default=None: 'text/html' if name == 'Content-Type' else default
        response.read.side_effect = io.BytesIO(raw).read
        connection = Mock(); connection.getresponse.return_value = response
        model = Mock(); model.respond.return_value = 'A useful fact [1].'
        with tempfile.TemporaryDirectory() as directory:
            app = Companion(Policy(Path(directory)), model)
            with patch('socket.getaddrinfo', return_value=[(2, 1, 6, '', ('8.8.8.8', 80))]), \
                    patch('socket.create_connection'), patch('http.client.HTTPConnection', return_value=connection):
                app.research('http://example.test/article', direct=True)
            evidence = json.loads(model.respond.call_args.args[0])['evidence'][0]['text']
            self.assertEqual(evidence, 'A useful fact.')
            self.assertTrue(any('HTML converted to text:' in n for n in app.notices))
            connection.close.assert_called_once()
