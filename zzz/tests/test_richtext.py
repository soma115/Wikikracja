"""
Testy dla core/richtext.py — centralna sanityzacja user HTML.

Bug pokrywany: stare wpisy w DB (sprzed JS fix paste) mogą mieć surowe \\n
w wartości. Sanitize musi je normalizować na <br>, żeby render w |richtext
filter / RichTextWidget initial value nie produkował ghost empty lines.
"""

from unittest.mock import patch

from django.test import TestCase
from django.utils.translation import gettext_lazy, override

from core.richtext import linkify_plain_text, linkify_plain_text_with_icons, one_line_snippet, plain_text, plain_text_to_tinymce_html, sanitize, sanitize_tinymce, strip_tags


class SanitizeNormalizesNewlinesTests(TestCase):
    """\\n w wejściu musi stać się <br> w wyjściu."""

    def test_lone_lf_becomes_br(self):
        self.assertEqual(sanitize('A\nB', linkify=False), 'A<br>B')

    def test_crlf_becomes_br(self):
        self.assertEqual(sanitize('A\r\nB', linkify=False), 'A<br>B')

    def test_cr_alone_becomes_br(self):
        self.assertEqual(sanitize('A\rB', linkify=False), 'A<br>B')

    def test_mixed_br_and_newline(self):
        # Legacy content: <br> already present, \n powinno też być znormalizowane.
        self.assertEqual(sanitize('A<br>B\nC', linkify=False), 'A<br>B<br>C')

    def test_newline_inside_bold(self):
        self.assertEqual(sanitize('<b>A\nB</b>', linkify=False), '<b>A<br>B</b>')

    def test_empty_input_returns_empty(self):
        self.assertEqual(sanitize('', linkify=False), '')
        self.assertEqual(sanitize(None, linkify=False), '')

    def test_no_newlines_unchanged(self):
        self.assertEqual(sanitize('A<br>B', linkify=False), 'A<br>B')


class SanitizeKeepsAllowedTagsTests(TestCase):
    """Regresja — fix \\n nie może złamać whitelistu tagów."""

    def test_allowed_tags_survive(self):
        self.assertEqual(sanitize('<b>x</b><i>y</i><u>z</u><br>', linkify=False), '<b>x</b><i>y</i><u>z</u><br>')

    def test_disallowed_tags_stripped(self):
        # <script> stripped, content kept (strip=True w bleach)
        self.assertEqual(sanitize('<script>alert(1)</script>A', linkify=False), 'alert(1)A')

    def test_newline_in_href_attribute_does_not_crash(self):
        # Edge case: \n w atrybucie href (np. z import/migration legacy data).
        # Bleach powinno zachować bezpieczny output — żadnego crashu, tekst zachowany.
        result = sanitize('<a href="http://example.com\nfoo">text</a>', linkify=False)
        self.assertIn('text', result)
        self.assertNotIn('<script', result.lower())

    def test_newline_between_tags_normalized(self):
        # \n między tagami (typowy whitespace formatowania w legacy content).
        self.assertEqual(sanitize('<b>A</b>\n<b>B</b>', linkify=False), '<b>A</b><br><b>B</b>')


class SanitizeLinkifyTests(TestCase):
    """Istniejący standard richtext: tylko linki zewnętrzne otwierają nową kartę."""

    def test_external_link_opens_in_new_tab(self):
        with patch('core.utils.get_site_domain', return_value='example.com'):
            result = sanitize('Zobacz https://external.org/x')
        self.assertEqual(result, 'Zobacz <a href="https://external.org/x" target="_blank" rel="noopener">https://external.org/x</a>')

    def test_internal_link_stays_in_same_tab(self):
        with patch('core.utils.get_site_domain', return_value='example.com'):
            result = sanitize('Zobacz https://example.com/tasks/1/')
        self.assertEqual(result, 'Zobacz <a href="https://example.com/tasks/1/">https://example.com/tasks/1/</a>')


