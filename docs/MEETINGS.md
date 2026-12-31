# Moduł Meetings

Moduł `meetings` jest centrum roboczym spotkania grupowego: gromadzi w
jednym miejscu bieżący temat rozmowy, sterowanie mediami (transkrypcja,
udostępnianie i oglądanie ekranu) oraz czat spotkania do przekazywania
linków i notatek. Spotkanie nie jest osobnym obiektem w bazie — v1 opiera
się na istniejącym globalnym pokoju audio obywateli, a stan efemeryczny
żyje w cache.

## Strona `/meetings/`

Układ dwukolumnowy włącza się od breakpointu xl (1200 px): lewa, szersza
kolumna mieści kolejno sterowanie spotkaniem, aktualny temat, działania
w realizacji i uczestników rozmowy głosowej; prawa kolumna to wyłącznie
czat spotkania (embedded z `flush` i `tall`). Poniżej xl wszystko układa
się w jedną kolumnę, a czat renderuje na pełnej szerokości pod kartami.

- **Aktualny temat** — karta z omawianym działaniem (tytuł, autor zmiany,
  czas zmiany, link do działania) oraz lista aktywnych działań
  w realizacji z przyciskami „Omów teraz".
- **Sterowanie spotkaniem** — przełącznik transkrypcji, przycisk
  udostępniania ekranu i wskaźnik oglądania ekranu. Te kontrolki
  występują wyłącznie tutaj; w topbarze zostają tylko głośnik
  (dołączanie do rozmowy), mikrofon i wybór mikrofonu.
- **Uczestnicy rozmowy głosowej** — panel pokazujący, kto słucha, kto ma
  włączony mikrofon i kto aktualnie ma głos (floor). Mówca jest wyróżniony
  wierszem w kolorze sukcesu i badgem „ma głos", żeby wszyscy widzieli,
  kto przemawia. Szczegóły poniżej.
- **Czat spotkania** — embedded chat pokoju systemowego `meeting`
  (publiczny, tworzony przez `ensure_system_rooms`). Pokój jest domyślnie
  wyciszony dla nowych użytkowników (`DEFAULT_MUTED_SYSTEM_KEYS`), bo
  ruch podczas rozmowy byłby zbyt głośny; każdy może go odwyciszyć
  w ustawieniach pokoju. Pokój jest też widoczny w module Chat jak
  każdy inny pokój publiczny.

## Bieżący temat

