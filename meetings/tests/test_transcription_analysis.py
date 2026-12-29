import io
import json
from datetime import date
from unittest.mock import Mock, patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from board.models import Post
from core.richtext import sanitize_tinymce
from meetings.services.documents import TRANSCRIPT_SLUG_PREFIX
from meetings.services.transcription_analysis import SmoothingValidationError, TranscriptEntry, TranscriptionAnalysisResult, analyze_transcription, parse_transcript_entries, smooth_transcript_entries


def completion_response(data):
    response = Mock(status_code=200)
    response.json.return_value = {'choices': [{'message': {'content': json.dumps(data)}}]}
    return response


def smoothing_completion(texts):
    return completion_response({'entries': [{'index': index, 'text': text} for index, text in enumerate(texts)]})


def transcript_entries_from_prompt(prompt):
    return json.loads(prompt[prompt.index('{"transcript_entries"') :])['transcript_entries']


def schema_name(payload):
    return payload['response_format']['json_schema']['name']


def dynamic_nvidia_post(analysis_results, clean_text=None):
    clean_text = clean_text or (lambda text: text)
    remaining_analyses = iter(analysis_results)

    def post(*_args, **kwargs):
        payload = kwargs['json']
        if schema_name(payload) == 'transcript_smoothing':
            entries = transcript_entries_from_prompt(payload['messages'][1]['content'])
            return completion_response({'entries': [{'index': entry['index'], 'text': clean_text(entry['text'])} for entry in entries]})
        return completion_response(next(remaining_analyses))

    return post


def clean_sample_text(text):
    if text == 'Yyy wiemy, wiemy, że ceny rosną. [brzęk naczyń]':
        return 'Wiemy, że ceny rosną.'
    return text


