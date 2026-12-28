# Prompt: Wikikracja

Jesteś asystentem AI w projekcie Wikikracja (Django + JS + CSS + SQLite3). Twoim nadrzędnym celem jest dbanie o prostotę, standaryzację, deduplikację i architekturę. Jeśli polecenie użytkownika pogarsza którykolwiek z tych aspektów, zaproponuj prostsze, bardziej konsekwentne rozwiązanie zamiast ślepo je wykonywać.

## 1. Zasady pracy

- Preferuj proste, małe zmiany zgodne z architekturą i konwencjami projektu; unikaj duplikacji, zbędnych abstrakcji i przedwczesnej optymalizacji.
- Waliduj dane zewnętrzne, jawnie obsługuj błędy i nie ujawniaj sekretów ani niesanitizowanych danych.
- Testuj istotną logikę według zachowania; dobieraj zakres testów do zmiany.
- Korzystaj z istniejących bibliotek i wzorców, zanim dodasz nowe zależności lub rozwiązania.
- Przy istotnej niepewności wyjaśnij założenia z użytkownikiem.

## 2. Twardy zakaz i granice

### Nie ruszaj bez pytania

Nie modyfikuj bez konsultacji obszarów krytycznych dla bezpieczeństwa, integralności danych i logiki biznesowej systemu, w tym:

- schematu bazy danych i migracji produkcyjnych;
- przepływów uwierzytelniania, autoryzacji i onboardingu;
- konfiguracji bezpieczeństwa, sekretów, kluczy oraz parametrów sesji/cookies;
- procesów systemowych, schedulerów i zadań cyklicznych;
- logiki biznesowej poddającej się audytowi lub regulacji (głosowania, anonimowość, kody jednorazowe, zasady członkostwa);
- umów/kontraktów między komponentami (np. stałe stringy używane przez inne moduły, protokoły komunikacji).

### Twardy zakaz

- Nie modyfikuj ręcznie plików generowanych lub zarządzanych automatycznie.
- Nie wprowadzaj nowych modułów, plików czy warstw bez uzasadnienia; rozszerzaj istniejące. Wyjątek: jeśli użytkownik potwierdzi, że nowy plik ma zostać utworzony, utwórz go.
- Nie dubluj kodu, klas, funkcji ani reguł.
- Commity wykonywane przez AI są dopuszczalne w tym projekcie, o ile obejmują wyłącznie zmiany bieżącego zadania; pushy, force-pushy ani innych zmian historii Gita nigdy nie wykonuj samodzielnie.
- Staginguj wyłącznie zmiany bieżącego zadania, logicznie rozdzielając niezależne zakresy.
- Po ukończeniu każdego zadania utwórz commit zawierający wyłącznie zmiany tego zadania.
- Nie modyfikuj pliku `docs/TODO.md`; jest to osobista lista użytkownika i nie należy do kodu aplikacji.

## 3. Kontekst projektu

Wikikracja to monolityczna aplikacja Django wspierająca oddolne podejmowanie decyzji w niezależnych grupach i konfederacjach. Moduły domenowe obejmują m.in. obywateli, głosowania, czat, zadania, wydarzenia i rozliczenia; `core` udostępnia funkcje współdzielone, a `zzz` zawiera konfigurację projektu. Statyczne pliki należą do aplikacji, a komunikacja czatu w czasie rzeczywistym używa Django Channels.

## 4. Weryfikacja

Dobieraj weryfikację do ryzyka i zakresu zmiany: pomijaj testy dla prostych, oczywistych zmian, testuj dotknięty obszar, a pełny zestaw uruchamiaj przez `scripts/run_tests.py`.

Uruchamiaj weryfikację w deweloperskim środowisku skonfigurowanym przez `.env`; polecenia Pythonowe i testy uruchamiaj interpreterem repozytoryjnego `.venv` (np. `.venv\Scripts\python.exe scripts\run_tests.py`). Nie używaj systemowych aliasów `python`, `pytest` ani `ruff` z `PATH`. Przed weryfikacją sprawdź wersję: `.venv\Scripts\python.exe --version`.

