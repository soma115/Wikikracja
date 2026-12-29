# Plan: lokalna transkrypcja spotkań przez TinyASR z kontrolą floor

Status: implementacja i automatyczna weryfikacja zakończone; commit jest ostatnim krokiem.

## Cel i zasady

- Rozpoznawanie mowy działa lokalnie w przeglądarce (TinyASR + WASM + model PL + VAD), analogicznie do dyktowania w czacie.
- Nie ma osobnego uploadu audio do transkrypcji — znika obecny upload WAV do serwerowego ASR (ElevenLabs / NVIDIA NIM); zwykły strumień rozmowy przez LiveKit pozostaje bez zmian.
- Transkrypcja obejmuje wyłącznie mowę lokalnego użytkownika i tylko wtedy, gdy użytkownik ma floor. Osoby bez floor nie są nagrywane ani transkrybowane.
- Serwer zapisuje wyłącznie rozpoznany tekst do dziennego dokumentu spotkania i niezależnie weryfikuje, że nadawca aktywnie posiada floor — klient nie może zadeklarować floor samodzielnie.
- Toggle transkrypcji, quorum (min. 2 gotowe konta), websocketowy broadcast stanu i auto-wyłączanie po ciszy zostają zachowane.

## Fazy

### Faza 1 — Backend: endpoint tekstowy z weryfikacją floor

- [x] Zmapowanie obecnego przepływu: `meetings/js/transcription.js` → POST WAV → `transcription_segment` → serwerowy ASR.
- [x] Nowy endpoint `meetings/api/transcription/text/` przyjmujący JSON: `text` (limit znaków), `ts` (znacznik czasu rozpoczęcia wypowiedzi).
- [x] Weryfikacja po stronie serwera, że floor jest aktywny i należy do nadawcy:
  - floor w cache (`obywatele/services.py`, `_audio_floor_key`) zawiera `presence_key` + `user_id` + `expires_at`;
  - serwer sprawdza, że stan floor wskazuje `user_id` nadawcy i nie wygasł;
  - brak floor lub floor innego użytkownika → odpowiedź 409/403, tekst odrzucony bez zapisu.
- [x] Walidacja: pusty/biały tekst → 400; limit 4000 znaków; ograniczenie rozmiaru żądania; odrzucanie odległych znaczników czasu; stan transkrypcji musi akceptować wpisy (`accepts_entries`).
- [x] Zapis przez istniejący `append_transcription_entry` (speaker = nadawca), `note_speech()` tylko przy niepustym zapisie.
- [x] Usunięto stary endpoint audio i legacy alias `/segment/`; żaden endpoint spotkań nie przyjmuje WAV.

### Faza 2 — Frontend: lokalny TinyASR w `transcription.js`

- [x] Zastąpiono recorder WAV potokiem TinyASR oraz wspólnym `common/js/tinyasr.js`: AudioWorklet resampluje do 16 kHz; worker/model/VAD są przypięte; pobieranie jest leniwe, Cache API opcjonalny.
- [x] Start rozpoznawania tylko przy aktywnej transkrypcji i aktywnym lokalnym mikrofonie (event `wk:citizens-audio-mic` jest publikowany tylko dla lokalnego posiadacza floor); stop przy utracie floor/wyciszeniu/odłączeniu.
- [x] Model ładuje się po stronie klienta; próbki mowy są buforowane wyłącznie w pamięci podczas pierwszego pobrania modelu.
- [x] Sesje finalizują wypowiedzi co ~30 s i przy utracie floor/wyłączeniu, a następnie wysyłają wyłącznie tekst.
- [x] JSON używa CSRF; odpowiedź 409 synchronizuje stan; usunięto tworzenie i wysyłanie WAV.

### Faza 3 — Stan, UI i licencje

- [x] Usunięto `asr_configured` i zależność od sekretów zewnętrznych ASR; `can_activate` zależy od quorum, a obsługę przeglądarki sprawdza lokalny klient.
- [x] Hint informuje o lokalnym przetwarzaniu i pobraniu modelu (~35 MB) przy pierwszym użyciu.
- [x] Nieobsługiwany browser/secure context wyłącza lokalną transkrypcję z komunikatem UI bez blokowania spotkania.
- [x] Licencje TinyASR Apache-2.0 i Silero VAD MIT dopisane w dokumentacji spotkań.

### Faza 4 — Testy i dokumentacja

- [x] Backend: floor, brak floor/inny floor, limit, inactive, grace i zapis tekstu pokryte testami.
- [x] Jest: mic gate, brak audio WAV, JSON tekstowy, CSRF i synchronizacja stanu pokryte testami.
- [x] Usunięto testy/kontrakty starego audio endpointu i dodano asercję, że `/segment/` już nie istnieje.
- [x] `docs/MEETINGS.md`, `docs/AUDIO.md`, `docs/UI_DEVELOPMENT_GUIDE.md` i `docs/LOG_AI.md` aktualizują przepływ oraz gwarancje.
- [x] Pełny runner bez Playwrighta: 1906 testów pytest, 550 testów Jest, Ruff, Django check, collectstatic, kompilacja tłumaczeń, regression scan, architecture check, UI guard i Tailwind freshness — wszystko zaliczone. Playwright pominięty, bo `E2E_BASE_URL` nie jest skonfigurowany; realny mikrofon wymaga HTTPS i pobrania modelu.
- [x] Commit tylko ze zmianami tego zadania; wcześniejsze niezacommitowane zmiany tłumaczeń pozostają poza commitem, nowe msgid-y są dodane selektywnie.

## Ryzyka i ograniczenia

- Jakość polskiej transkrypcji TinyASR może odbiegać od dotychczasowego ASR — funkcja pozostaje za istniejącym toggle, więc użytkownik włącza ją świadomie.
- Zakończenie sesji ASR przy granicy segmentu może ucinać sylaby; akceptowalne na próbę — ewentualna poprawa (overlapping segments) poza zakresem.
- Przeglądarki bez AudioWorklet/WASM/secure context nie włączą transkrypcji — degradacja bez awarii spotkania.
- Telefon/komputer musi mieć HTTPS (produkcja) — na czystym HTTP poza localhost silnik nie wystartuje.
- Jedna przeglądarka = jeden silnik w workerze; równoległe dyktowanie w czacie i transkrypcja spotkania — sprawdzić brak konfliktu (osobne instancje workera per moduł są akceptowalne; współdzielony cache jest).