class TranscriptionAnalysisTests(TestCase):
    def create_transcript(self, text='[20:00] Jan Kowalski: Yyy wiemy, wiemy, że ceny rosną. [brzęk naczyń]\n[20:01] Anna Nowak: Sprawdzę oferty.\n', day=None):
        day = day or date(2026, 12, 15)
        return Post.objects.create(title=f'Transkrypcja {day}', slug=f'{TRANSCRIPT_SLUG_PREFIX}{day.isoformat()}', text=text, visibility=Post.Visibility.GROUP)

    def analysis_payload(self, knowledge=None, action_points=None):
        return {
            'knowledge': knowledge if knowledge is not None else ['Ceny wymiany drzwi są już znane uczestnikom.'],
            'action_points': action_points if action_points is not None else [{'owner': 'Anna Nowak', 'task': 'Sprawdzić oferty <script>alert(1)</script>'}],
        }

    @override_settings(NVIDIA_API_KEY='test-key', NVIDIA_LLM_URL='https://llm.example/v1/chat/completions', NVIDIA_LLM_MODEL='test-model', NVIDIA_LLM_TIMEOUT_SECONDS=5, NVIDIA_LLM_MAX_TOKENS=500)
    def test_latest_transcript_is_smoothed_and_analyzed_into_document_section(self):
        post = self.create_transcript()

        duplicated_action = {'owner': 'Anna Nowak', 'task': 'Sprawdzić oferty <script>alert(1)</script>'}
        analysis = self.analysis_payload(action_points=[duplicated_action, duplicated_action.copy()])
        with patch('meetings.services.transcription_analysis.httpx.post', side_effect=dynamic_nvidia_post([analysis], clean_sample_text)) as post_mock:
            result = analyze_transcription()

        self.assertEqual(result.status, 'analyzed')
        self.assertEqual(result.post_id, post.pk)
        post.refresh_from_db()
        raw_version = post.versions.get()
        self.assertIn('Yyy wiemy, wiemy, że ceny rosną. [brzęk naczyń]', raw_version.text)
        self.assertIn('<p>[20:00] Jan Kowalski: Wiemy, że ceny rosną.</p>', post.text)
        self.assertIn('<p>[20:01] Anna Nowak: Sprawdzę oferty.</p>', post.text)
        self.assertNotIn('Yyy', post.text)
        self.assertNotIn('wiemy, wiemy', post.text)
        self.assertNotIn('[brzęk naczyń]', post.text)
        self.assertEqual(post.text.count('<section data-transcription-analysis="1">'), 1)
        self.assertLess(post.text.index('<section data-transcription-analysis="1">'), post.text.index('[20:00] Jan Kowalski:'))
        self.assertIn('<h2>Analiza transkrypcji</h2>', post.text)
        self.assertIn('Tekst transkrypcji został automatycznie wygładzony przez AI.', post.text)
        self.assertIn('<li>Ceny wymiany drzwi są już znane uczestnikom.</li>', post.text)
        self.assertIn('<h4>Anna Nowak</h4>', post.text)
        self.assertEqual(post.text.count('Sprawdzić oferty &lt;script&gt;alert(1)&lt;/script&gt;'), 1)
        self.assertNotIn('<script>alert(1)</script>', post.text)
        rendered = sanitize_tinymce(post.text)
        self.assertIn('<section data-transcription-analysis="1">', rendered)
        self.assertIn('<h2>Analiza transkrypcji</h2>', rendered)

        self.assertEqual(post_mock.call_count, 2)
        smoothing_call = post_mock.call_args_list[0]
        analysis_call = post_mock.call_args_list[1]
        self.assertEqual(smoothing_call.args[0], 'https://llm.example/v1/chat/completions')
        smoothing_payload = smoothing_call.kwargs['json']
        self.assertEqual(smoothing_payload['model'], 'test-model')
        self.assertEqual(smoothing_payload['max_tokens'], 500)
        self.assertEqual(smoothing_payload['temperature'], 0.1)
        self.assertFalse(smoothing_payload['stream'])
        self.assertEqual(smoothing_payload['chat_template_kwargs'], {'enable_thinking': False})
        self.assertEqual(schema_name(smoothing_payload), 'transcript_smoothing')
        smoothing_prompt = smoothing_payload['messages'][1]['content']
        self.assertIn('[trzaśnięcie]', smoothing_prompt)
        self.assertIn('[brzęk naczyń]', smoothing_prompt)
        self.assertIn('[śmiech]', smoothing_prompt)
        self.assertIn('„to to”', smoothing_prompt)
        self.assertIn('„sprawdzę, sprawdzę ofertę”', smoothing_prompt)
        self.assertIn('„bardzo, bardzo ważne”', smoothing_prompt)
        self.assertIn('[uwaga: termin jest piątek]', smoothing_prompt)
        self.assertIn('wielką literę', smoothing_prompt)
        self.assertIn('„no to”', smoothing_prompt)
        self.assertIn('treścią merytoryczną', smoothing_prompt)
        input_entries = transcript_entries_from_prompt(smoothing_prompt)
        self.assertEqual(input_entries[0]['time'], '20:00')
        self.assertEqual(input_entries[0]['speaker'], 'Jan Kowalski')
        self.assertEqual(input_entries[0]['text'], 'Yyy wiemy, wiemy, że ceny rosną. [brzęk naczyń]')
        self.assertEqual(input_entries[1]['speaker'], 'Anna Nowak')

        analysis_payload = analysis_call.kwargs['json']
        self.assertEqual(schema_name(analysis_payload), 'transcription_analysis')
        self.assertEqual(analysis_payload['temperature'], 0.2)
        analysis_prompt = analysis_payload['messages'][1]['content']
        self.assertIn('[20:00] Jan Kowalski: Wiemy, że ceny rosną.', analysis_prompt)
        self.assertIn('[20:01] Anna Nowak: Sprawdzę oferty.', analysis_prompt)
        self.assertNotIn('Yyy', analysis_prompt)
        self.assertNotIn('[brzęk naczyń]', analysis_prompt)

    def test_parser_preserves_speaker_and_multiline_continuation(self):
        entries = parse_transcript_entries('[20:00] Jan Kowalski: Pierwsza linia\nkontynuacja wypowiedzi\n\n[20:01] Anna Nowak: Kolejna wypowiedź')

        self.assertEqual(len(entries), 2)
        self.assertEqual(entries[0].time_label, '20:00')
        self.assertEqual(entries[0].speaker, 'Jan Kowalski')
        self.assertEqual(entries[0].text, 'Pierwsza linia\nkontynuacja wypowiedzi')
        self.assertEqual(entries[1].speaker, 'Anna Nowak')

    @override_settings(NVIDIA_API_KEY='test-key')
    def test_noise_only_entries_are_removed_without_removing_speech(self):
        post = self.create_transcript('[20:00] Jan: [trzaśnięcie]\n[20:01] Anna: Mm Sprawdzę oferty.\n')

        def clean_text(text):
            if text == '[trzaśnięcie]':
                return ''
            return text.replace('Mm ', '')

        with patch('meetings.services.transcription_analysis.httpx.post', side_effect=dynamic_nvidia_post([self.analysis_payload()], clean_text)):
            result = analyze_transcription()

        self.assertEqual(result.status, 'analyzed')
        post.refresh_from_db()
        self.assertNotIn('[20:00] Jan', post.text)
        self.assertNotIn('[trzaśnięcie]', post.text)
        self.assertIn('<p>[20:01] Anna: Sprawdzę oferty.</p>', post.text)

    @override_settings(NVIDIA_API_KEY='test-key')
    def test_long_transcript_is_smoothed_in_chunks(self):
        text = ''.join(f'[20:{minute:02d}] Jan: Treść wypowiedzi numer {minute}.\n' for minute in range(8))
        self.create_transcript(text)

        with (
            patch('meetings.services.transcription_analysis.SMOOTHING_CHUNK_CHARS', 120),
            patch('meetings.services.transcription_analysis.httpx.post', side_effect=dynamic_nvidia_post([self.analysis_payload()])) as post_mock,
        ):
            result = analyze_transcription()

        self.assertEqual(result.status, 'analyzed')
        smoothing_calls = [call for call in post_mock.call_args_list if schema_name(call.kwargs['json']) == 'transcript_smoothing']
        self.assertGreater(len(smoothing_calls), 1)
        for call in smoothing_calls:
            entries = transcript_entries_from_prompt(call.kwargs['json']['messages'][1]['content'])
            self.assertEqual([entry['index'] for entry in entries], list(range(len(entries))))

    def test_smoothing_error_reports_global_entry_index_across_chunks(self):
        entries = [TranscriptEntry('20:00', 'Jan', 'krótko'), TranscriptEntry('20:01', 'Anna', 'krótko')]
        valid_response = {'entries': [{'index': 0, 'text': 'krótko'}]}
        invalid_response = {'entries': [{'index': 0, 'text': 'x' * 200}]}

        with (
            patch('meetings.services.transcription_analysis.SMOOTHING_CHUNK_CHARS', 60),
            patch('meetings.services.transcription_analysis._request_smoothing_json', side_effect=[valid_response, invalid_response, invalid_response, invalid_response]) as request_mock,
            patch('meetings.services.transcription_analysis.time.sleep'),
        ):
            with self.assertRaises(SmoothingValidationError) as raised:
                smooth_transcript_entries(entries)

        self.assertEqual(request_mock.call_count, 4)
        message = str(raised.exception)
        self.assertIn('chunk=2', message)
        self.assertIn('entry_index=0', message)
        self.assertIn('global_entry_index=1', message)
        self.assertIn('time_label=20:01', message)

    @override_settings(NVIDIA_API_KEY='test-key')
    def test_smoothing_response_with_changed_order_is_rejected_without_overwrite(self):
        post = self.create_transcript()
        original_text = post.text
        invalid_smoothing = completion_response({'entries': [{'index': 1, 'text': 'Sprawdzę oferty.'}, {'index': 0, 'text': 'Wiemy, że ceny rosną.'}]})

        with patch('meetings.services.transcription_analysis.httpx.post', return_value=invalid_smoothing), patch('meetings.services.transcription_analysis.time.sleep'):
            with self.assertRaisesMessage(ValueError, 'changed entry order'):
                analyze_transcription()

        post.refresh_from_db()
        self.assertEqual(post.text, original_text)

    @override_settings(NVIDIA_API_KEY='test-key')
    def test_smoothing_response_with_injected_text_is_rejected_without_overwrite(self):
        post = self.create_transcript()
        original_text = post.text
        first_input = 'Yyy wiemy, wiemy, że ceny rosną. [brzęk naczyń]'
        injected = first_input + ' ' + ('dodana treść ' * 10)
        response = smoothing_completion([injected, 'Sprawdzę oferty.'])

        with patch('meetings.services.transcription_analysis.httpx.post', return_value=response), patch('meetings.services.transcription_analysis.time.sleep'):
            with self.assertRaises(SmoothingValidationError) as raised:
                analyze_transcription()

        message = str(raised.exception)
        self.assertIn('smoothing entry is too long', message)
        self.assertIn('entry_index=0', message)
        self.assertIn('time_label=20:00', message)
        self.assertIn('input_chars=', message)
        self.assertIn('output_chars=', message)
        self.assertIn('max_chars=', message)
        self.assertIn('excess_chars=', message)
        self.assertIn('chunk=1', message)
        self.assertIn('attempt=3', message)
        self.assertIn('global_entry_index=0', message)
        self.assertNotIn(first_input, message)
        self.assertNotIn('dodana treść', message)
        self.assertNotIn('Jan Kowalski', message)
        post.refresh_from_db()
        self.assertEqual(post.text, original_text)

    def test_smoothing_splits_chunk_after_persistent_entry_count_mismatch(self):
        entries = [TranscriptEntry(f'20:0{index}', 'Jan', f'tekst {index}') for index in range(4)]
        prompt_sizes = []

        def request(messages):
            input_entries = transcript_entries_from_prompt(messages[1]['content'])
            prompt_sizes.append(len(input_entries))
            if len(input_entries) == 4:
                return {'entries': [{'index': 0, 'text': 'niekompletne'}]}
            return {'entries': [{'index': entry['index'], 'text': entry['text']} for entry in input_entries]}

        with patch('meetings.services.transcription_analysis._request_smoothing_json', side_effect=request) as request_mock, patch('meetings.services.transcription_analysis.time.sleep') as sleep_mock:
            result = smooth_transcript_entries(entries)

        self.assertEqual([entry.text for entry in result], ['tekst 0', 'tekst 1', 'tekst 2', 'tekst 3'])
        self.assertEqual(prompt_sizes, [4, 4, 4, 2, 2])
        self.assertEqual(request_mock.call_count, 5)
        self.assertEqual([call.args[0] for call in sleep_mock.call_args_list], [2, 4])

    def test_smoothing_split_error_reports_nested_path_and_global_first_entry_index(self):
        entries = [TranscriptEntry(f'20:0{index}', 'Jan', f'tekst {index}') for index in range(4)]

        def request(messages):
            input_entries = transcript_entries_from_prompt(messages[1]['content'])
            if len(input_entries) > 1 or input_entries[0]['text'] == 'tekst 3':
                return {'entries': []}
            return {'entries': [{'index': 0, 'text': input_entries[0]['text']}]}

        with patch('meetings.services.transcription_analysis._request_smoothing_json', side_effect=request), patch('meetings.services.transcription_analysis.time.sleep'):
            with self.assertRaises(SmoothingValidationError) as raised:
                smooth_transcript_entries(entries)

        message = str(raised.exception)
        self.assertIn('expected_entries=1', message)
        self.assertIn('returned_entries=0', message)
        self.assertIn('chunk=1', message)
        self.assertIn('chunk_entries=1', message)
        self.assertIn('split_path=2.2', message)
        self.assertIn('global_first_entry_index=3', message)
        self.assertNotIn('tekst 3', message)
        self.assertNotIn('Jan', message)

    def test_smoothing_split_depth_is_bounded(self):
        entries = [TranscriptEntry(f'20:{index:02d}', 'Jan', f'tekst {index}') for index in range(8)]

        with patch('meetings.services.transcription_analysis._request_smoothing_json', return_value={'entries': []}) as request_mock, patch('meetings.services.transcription_analysis.SMOOTHING_MAX_ATTEMPTS', 1):
            with self.assertRaises(SmoothingValidationError) as raised:
                smooth_transcript_entries(entries)

        self.assertEqual(request_mock.call_count, 3)
        message = str(raised.exception)
        self.assertIn('chunk_entries=2', message)
        self.assertIn('split_path=1.1', message)
        self.assertIn('global_first_entry_index=0', message)

    @override_settings(NVIDIA_API_KEY='test-key')
    def test_smoothing_retries_after_invalid_response_and_succeeds(self):
        self.create_transcript()
        invalid_smoothing = completion_response({'entries': [{'index': 0, 'text': 'Tylko jeden wpis.'}]})
        valid_smoothing = smoothing_completion(['Wiemy, że ceny rosną.', 'Sprawdzę oferty.'])
        analysis = completion_response(self.analysis_payload())

        with (
            patch('meetings.services.transcription_analysis.httpx.post', side_effect=[invalid_smoothing, valid_smoothing, analysis]) as post_mock,
            patch('meetings.services.transcription_analysis.time.sleep') as sleep_mock,
        ):
            result = analyze_transcription()

        self.assertEqual(result.status, 'analyzed')
        self.assertEqual(post_mock.call_count, 3)
        sleep_mock.assert_called_once_with(2)
        first_smoothing_messages = post_mock.call_args_list[0].kwargs['json']['messages']
        retry_smoothing_messages = post_mock.call_args_list[1].kwargs['json']['messages']
        self.assertEqual(len(first_smoothing_messages), 2)
        self.assertEqual(len(retry_smoothing_messages), 3)
        correction = retry_smoothing_messages[2]['content']
        self.assertIn('techniczny walidator', correction)
        self.assertIn('invalid entries', correction)
        self.assertIn('expected_entries=2', correction)
        self.assertIn('returned_entries=1', correction)
        self.assertIn('chunk=1', correction)
        self.assertIn('attempt=1', correction)
        self.assertIn('nie przekraczaj długości', correction)
        self.assertNotIn('Yyy wiemy', correction)
        self.assertNotIn('Jan Kowalski', correction)

    @override_settings(NVIDIA_API_KEY='test-key')
    def test_smoothing_gives_up_after_max_attempts_for_entry_validation_error(self):
        self.create_transcript()
        invalid_smoothing = completion_response({'entries': [{'index': 0, 'text': 'x' * 200}, {'index': 1, 'text': 'Sprawdzę oferty.'}]})

        with (
            patch('meetings.services.transcription_analysis.httpx.post', return_value=invalid_smoothing) as post_mock,
            patch('meetings.services.transcription_analysis.time.sleep'),
            patch('meetings.services.transcription_analysis.SMOOTHING_MAX_ATTEMPTS', 3),
        ):
            with self.assertRaisesMessage(ValueError, 'entry is too long'):
                analyze_transcription()

        self.assertEqual(post_mock.call_count, 3)

    @override_settings(NVIDIA_API_KEY='test-key')
    def test_empty_smoothing_result_is_rejected_without_erasing_transcript(self):
        post = self.create_transcript()
        original_text = post.text

        with patch('meetings.services.transcription_analysis.httpx.post', return_value=smoothing_completion(['', ''])):
            with self.assertRaisesMessage(ValueError, 'removed the entire transcript'):
                analyze_transcription()

        post.refresh_from_db()
        self.assertEqual(post.text, original_text)

    @override_settings(NVIDIA_API_KEY='test-key', NVIDIA_LLM_POLL_INTERVAL_SECONDS=1)
    def test_pending_nvidia_invocation_is_polled_until_completion(self):
        self.create_transcript()
        pending_response = Mock(status_code=202, headers={'NVCF-REQID': 'request-1'})
        smoothing_response = smoothing_completion(['Wiemy, że ceny rosną.', 'Sprawdzę oferty.'])
        analysis_response = completion_response(self.analysis_payload())

        with (
            patch('meetings.services.transcription_analysis.httpx.post', side_effect=[pending_response, analysis_response]),
            patch('meetings.services.transcription_analysis.httpx.get', return_value=smoothing_response) as get_mock,
            patch('meetings.services.transcription_analysis.time.sleep') as sleep_mock,
        ):
            result = analyze_transcription()

        self.assertEqual(result.status, 'analyzed')
        sleep_mock.assert_called_once_with(1)
        self.assertEqual(get_mock.call_args.args[0], 'https://api.nvcf.nvidia.com/v2/nvcf/pexec/status/request-1')

    @override_settings(NVIDIA_API_KEY='test-key')
    def test_pending_nvidia_invocation_without_request_id_is_rejected(self):
        self.create_transcript()
        pending_response = Mock(status_code=202, headers={})

        with patch('meetings.services.transcription_analysis.httpx.post', return_value=pending_response), patch('meetings.services.transcription_analysis.time.sleep'):
            with self.assertRaisesMessage(ValueError, 'without NVCF-REQID'):
                analyze_transcription()

    @override_settings(NVIDIA_API_KEY='test-key')
    def test_existing_analysis_is_not_regenerated_without_force(self):
        self.create_transcript()

        with patch('meetings.services.transcription_analysis.httpx.post', side_effect=dynamic_nvidia_post([self.analysis_payload()], clean_sample_text)) as post_mock:
            first = analyze_transcription()
            second = analyze_transcription()

        self.assertEqual(first.status, 'analyzed')
        self.assertEqual(second.status, 'already_analyzed')
        self.assertEqual(post_mock.call_count, 2)

    @override_settings(NVIDIA_API_KEY='test-key')
    def test_force_replaces_analysis_and_excludes_it_from_prompt(self):
        post = self.create_transcript()
        first_analysis = self.analysis_payload(knowledge=['Pierwsza analiza'], action_points=[])
        second_analysis = self.analysis_payload(knowledge=['Druga analiza'], action_points=[])

        with patch('meetings.services.transcription_analysis.httpx.post', side_effect=dynamic_nvidia_post([first_analysis, second_analysis], clean_sample_text)) as post_mock:
            self.assertEqual(analyze_transcription().status, 'analyzed')
            self.assertEqual(analyze_transcription(force=True).status, 'analyzed')

        post.refresh_from_db()
        self.assertEqual(post.text.count('<section data-transcription-analysis="1">'), 1)
        self.assertNotIn('Pierwsza analiza', post.text)
        self.assertIn('Druga analiza', post.text)
        self.assertEqual(post_mock.call_count, 4)
        second_analysis_prompt = post_mock.call_args_list[3].kwargs['json']['messages'][1]['content']
        self.assertNotIn('Pierwsza analiza', second_analysis_prompt)

    @override_settings(NVIDIA_API_KEY='')
    def test_without_nvidia_key_analysis_is_skipped(self):
        post = self.create_transcript()
        original_text = post.text

        with patch('meetings.services.transcription_analysis.httpx.post') as post_mock:
            result = analyze_transcription()

        self.assertEqual(result.status, 'not_configured')
        post_mock.assert_not_called()
        post.refresh_from_db()
        self.assertEqual(post.text, original_text)

    @override_settings(NVIDIA_API_KEY='test-key')
    def test_invalid_analysis_response_is_rejected(self):
        post = self.create_transcript()
        original_text = post.text
        smoothing_response = smoothing_completion(['Wiemy, że ceny rosną.', 'Sprawdzę oferty.'])
        invalid_analysis = Mock()
        invalid_analysis.json.return_value = {'choices': [{'message': {'content': 'not json'}}]}

        with patch('meetings.services.transcription_analysis.httpx.post', side_effect=[smoothing_response, invalid_analysis]):
            with self.assertRaisesMessage(ValueError, 'not valid JSON'):
                analyze_transcription()

        post.refresh_from_db()
        self.assertEqual(post.text, original_text)

    @override_settings(NVIDIA_API_KEY='test-key')
    def test_specific_date_can_be_analyzed(self):
        older = self.create_transcript('[19:00] Jan: Starsza rozmowa.\n', day=date(2026, 12, 14))
        self.create_transcript('[20:00] Jan: Nowsza rozmowa.\n', day=date(2026, 12, 15))

        with patch('meetings.services.transcription_analysis.httpx.post', side_effect=dynamic_nvidia_post([self.analysis_payload()])) as post_mock:
            result = analyze_transcription(date(2026, 12, 14))

        self.assertEqual(result.status, 'analyzed')
        self.assertEqual(result.post_id, older.pk)
        analysis_call = post_mock.call_args_list[1]
        prompt = analysis_call.kwargs['json']['messages'][1]['content']
        self.assertIn('Starsza rozmowa', prompt)
        self.assertNotIn('Nowsza rozmowa', prompt)


class AnalyzeTranscriptionCommandTests(TestCase):
    def test_command_passes_date_and_force_and_reports_status(self):
        output = io.StringIO()

        with patch('meetings.management.commands.analyze_transcription.analyze_transcription', return_value=TranscriptionAnalysisResult('analyzed', 123)) as analyze_mock:
            call_command('analyze_transcription', date='2026-12-14', force=True, stdout=output)

        analyze_mock.assert_called_once_with(date(2026, 12, 14), force=True)
        self.assertIn('status=analyzed post=123', output.getvalue())

    def test_command_rejects_invalid_date(self):
        with self.assertRaises(CommandError):
            call_command('analyze_transcription', date='14-12-2026', stdout=io.StringIO(), stderr=io.StringIO())