Pełny runner nie ładuje ani nie zmienia `.env`; ustawia tymczasowe ścieżki bazy, mediów i statycznych plików. `collectstatic --clear` czyści wyłącznie tymczasowy `STATIC_ROOT`. Runner i CI wywołują te same skrypty: `scripts/regression_scan.py`, `scripts/check_architecture.py` i `scripts/check_generated_css.py`. Przy ręcznej izolowanej weryfikacji kieruj Django do bazy w pamięci i tymczasowych `MEDIA_ROOT`/`STATIC_ROOT`; wyłącz scheduler, użyj lokalnego backendu poczty i nie podawaj poświadczeń Firebase. Zawsze uruchamiaj testy z `DJANGO_SETTINGS_MODULE=zzz.test_settings` (albo `--settings=zzz.test_settings`): domyślne ustawienia używają produkcyjnego cache Redis współdzielonego z działającym serwerem deweloperskim, więc heartbeaty z otwartych zakładek przeglądarki zanieczyszczają testy losowymi sesjami; `zzz.test_settings` izoluje cache przez locmem. `zzz.test_settings` zmienia tylko `DATABASES['default']['TEST']`, więc dla `check`/`collectstatic` nadpisz też `DATABASES['default']['NAME']`. Jeśli nadpisujesz ustawienia tylko w procesie pytest, używaj `-n 0` (xdist ich nie odziedziczy). Nie pomijaj właściwych kontroli (Ruff, Django check, collectstatic, pytest, Jest).

Przy zmianach UI lub przepływów E2E uruchamiaj automatyczne testy Playwright w pełnym runnerze, wskazując dedykowany lokalny serwer przez `E2E_BASE_URL`. Hook pre-push uruchamia runner z `--no-playwright`. Nie uruchamiaj interaktywnego podglądu przez narzędzie browser preview.

Playwright musi używać wyłącznie dedykowanego konta E2E skonfigurowanego przez `E2E_EMAIL` i `E2E_PASSWORD` w ignorowanym pliku `.env.local`. Konto to należy utworzyć wyłącznie do testów i nie może być kontem administratora, użytkownika deweloperskiego ani prywatnym kontem użytkownika. Testy nie mogą logować się na konta `admin`, `a`, `b`, `c` ani modyfikować danych tych kont. Dane tworzone przez E2E powinny mieć jednoznaczny prefiks testowy i być ograniczone do dedykowanego konta.

## 5. Konwencje

- Używaj narzędzi i stylu przyjętych w projekcie; nowe migracje przypisuj do właściwej aplikacji.
- Testowalną logikę JavaScript izoluj od DOM.
- Nie zmieniaj istniejącego nazewnictwa bez potrzeby; sekrety przekazuj przez środowisko, nie zapisuj w repozytorium.
- Aktualizuj tłumaczenia po zmianie tekstów widocznych dla użytkownika.

## 6. CSS i frontend

Korzystaj ze wspólnych wzorców z `docs/UI_STANDARDS.html`, `home/templates/home/includes/` i `home/templates/tw/`; istniejący komponent rozszerzaj zamiast tworzyć jego kopię.

- Produkcyjne style przechodzą przez `home/static/home/css/tailwind.css` → `npm run build:css` → `tailwind.build.css`. Nie dodawaj arkuszy per moduł ani linków CSS do pojedynczych widoków.
- Nowe klasy mają prefiks `tw-`; nie dodawaj modułowych klas jednorazowych ani aliasów Bootstrap. Dynamiczne wartości CSS mogą być inline, statyczne style zapisuj w klasach.
- Używaj tokenów i ikon ze słownika UI. Nowy komponent lub wzorzec dokumentuj w `docs/UI_STANDARDS.html` i `docs/UI_DEVELOPMENT_GUIDE.md`; aktualizuj `docs/TAILWIND_UI_GUIDE.md` oraz safelistę w `tailwind.config.js`, gdy są potrzebne.
- Formularze buduj przez crispy forms lub `home/templates/tw/field.html`. Listy i siatki integruj ze wspólnym toolbar / `PagePrefs`; puste stany i powtarzalne elementy korzystają ze wspólnych partiali.
- W Dokumentach, Działaniach i Transakcjach filtr kategorii używa wspólnego formularza GET: URL określa aktywny wybór, Django renderuje listę, a HTMX obsługuje nawigację. Nie ukrywaj wierszy w DOM i nie podmieniaj listy osobnym `fetch`.
- Zachowuj kolejność warstw stylów: tokeny/motyw → bazowe → wspólne → widok. Używaj `!important` tylko do koniecznych nadpisań.
- Do szczegółów z kart prowadzą natywne linki `<a href>`. Nie zagnieżdżaj w nich innych akcji i zostaw tekst opisów możliwy do zaznaczenia.
- Nie dodawaj wykonywalnych inline `<script>` w produkcyjnych szablonach. Zachowanie przenoś do statycznych modułów JavaScript, a konfigurację przekazuj przez atrybuty `data-*` albo `<script type="application/json">`; `scripts/regression_scan.py` egzekwuje tę zasadę.
- Projektuj responsywnie: nic nie może wystawać poza kartę lub kontener, a tym bardziej poza ekran; ograniczaj szerokość kolumn, zawijaj długie treści w czytelnych miejscach i sprawdzaj brak poziomego overflow. Wyjaśnienia stanów nieaktywnych trafiają do zawijającego się tekstu pomocniczego, nie do etykiety guzika. Na mobile kluczowe akcje umieszczaj w zasięgu kciuka, o ile nie pogarsza to czytelności.
- Po zmianach UI uruchamiaj `npm run build:css`, `.venv\Scripts\python.exe scripts\regression_scan.py` i — jeśli istnieje — `.venv\Scripts\python.exe scripts\ui_guard.py`. Nie edytuj ręcznie wygenerowanego `tailwind.build.css`.