class LinkifyPlainTextTests(TestCase):
    """Zwykły tekst może mieć klikalne linki bez aktywowania HTML użytkownika."""

    def test_link_opens_in_new_tab_with_security_rel(self):
        self.assertEqual(linkify_plain_text('Zobacz https://example.com/a?x=1&y=2'), 'Zobacz <a href="https://example.com/a?x=1&amp;y=2" target="_blank" rel="noopener">https://example.com/a?x=1&amp;y=2</a>')

    def test_internal_link_also_opens_in_new_tab(self):
        with patch('core.utils.get_site_domain', return_value='example.com'):
            result = linkify_plain_text('Zobacz https://example.com/tasks/1/')
        self.assertEqual(result, 'Zobacz <a href="https://example.com/tasks/1/" target="_blank" rel="noopener">https://example.com/tasks/1/</a>')

    def test_bare_domain_is_linkified(self):
        self.assertEqual(linkify_plain_text('www.example.com/test'), '<a href="http://www.example.com/test" target="_blank" rel="noopener">www.example.com/test</a>')

    def test_user_html_is_escaped_not_rendered(self):
        self.assertEqual(linkify_plain_text('<script>alert(1)</script> <b>ważne</b>'), '&lt;script&gt;alert(1)&lt;/script&gt; &lt;b&gt;ważne&lt;/b&gt;')

    def test_newlines_become_br(self):
        self.assertEqual(linkify_plain_text('A\r\nB\rC\nD'), 'A<br>B<br>C<br>D')

    def test_empty_input_returns_empty(self):
        self.assertEqual(linkify_plain_text(''), '')
        self.assertEqual(linkify_plain_text(None), '')


class LinkifyPlainTextWithIconsTests(TestCase):
    """Link w zwykłym tekście może mieć osobną, ikonową akcję otwarcia."""

    def test_https_url_is_plain_text_followed_by_icon_link(self):
        with override('en'):
            result = linkify_plain_text_with_icons('Zobacz https://example.com/a?x=1&y=2')
        self.assertEqual(
            result,
            'Zobacz example.com/a?x=1&amp;y=2'
            '<a href="https://example.com/a?x=1&amp;y=2" target="_blank" rel="noopener" class="tw-inline-link-icon" '
            'aria-label="Open link in a new tab" title="Open link in a new tab">'
            '<i class="fas fa-external-link-alt" aria-hidden="true"></i></a>',
        )

    def test_http_scheme_is_hidden_in_displayed_text(self):
        with override('en'):
            result = linkify_plain_text_with_icons('http://example.com/docs')
        self.assertTrue(result.startswith('example.com/docs<a href="http://example.com/docs"'))
        self.assertNotIn('>http://example.com/docs</a>', result)

    def test_bare_domain_keeps_visible_text_and_gets_icon_link(self):
        with override('en'):
            result = linkify_plain_text_with_icons('www.example.com/test')
        self.assertTrue(result.startswith('www.example.com/test<a href="http://www.example.com/test"'))
        self.assertIn('class="tw-inline-link-icon"', result)

    def test_user_html_is_escaped_not_rendered(self):
        self.assertEqual(linkify_plain_text_with_icons('<script>alert(1)</script> <b>ważne</b>'), '&lt;script&gt;alert(1)&lt;/script&gt; &lt;b&gt;ważne&lt;/b&gt;')

    def test_empty_input_returns_empty(self):
        self.assertEqual(linkify_plain_text_with_icons(''), '')
        self.assertEqual(linkify_plain_text_with_icons(None), '')