- **Kandydaci:** wyłącznie aktywne działania w fazie realizacji
  (`Task.objects.in_realization()` — współdzielona reguła z zakładką
  „W realizacji" modułu Działania). Przycisk przy aktualnie omawianym
  działaniu zmienia się w akcję zakończenia omawiania; to ten sam przełącznik.
- **Stan:** cache `meeting_topic:state` z polami `task_id`, `set_by_id`,
  `set_at` i monotonicznym `version`. Po wyczyszczeniu tematu cache przechowuje
  tombstone z samą wersją, aby opóźniony broadcast nie przywrócił starego
  tematu. Zapis jest atomowy (`cache.add` na blokadzie) i last-write-wins —
  wyższa wersja zawsze wygrywa, starsze broadcasty są ignorowane po stronie
  klienta.
- **Uprawnienia:** odczyt dla każdego zalogowanego; zmiana wyłącznie dla
  uczestników rozmowy głosowej (gotowa, niewygasła sesja audio —
  `citizens_audio_user_is_ready` w `obywatele/services.py`, niezależnie
  od stanu mikrofonu).
- **API:** `GET /meetings/api/topic/` zwraca `{topic, version, can_change}`;
  `POST /meetings/api/topic/set/` z `{task_id}` ustawia temat, a
  `POST /meetings/api/topic/clear/` czyści temat. Oba zapisy są dostępne
  wyłącznie dla uczestników bieżącej rozmowy głosowej.
- **Realtime:** zmiana jest broadcastowana przez `PRESENCE_GROUP` jako
  `meeting_topic_state` z tematem i wersją (cienki relay w konsumencie czatu),
  a provider initial state w `meetings/apps.py` dosyła temat i wersję nowym
  połączeniom.
  Broadcast nie ujawnia surowych ID użytkowników poza tym, co klient
  i tak może odczytać z API.
- **Wygasanie:** gdy omawiane działanie wychodzi z realizacji (zmiana
  fazy/statusu), odczyt API zwraca `topic: null` — cache nie jest
  czyszczony zawczasu, ale nieaktualny temat nie jest prezentowany
  ani broadcastowany.

## Uczestnicy rozmowy głosowej

- **Źródło danych:** gotowe sesje audio (`{room}:ready-sessions`) scalane
  per użytkownik przez `citizens_audio_participants` w
  `obywatele/services.py` (mikrofon włączony, gdy któraś sesja publikuje
  otwarty mikrofon — to intencja użytkownika, nie stan zdławienia floor)
  oraz stan floor z `get_citizens_audio_floor_state`. Moduł meetings nie
  posiada stanu głosowego — tylko go projektuje.
- **API:** `GET /meetings/api/presence/` zwraca `{participants}` z polami
  `presence_key` (pseudonim), `display_name`, `microphone_enabled`,
  `is_floor`, `is_self`. Sortowanie serwerowe: mówca, potem włączone
  mikrofony alfabetycznie, potem słuchający. Surowe ID użytkowników nie
  opuszczają serwera.
- **Prywatność:** nazwy uczestników nie jeżdżą broadcastem websocketu —
  realtime pozostaje pseudonimizowany zgodnie z kontraktem w `AGENTS.md`.
  Klient odświeża panel przez REST, gdy globalny poller presence publikuje
  zdarzenia DOM `wk:citizens-audio-presence`/`wk:citizens-audio-floor`
  (co kilka sekund i przy każdej zmianie stanu) — bez nowej infrastruktury
  realtime. Zobaczność nazw słuchających nie jest nowym ujawnieniem: te
  same osoby są już oznaczone znacznikami głosowymi na liście obywateli
  i widoczne po imieniu w samym pokoju LiveKit.
- **Prezentacja:** cztery stany ikony mikrofonu i wyróżnienie mówcy —
  udokumentowane w `docs/UI_STANDARDS.html` sekcja 23.

## Lokalna transkrypcja spotkania

- Rozpoznawanie działa w przeglądarce przez TinyASR/WASM i polski model; przy
  pierwszym użyciu pobierane jest około 35 MB artefaktów, potem przeglądarka
  może używać Cache API. Wymagany jest bezpieczny kontekst (HTTPS albo
  localhost), WebAssembly i AudioWorklet.
- Model dostaje wyłącznie ścieżkę mikrofonu lokalnego użytkownika. Klient
  `citizens_list.js` udostępnia ją modułowi Meetings tylko wtedy, gdy użytkownik
  ma floor; przy utracie floor, wyciszeniu lub rozłączeniu rozpoznawanie jest
  zatrzymywane. Zdalne ścieżki LiveKit nie są źródłem transkrypcji.
- Audio nie jest dodatkowo wysyłane do endpointu transkrypcji ani zapisywane
  jako segment WAV; zwykły strumień rozmowy LiveKit pozostaje bez zmian. Do
  `POST /meetings/api/transcription/text/` trafia wyłącznie tekst. Serwer
  sprawdza własny stan floor (konto + ważność lease) przed dopisaniem wpisu do
  dziennego dokumentu, odrzuca wypowiedź użytkownika bez floor lub po przejęciu
  floor przez inną osobę i pomija puste wyniki.
- Tekst jest kończony i wysyłany przy segmentacji około 30 s oraz przy końcu
  posiadania floor. Serwer przyjmuje spóźnione domknięcie przez krótki okres
  po zwolnieniu floor, aby nie zgubić ostatniej wypowiedzi; aktualny floor innej
  osoby zawsze blokuje taki wpis.
- TinyASR i model Telegrama są przypięte do wersji upstream; użyty TinyASR jest
  na Apache-2.0, a Silero VAD na MIT. Implementacja rozpoznawania i pobierania
  jest współdzielona z dyktowaniem czatu (`common/js/tinyasr.js`).
- Jakość polskiej transkrypcji zależy od TinyASR i warunków nagrania. Segmenty
  są kończone co około 30 s, więc granica segmentu może uciąć część wypowiedzi;
  nakładanie segmentów nie jest obecnie stosowane.
- **Propozycja do rozważenia (niewdrożona):** po obserwacjach z rzeczywistych
  spotkań rozważyć usunięcie sztywnej rotacji co 30 s. Tekst mógłby być
  wysyłany po zdarzeniach `commit` TinyASR, a sesja kończona dopiero przy
  utracie floor lub wyłączeniu transkrypcji. TinyASR sam wykrywa pauzy i końce
  wypowiedzi, więc takie podejście powinno zmniejszyć ryzyko rozcięcia słowa
  albo zdania. Przed decyzją trzeba sprawdzić w praktyce opóźnienie, jakość
  rozpoznawania, stabilność długich sesji i częstotliwość problemów na
  obecnych granicach segmentów.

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

W trybie pełnoekranowym oglądający mogą powiększyć udostępniany obraz
gestem szczypania, a następnie przesuwać kadr jednym palcem. Zoom jest
lokalny dla kafelka oglądającego, ograniczony do 4× i resetowany po
opuszczeniu pełnego ekranu; nie zmienia jakości ani obrazu u prezentującego.

## Granice architektoniczne

`meetings` importuje z `chat` wyłącznie stabilne kontrakty (embedded
chat, system rooms), a `chat` nie importuje `meetings` — broadcast
i initial state idą przez `core.realtime_state_registry`
(zob. kontrakty w `AGENTS.md`).