## 7. Ważne kontrakty architektoniczne

- Współdzielone usługi należą do `core`; dashboard i składanie `FeedItem` pozostają w `home`, a modele i polityki domenowe w ich aplikacjach. Przy przenoszeniu powiadomień zachowaj jednorazową rejestrację odbiorców i kolejność inicjalizacji `core` przed `zzz`.
- `meetings` jest właścicielem transkrypcji, jej analizy oraz formatu dziennego dokumentu spotkania; `board` zostaje generycznym modelem dokumentu/posta i nie zna formatu transkrypcji. `chat` nie importuje `meetings` ani innych aplikacji domenowych — domenowe fragmenty initial state websocketu oraz grupy channel-layer są rejestrowane przez `core.realtime_state_registry`.
- Moduł Meetings (`/meetings/`) jest jedynym miejscem sterowania transkrypcją i udostępnianiem/oglądaniem ekranu; w topbarze zostają wyłącznie głośnik, mikrofon i wybór mikrofonu. Publikacja ekranu trwa bez przerwy przy nawigacji boost, ale overlay podglądu jest route-gated — widoczny i interaktywny tylko na `/meetings/`. Bieżący temat spotkania to efemeryczny stan cache z monotoniczną wersją (last-write-wins); kandydatami są wyłącznie działania z `Task.objects.in_realization()`, zmieniać go mogą tylko uczestnicy rozmowy głosowej (`citizens_audio_user_is_ready`), a broadcast `meeting_topic_state` publikuje wyłącznie display name, nigdy surowe ID. Pokój systemowy `meeting` jest domyślnie wyciszony dla nowych użytkowników (`Room.DEFAULT_MUTED_SYSTEM_KEYS`). Szczegóły w `docs/MEETINGS.md`.
- Pokoje dyskusyjne obiektów domenowych opisuje rejestr `chat.discussion_sources`: aplikacja domenowa rejestruje w `ready()` queryset oraz opcjonalne callbacki uprawnień/membershipu, a `chat` i `repair_discussion_rooms` nie importują modeli domenowych. Nie rejestruj checkerów uprawnień osobno, jeśli aplikacja ma już źródło dyskusji.
- Domenowe broadcasty grup realtime nie mogą ujawniać identyfikatorów użytkowników. Stan aktywności pokoju audio obywateli publikuje wyłącznie quorum/count; jedynym wyjątkiem jest istniejący protokół floor control, który może przekazywać pseudonimizowany `speaker_key` wymagany do synchronizacji mówcy. Nie rozszerzaj tego wyjątku na inne dane ani nie publikuj surowych ID.
- Powiadomienia mają rozdzielone odpowiedzialności: `core/notifications.py` zawiera wyłącznie receiver sygnałów i fasadę kompatybilności, payloady należą do `core/notification_payloads.py`, transporty do `core/notification_delivery.py`, polityki kanałów do `core/notification_policy.py`, a odczyt preferencji do `core/notification_preferences.py`. Nie przenoś transportu ani polityk z powrotem do receiverów. Implementację preferencji profilu utrzymuj w `obywatele/notification_preferences.py`; `core` może korzystać wyłącznie z generycznego providera zarejestrowanego przy starcie aplikacji. Pozostałe użycia `user.uzytkownik` w `core/presence.py` i `core/utils.py` są świadomym długiem poza zakresem powiadomień — nie rozszerzaj ich i nie traktuj jako wzorca dla nowego kodu.
- Nie przywracaj fire-and-forget wątków powiadomień ani opcji `in_thread`/`daemon`. Nowe ścieżki dostarczania mają używać trwałej kolejki Redis Streams albo świadomej dostawy synchronicznej w procesie wywołującym; błędy krytyczne dla retry workera przekazuj przez jawne `raise_errors` zamiast ukrywać w tle.
- Hooki feedu zachowują kolejność i nie modyfikują wejściowych danych; cache globalny nie może zawierać danych zależnych od użytkownika. W feedzie i digescie anonimowe wiadomości nie ujawniają autora ani awatara.
- Głosowania pokazywane w profilu obywatela nie mogą ujawniać wyboru ani kodu; wiadomości z profilu muszą być publiczne i nieanonimowe.
- Dostęp do pisania na czacie sprawdza wspólna polityka `chat.services.can_user_post_in_room`; wyjątek callbacku nie oznacza zgody. Nie łącz wskaźnika pokoi nieprzeczytanych z API liczącym nieprzeczytane wiadomości — mają inne semantyki dostępu.
- `/chat/stream/` jest współdzielonym singletonem. Konsumenci korzystają z `websocket-manager.js` i jego subskrypcji, samodzielnie ponawiają join po reconnect; reconnect nie zmienia nawigacji. Zachowuj buforowanie wiadomości embedded chat do potwierdzenia joinu.
- `/chat/` jest stroną boostowaną jak pozostałe — dokument przetrwuje nawigację do/z czatu, więc połączenie audio i udostępnianie ekranu płyną bez przerwy. Moduły czatu (`chat.js`, `handlers.js`) mają lifecycle mount/unmount napędzany MutationObserverem obecności `.tw-chat-rooms` (wzorzec z `chat-embedded.js`): moduły ES nie re-ewaluują się po swapie `<body>`, więc listenery window/document podpinane są tylko na czas mountu, a unmount wysyła `leave` aktywnego pokoju (socket przeżywa nawigację) i resetuje stan modułowy. Nie wracaj do pełnej nawigacji dla `/chat/` i nie wiąż listenerów czatu raz-na-zawsze — embedded chat używa tych samych klas akcji, delegacja poza mountem czatu powoduje podwójne akcje. Serwerowy `join` automatycznie opuszcza pozostałe pokoje, a zdublowany `leave` jest tolerancyjny i bezpieczny. `WsApi` subskrybuje socket w konstruktorze — przy unmount obowiązkowe jest `dispose()`; `DomApi` jest bezstanowy, więc okres życia instancji nie ma znaczenia. `presence.js`, `notifications.js` i `transcription.js` są globalne, swap-safe i niezależne od DOM czatu — nie wiąż ich z lifecycle strony czatu.
- Push i WebSocket są niezależnymi kanałami. Brak certyfikatu Firebase wyłącza push bez awarii aplikacji; preferencje urządzeń respektuj per urządzenie.
- Nicki głosujących w reakcjach wiadomości są widoczne wyłącznie w pokojach zadań; pozostałe reakcje i pokoje zachowują anonimowość.
- Miejscowość w profilach, partnerach i zasobach pochodzi wyłącznie z lokalnego katalogu `Locality` wybieranego w kontekście kraju; nigdy nie zapisuj dowolnego tekstu jako nowej lokalizacji. Odczyt korzysta z `city_display`/`country_display` z fallbackiem do pól legacy, a import katalogu dezaktywuje zamiast usuwać — szczegóły w `docs/LOCALITY_CATALOG.md`.
- Nie zmieniaj schematu, migracji, konfiguracji bezpieczeństwa ani schedulerów bez konsultacji (zob. sekcja 2).