class TinyMCEContentTests(TestCase):
    def test_preserves_tinymce_structure(self):
        content = '<h2>Title</h2><p>Text</p><ul><li>One</li></ul><table><tr><td>Cell</td></tr></table>'
        result = sanitize_tinymce(content)
        for fragment in ('<h2>Title</h2>', '<p>Text</p>', '<ul><li>One</li></ul>', '<td>Cell</td>'):
            self.assertIn(fragment, result)

    def test_preserves_formatting_attributes(self):
        content = '<p><span style="color: red">Text</span> <a href="https://example.com" target="_blank">link</a></p>'
        result = sanitize_tinymce(content)
        self.assertIn('style="color: red;"', result)
        self.assertIn('<a href="https://example.com" target="_blank">link</a>', result)

    def test_preserves_layout_styles_from_editor(self):
        content = '<div style="display: flex; flex-wrap: wrap; gap: 1.5rem; flex: 1 1 320px; justify-content: center; align-items: stretch; background: linear-gradient(135deg, rgba(79,124,255,.12), transparent 60%), rgba(255,255,255,.03);"><custom-element data-kind="hero">Centered</custom-element></div>'
        result = sanitize_tinymce(content)
        self.assertIn('display: flex;', result)
        self.assertIn('gap: 1.5rem;', result)
        self.assertIn('flex: 1 1 320px;', result)
        self.assertIn('background: linear-gradient(135deg, rgba(79,124,255,.12), transparent 60%), rgba(255,255,255,.03);', result)
        self.assertIn('<custom-element data-kind="hero">Centered</custom-element>', result)

    def test_does_not_restore_unsafe_style_urls(self):
        content = '<p style="background-image: url(javascript:alert(1)); color: red;">Safe text</p>'
        result = sanitize_tinymce(content)
        self.assertNotIn('javascript:', result.lower())
        self.assertNotIn('background-image:', result)
        self.assertIn('color: red;', result)

    def test_removes_only_executable_content(self):
        content = '<p onclick="alert(1)">Safe</p><script>alert(2)</script><a href="javascript:alert(3)">Link</a>'
        result = sanitize_tinymce(content)
        self.assertEqual(result, '<p>Safe</p><a>Link</a>')

    def test_plain_legacy_text_keeps_line_breaks(self):
        self.assertEqual(sanitize_tinymce('A\nB'), 'A<br>B')

    def test_repairs_mojibake_bullet_marker(self):
        self.assertEqual(sanitize_tinymce('<p>âœ” Help one another</p>'), '<p>✔ Help one another</p>')

    def test_rejects_unicode_obfuscated_link_scheme(self):
        result = sanitize('<a href="javascript\u200b:alert(1)">Link</a>', linkify=False)
        self.assertEqual(result, '<a>Link</a>')

    def test_rejects_unsafe_formaction(self):
        result = sanitize_tinymce('<button formaction="javascript\u200b:alert(1)">Submit</button>')
        self.assertEqual(result, '<button>Submit</button>')

    def test_preserves_relative_image_urls(self):
        content = '<p><img src="/media/uploads/image.webp" alt="Image"></p>'
        result = sanitize_tinymce(content)
        self.assertIn('<img src="/media/uploads/image.webp" alt="Image">', result)

    def test_normalizes_relative_media_image_urls_for_public_pages(self):
        content = '<p><img src="media/uploads/image.webp" alt="Image"></p>'
        result = sanitize_tinymce(content)
        self.assertIn('<img src="/media/uploads/image.webp" alt="Image">', result)


class PlainTextToTinyMCEHTMLTests(TestCase):
    def test_plain_text_is_escaped_and_newlines_become_br(self):
        self.assertEqual(plain_text_to_tinymce_html('A & 1 < 2\r\nB'), 'A &amp; 1 &lt; 2<br>B')

    def test_existing_html_is_returned_unchanged(self):
        html = '<p>A\nB</p>'
        self.assertEqual(plain_text_to_tinymce_html(html), html)

    def test_empty_input_returns_empty(self):
        self.assertEqual(plain_text_to_tinymce_html(''), '')
        self.assertEqual(plain_text_to_tinymce_html(None), '')


class StripTagsTests(TestCase):
    """Sanity check — strip_tags pozostaje bez zmian."""

    def test_strips_all_tags(self):
        self.assertEqual(strip_tags('<b>a</b><br><i>b</i>'), 'ab')

    def test_empty(self):
        self.assertEqual(strip_tags(''), '')
        self.assertEqual(strip_tags(None), '')

    def test_lazy_translation(self):
        self.assertEqual(strip_tags(gettext_lazy('<b>Translated</b>')), 'Translated')


class PlainTextTests(TestCase):
    """plain_text zachowuje znaczniki nowej linii i dekoduje encje."""

    def test_preserves_br_as_newline(self):
        self.assertEqual(plain_text('a<br>b'), 'a\nb')

    def test_preserves_self_closing_br(self):
        self.assertEqual(plain_text('a<br/>b'), 'a\nb')

    def test_preserves_paragraph_breaks(self):
        self.assertEqual(plain_text('<p>a</p><p>b</p>'), 'a\n\nb')

    def test_decodes_html_entities(self):
        self.assertEqual(plain_text('a &amp; b &lt; c'), 'a & b < c')

    def test_collapses_extra_whitespace(self):
        self.assertEqual(plain_text('a  b\n\n\nc'), 'a b\n\nc')

    def test_truncates_with_ellipsis(self):
        text = 'word ' * 30
        result = plain_text(text, max_length=50)
        self.assertTrue(result.endswith('...'))
        self.assertLessEqual(len(result), 53)

    def test_empty_input(self):
        self.assertEqual(plain_text(''), '')
        self.assertEqual(plain_text(None), '')


class OneLineSnippetTests(TestCase):
    """one_line_snippet zwraca jednoliniowy wycinek."""

    def test_collapses_newlines_to_spaces(self):
        self.assertEqual(one_line_snippet('a<br>b\nc'), 'a b c')

    def test_truncates(self):
        text = 'word ' * 30
        result = one_line_snippet(text, max_length=30)
        self.assertTrue(result.endswith('...'))
        self.assertLessEqual(len(result), 33)
