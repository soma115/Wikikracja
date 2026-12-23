# Moduł Meetings

Moduł `meetings` jest centrum roboczym spotkania grupowego: gromadzi w
jednym miejscu bieżący temat rozmowy, sterowanie mediami (transkrypcja,
udostępnianie i oglądanie ekranu) oraz czat spotkania do przekazywania
linków i notatek. Spotkanie nie jest osobnym obiektem w bazie — v1 opiera
się na istniejącym globalnym pokoju audio obywateli, a stan efemeryczny
żyje w cache.

## Strona `/meetings/`

- **Aktualny temat** — karta z omawianym działaniem (tytuł, autor zmiany,
  czas zmiany, link do działania) oraz lista aktywnych działań
  w realizacji z przyciskami „Omów teraz".
- **Sterowanie spotkaniem** — przełącznik transkrypcji, przycisk
  udostępniania ekranu i wskaźnik oglądania ekranu. Te kontrolki
  występują wyłącznie tutaj; w topbarze zostają tylko głośnik
  (dołączanie do rozmowy), mikrofon i wybór mikrofonu.
- **Czat spotkania** — embedded chat pokoju systemowego `meeting`
  (publiczny, tworzony przez `ensure_system_rooms`). Pokój jest domyślnie
  wyciszony dla nowych użytkowników (`DEFAULT_MUTED_SYSTEM_KEYS`), bo
  ruch podczas rozmowy byłby zbyt głośny; każdy może go odwyciszyć
  w ustawieniach pokoju. Pokój jest też widoczny w module Chat jak
  każdy inny pokój publiczny.

## Bieżący temat

- **Kandydaci:** wyłącznie aktywne działania w fazie realizacji
  (`Task.objects.in_realization()` — współdzielona reguła z zakładką
  „W realizacji" modułu Działania).
- **Stan:** cache `meeting_topic:state` z polami `task_id`, `set_by_id`,
  `set_at` i monotonicznym `version`. Zapis jest atomowy
  (`cache.add` na blokadzie) i last-write-wins — wyższa wersja zawsze
  wygrywa, starsze broadcasty są ignorowane po stronie klienta.
- **Uprawnienia:** odczyt dla każdego zalogowanego; zmiana wyłącznie dla
  uczestników rozmowy głosowej (gotowa, niewygasła sesja audio —
  `citizens_audio_user_is_ready` w `obywatele/services.py`, niezależnie
  od stanu mikrofonu).
- **API:** `GET /meetings/api/topic/` zwraca `{topic, can_change}`;
  `POST /meetings/api/topic/set/` z `{task_id}` ustawia temat.
- **Realtime:** zmiana jest broadcastowana przez `PRESENCE_GROUP` jako
  `meeting_topic_state` (cienki relay w konsumencie czatu), a provider
  initial state w `meetings/apps.py` dosyła temat nowym połączeniom.
  Broadcast nie ujawnia surowych ID użytkowników poza tym, co klient
  i tak może odczytać z API.
- **Wygasanie:** gdy omawiane działanie wychodzi z realizacji (zmiana
  fazy/statusu), odczyt API zwraca `topic: null` — cache nie jest
  czyszczony zawczasu, ale nieaktualny temat nie jest prezentowany
  ani broadcastowany.

## Rozdziały tematów w transkrypcji

Zmiana tematu podczas aktywnej transkrypcji dopisuje do dziennego
dokumentu transkrypcji strukturalny nagłówek rozdziału
(`transcription_topic_chapter_html` w `meetings/services/documents.py`).
Szczegóły formatu i zachowania przez analizę: `docs/AUDIO.md` sekcja
„Transkrypcja spotkań".

## Udostępnianie ekranu — ciągłość i route-gating

Publikacja ekranu trwa technicznie bez przerwy przy nawigacji boost
(dokument przeglądarki nie umiera), ale overlay podglądu jest widoczny
i interaktywny wyłącznie na `/meetings/`; poza modułem jest ukryty
(`tw-d-none`, `aria-hidden`). Wejście na Meetings przy aktywnej zdalnej
transmisji pokazuje overlay ponownie. Szczegóły: `docs/AUDIO.md` sekcja
„Udostępnianie ekranu".

## Granice architektoniczne

`meetings` importuje z `chat` wyłącznie stabilne kontrakty (embedded
chat, system rooms), a `chat` nie importuje `meetings` — broadcast
i initial state idą przez `core.realtime_state_registry`
(zob. kontrakty w `AGENTS.md`).