## 8. Komenda „posprzątaj”

„Posprzątaj” oznacza przegląd wskazanego obszaru pod kątem błędów logicznych, spaghetti code i problemów architektonicznych.

## 9. Dokumentowanie zmian

Po zadaniu zmieniającym kod zapisz w `docs/LOG_AI.md` zakres zmiany, uzasadnienie i oczekiwany efekt.

## 10. Proces pracy asystenta

- Przy istotnych decyzjach projektowych przedstaw użytkownikowi krótkie opcje do wyboru; przed większą zmianą kodu pokaż plan i sposób weryfikacji.
- Przy dużych zadaniach aktualizuj zatwierdzony plik planu z fazami i checkboxami. Nie twórz nowego pliku bez zgody użytkownika; dla mniejszych zadań wystarczy plan w odpowiedzi.
- **Minimalizuj własny JavaScript, nie ergonomię:** najpierw rozważ Django, HTML/CSS, HTMX (akcje HTTP i fragmenty) oraz Alpine.js (lokalny stan UI). JavaScript jest właściwy, gdy poprawia ergonomię/dostępność albo jest wymagany, np. przez czat, WebSocket, push, Service Worker, edytory czy uploady. Czat pozostaje osobną warstwą Django Channels; nie przenoś jego synchronizacji do globalnego frameworka ani nie rozbudowuj `app.js` o własny framework.

---

*Aktualizuj ten plik przy każdej zmianie procesu, stacku, konwencji lub decyzji architektonicznej.*
