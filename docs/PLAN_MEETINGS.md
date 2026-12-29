# Plan modułu Meetings

Data utworzenia: 2026-12-22  
Aktualizacja: 2026-12-27 — zakres planu zakończony
Status: ARCHIWALNY — zrealizowany 2026-12-23

> Plan pozostaje zapisem decyzji i wdrożenia. Bieżące kontrakty modułu opisują `AGENTS.md` i `docs/MEETINGS.md`.

Dokument uzupełnia `docs/PLAN_PORZADKOWANIA_ARCHITEKTURY.md`, szczególnie Fazę 1 zakładającą moduł `meetings` dla transkrypcji i analizy spotkań. Nie zastępuje tamtego planu; doprecyzowuje zakres produktowy modułu Meetings.

## 1. Ustalenia z użytkownikiem

- Pierwsza wersja obsługuje **jedno wspólne, bieżące spotkanie grupy** — nadbudowę nad istniejącą globalną rozmową głosową LiveKit, a nie wiele planowanych spotkań.
- Czat tekstowy spotkania ma być **dedykowanym pokojem systemowym** istniejącego czatu, osadzonym w module Meetings. Może być też widoczny w module Chat jak inne pokoje systemowe.
- W górnej belce zostają: głośnik, mikrofon i dropdown wyboru mikrofonu. Transkrypcja, udostępnianie ekranu i pokazywanie ekranu mają być dostępne wyłącznie w module Meetings.
- Aktualnie omawiane działanie ma nie tylko organizować uwagę uczestników, ale też tworzyć właściwy **rozdział w pliku transkrypcji**.

## 2. Cel i zakres v1

Meetings ma zostać stroną roboczą bieżącego spotkania grupy. Uczestnik powinien w jednym miejscu:

1. widzieć aktualnie omawiane działanie;
2. przełączyć omawiane działanie na inne działanie z zakładki Działania → W realizacji;
3. korzystać z czatu tekstowego do przekazywania linków i krótkich wiadomości;
4. włączać transkrypcję;
5. udostępniać ekran i oglądać ekran innego uczestnika;
6. nadal sterować podstawowym głośnikiem i mikrofonem z górnej belki, bez względu na aktualną stronę.

### Poza zakresem v1

- Planowanie spotkań, wiele równoległych spotkań, zaproszenia i lista uczestników jako osobne encje.
- Zmiana schematu bazy, migracje produkcyjne i trwała historia zmian tematu.
- Zmiana semantyki pokoju LiveKit, kworum, floor control, media ownership ani polityki mikrofonu.
- Przenoszenie całej infrastruktury audio z `obywatele` do `meetings`; v1 integruje się z istniejącą infrastrukturą przez mały, udokumentowany kontrakt.
- Zmiana formatu websocketowych komunikatów transkrypcji i istniejących cache keys używanych przez otwarte sesje przeglądarek.

## 3. Rekomendowane decyzje architektoniczne

### 3.1 Moduł bez własnych modeli w v1

`meetings` powstaje jako aplikacja Django bez modeli i bez migracji. Wynika to z zakresu „jedno bieżące spotkanie”:

- bieżący temat jest stanem operacyjnym spotkania, nie audytowanym zapisem biznesowym;
- trwałym śladem zmiany tematu ma być rozdział w dokumencie transkrypcji;
- systemowy pokój czatu korzysta z istniejącego schematu `chat.Room`.

Dlatego stan bieżącego tematu trzymamy w cache, analogicznie do stanu transkrypcji i sesji audio. Jeżeli po wdrożeniu okaże się potrzebna historia wszystkich przełączeń albo audyt, dopiero wtedy rozważymy osobny model `MeetingTopicEvent` — jako osobną, skonsultowaną zmianę schematu.

### 3.2 Meetings jako właściciel domeny spotkania

Zgodnie z planem porządkowania architektury do `meetings` przenosimy:

- usługę transkrypcji z `core/services/transcription.py`;
- analizę transkrypcji z `core/services/transcription_analysis.py`;
- format dziennego dokumentu transkrypcji z `board/services.py`;
- command `analyze_transcription`;
- endpointy transkrypcji z `chat/views.py`;
- frontend transkrypcji z `chat/static/chat/js/transcription.js`.

`board` zostaje właścicielem generycznego dokumentu/posta, ale nie zna formatu rozdziałów ani wpisów transkrypcji. `chat` zostaje platformą komunikacyjną i nie importuje `meetings`.

**Stan na 2026-12-23: zrealizowane** — wszystkie powyższe elementy są już w `meetings` (zob. Faza 1). Pozostały do zbudowania: strona modułu, czat spotkania, bieżący temat, przeniesienie kontrolek i rozdziały transkrypcji.

### 3.3 Bieżący temat: cache plus walidacja względem Działań

Roboczy kontrakt stanu w cache:

```json
{
  "task_id": 123,
  "set_by_id": 7,
  "set_at": "2026-12-22T12:34:56+00:00",
  "version": 42
}
```

Zasady:

- źródłem kandydatów jest wyłącznie `Task` o `status=active` i `phase=realization`; ta sama reguła ma być współdzielona z listą Działania → W realizacji, najlepiej przez metodę queryset albo serwis w `tasks`, żeby nie duplikować warunków;
- zmiana jest „last write wins”, bo wszyscy uczestnicy są równouprawnieni; serwerowa mutacja cache musi być atomowa, a `version`/`set_at` pozwala klientom odrzucić stare komunikaty;
- przełączać temat może tylko uczestnik bieżącej rozmowy głosowej — osoba z aktywną sesją gotowości, niezależnie od tego, czy ma włączony mikrofon;
- każdy zalogowany członek może odczytać aktualny temat;
- gdy działanie przestanie być aktywne albo wróci do fazy propozycji, temat jest czyszczony walidacyjnie przy odczycie, a także po zapisie `Task` zmieniającym status lub fazę;
- restart cache może wyczyścić bieżący temat; jest to akceptowalne dla stanu efemerycznego, a trwały zapis pozostaje w transkrypcji.

### 3.4 Rozdziały transkrypcji

Dokument transkrypcji pozostaje dzienny (`transkrypcje-YYYY-MM-DD`). Rozdział jest liniowym nagłówkiem w dokumencie, generowanym wyłącznie serwerowo, np.:

```html
<h2 data-transcription-topic="1" data-task-id="123">[12:35] Temat: Tytuł działania</h2>
```

Kolejne wpisy mowy po tym nagłówku należą do rozdziału aż do następnego nagłówka tematu. Sekcja analizy nadal pozostaje na końcu dokumentu.

Reguły zapisu:

- zmiana tematu zapisuje nagłówek tylko wtedy, gdy transkrypcja jest aktywna;
- włączenie transkrypcji zapisuje nagłówek bieżącego tematu, jeśli temat jest ustawiony;
- zmiany tematu przy wyłączonej transkrypcji nie tworzą pustych rozdziałów; przy późniejszym włączeniu zapisujemy aktualny, nie historyczne przełączenia;
- bezpośrednie powtórzenie tego samego tematu nie tworzy duplikatu nagłówka; powrót do wcześniejszego tematu po innym rozdziale tworzy nowy rozdział chronologiczny;
- nagłówek zawiera snapshot tytułu z momentu rozpoczęcia rozdziału; późniejsza zmiana tytułu działania nie zmienia historii;
- nagłówki są danymi strukturalnymi: parser i wygładzanie transkrypcji nie mogą ich usuwać ani przepisywać, a analiza może używać ich jako kontekstu;
- istniejące dokumenty bez rozdziałów pozostają obsługiwane bez migracji danych.

### 3.5 Systemowy pokój czatu

Dodajemy pokój systemowy o stabilnym kluczu roboczym `meeting` i tytule roboczym „Spotkanie”:

- tworzony przez istniejący mechanizm `ensure_system_rooms`;
- publiczny w obrębie grupy, protected, z membership synchronizowanym tak jak pozostałe pokoje systemowe;
- osadzony w Meetings przez istniejący partial `chat/_embedded_chat.html`;
- widoczny także w module Chat, zgodnie z decyzją użytkownika;
- rekomendacja: domyślnie wyciszony dla nowych użytkowników, ponieważ wiadomości z trwającego spotkania nie powinny zasypywać powiadomieniami osób spoza spotkania; uczestnik piszący w pokoju nadal włącza powiadomienia zgodnie z obecną regułą czatu.

Nie tworzymy osobnej warstwy wiadomości ani duplikatu czatu. Linki są obsługiwane przez istniejącą sanitizację i linkowanie wiadomości.

Przejściowo definicja pokoju może zostać dodana tam, gdzie już żyje mechanizm pokoi systemowych, bez importu kodu `meetings` przez `chat`. Jeżeli kolejne moduły zaczną potrzebować własnych pokoi systemowych, wtedy uogólniamy rejestr definicji zamiast tworzyć go przedwcześnie dla jednego przypadku.

### 3.6 Rozdzielenie sterowania mediami od ich UI

To najważniejsze ryzyko techniczne. Obecnie `citizens_list.js` i `transcription.js` zakładają, że przyciski oraz overlay istnieją trwale w `base.html`. Po przeniesieniu kontrolek do strony Meetings ich DOM będzie mountowany i unmountowany przez HTMX.

Dlatego przed przeniesieniem markupu rozdzielamy:

- **globalne kontrolery mediów** — nadal żyją razem z dokumentem, utrzymują LiveKit, mikrofon, udostępnianie, nagrywanie segmentów i stan bez względu na aktualną stronę;
- **montowalne UI kontrolek** — przyciski transkrypcji/udostępniania/oglądania renderowane w Meetings, dynamicznie wiązane przez selektory i synchronizowane po `wk:page-content-loaded` albo równoważnym lifecycle;
- **powierzchnię wideo** — technicznie pozostaje żywa dla ciągłości mediów, ale jest widoczna i interaktywna wyłącznie na stronie Meetings.

W v1 nie projektujemy ponownie geometrii ani zachowania overlayu. Zostaje on overlayem aplikacyjnym z istniejącym przeciąganiem/resize/fullscreen, a nie statycznym elementem siatki strony; zmienia się wyłącznie miejsce, w którym może być pokazany. Dzięki temu nie dublujemy już zatwierdzonego wzorca UI i ograniczamy refaktor do lifecycle oraz route-gatingu.

Nie wolno powielać logiki LiveKit ani tworzyć drugiego kontrolera dla Meetings. Refaktor polega na odwróceniu zależności: kontroler ma stan i udostępnia go UI, zamiast trzymać stan w elementach topbaru.

### 3.7 Udostępnianie ekranu poza stroną Meetings

Rekomendacja: rozpoczęte udostępnianie **nie zatrzymuje się automatycznie** przy wyjściu z Meetings. Przerywanie transmisji przy przypadkowej nawigacji pogorszyłoby ergonomię i cofnęło gwarancje ciągłości dokumentu. Systemowy/przeglądarkowy wskaźnik przechwytywania nadal informuje użytkownika, a po powrocie do Meetings kontrolki ponownie pokazują stan.

Jednocześnie poza Meetings:

- overlay nie jest widoczny;
- wskaźnik „oglądaj ekran” nie istnieje;
- nowa transmisja nie kradnie fokusu ani nie otwiera UI;
- po wejściu do Meetings aktywna zdalna transmisja może otworzyć overlay, chyba że użytkownik świadomie zamknął go w trakcie tego samego epizodu.

Jeżeli użytkownik zdecyduje inaczej, możliwa jest prostsza wersja przerywająca udostępnianie przy wyjściu z modułu, ale rekomendowana jest ciągłość.

## 4. Docelowy układ strony Meetings

### Desktop

- Góra strony: wyraźna karta „Aktualny temat” z tytułem działania, linkiem do szczegółów, osobą która ustawiła temat i czasem zmiany.
- Obok lub pod spodem: lista działań „W realizacji” z akcją ustawienia jako omawiane; aktywne działanie jest wyraźnie oznaczone.
- Panel kontrolek spotkania: transkrypcja, udostępnianie ekranu, pokazywanie ekranu.
- Główna szeroka kolumna: obszar roboczy spotkania z najważniejszymi informacjami; overlay wideo może się pojawiać wyłącznie w kontekście tej strony.
- Prawa lub dolna kolumna: embedded chat.

### Mobile

- Kolejność: aktualny temat → kontrolki → wideo → wybór tematu → chat.
- Kluczowe akcje w zasięgu kciuka, bez poziomego overflow; długie tytuły działań zawijane.
- Udostępnianie ekranu pozostaje ukryte tam, gdzie przeglądarka nie wspiera `getDisplayMedia`; oglądanie nadal działa.

## 5. Kontrakty backendowe

### 5.1 Strona i nawigacja

- `GET /meetings/` — strona modułu, `LoginRequiredMixin`/login required.
- Wpis do `NAVIGATION_ITEMS` z roboczą ikoną `people-group` albo `handshake`.
- Brak osobnych preferencji widoku/listy w v1, jeśli nie będą potrzebne.

### 5.2 API bieżącego tematu

Robocze endpointy:

- `GET /meetings/api/topic/`
- `POST /meetings/api/topic/`

Odpowiedź GET/POST:

```json
{
  "topic": {
    "task_id": 123,
    "title": "Tytuł działania",
    "url": "/tasks/123/",
    "set_by_display_name": "Jan Kowalski",
    "set_at": "2026-12-22T12:34:56+00:00",
    "version": 42
  },
  "can_change": true,
  "room_active": true
}
```

`topic` może być `null`. POST przyjmuje wyłącznie `task_id` działania aktywnego i będącego w realizacji. Błędy:

- `400` — niepoprawne dane albo działanie nie jest już w realizacji;
- `403` — użytkownik nie jest uczestnikiem rozmowy.

Nie zwracamy konfliktu wersji jako błędu użytkownika: semantyka jest świadomie „last write wins”. Wersja służy klientom do odrzucania przestarzałych broadcastów, a serwerowa mutacja cache rozstrzyga wyścigi.

Broadcast websocketowy na singletonie `/chat/stream/`:

```json
{
  "meeting_topic_state": {
    "topic": {"task_id": 123, "title": "Tytuł działania", "url": "/tasks/123/", "set_by_display_name": "Jan Kowalski", "set_at": "...", "version": 42}
  }
}
```

Backend `chat` nie może importować `meetings`. Infrastruktura już istnieje (zrealizowana w Fazie 1) i narzuca wzorzec:

- stan początkowy: `meetings` rejestruje `register_realtime_state_provider('meeting_topic_state', ...)` w `AppConfig.ready()`, analogicznie do `transcription_state`;
- broadcast: `meetings` wysyła `group_send` na `PRESENCE_GROUP` z typem `meeting_topic.state`, a konsument czatu dostaje cienką, generyczną metodę relay `meeting_topic_state` — tak jak dziś `transcription_state` i `citizens_audio_floor_updated`; alternatywnie można zarejestrować własną grupę przez `register_realtime_group_provider`, ale dla jednego globalnego spotkania `PRESENCE_GROUP` jest prostszy i spójny z transkrypcją.

Nie dodajemy żadnej bezpośredniej zależności `chat -> meetings`.

Tytuł działania i nazwa osoby ustawiającej są renderowane jako tekst (`textContent`/escaped template), nie przez `innerHTML`. `url` musi pozostać wewnętrznym adresem wygenerowanym po stronie serwera.

### 5.3 Endpointy transkrypcji

Kanoniczne adresy po przeniesieniu:

- `/meetings/api/transcription/`
- `/meetings/api/transcription/toggle/`
- `/meetings/api/transcription/text/` — JSON tekstu rozpoznanego lokalnie przez TinyASR; serwer sprawdza posiadanie floor.

Przez jedno wydanie zachowujemy `/chat/api/transcription/...` jako cienkie aliasy, żeby otwarte zakładki nie zepsuły się podczas deploymentu — **zrealizowane** w `meetings/legacy_urls.py` (trasy bez namespace; stare audio `/segment/` usunięte, został alias tekstu). Bez zmian zostają:

- websocketowy komunikat `transcription_state`;
- cache keys `meeting_transcription:*`;
- nazwa command `analyze_transcription` i harmonogram schedulera.

### 5.4 Czat

Brak nowego API wiadomości. Meetings renderuje `chat/_embedded_chat.html` z pokojem systemowym `meeting`; pełny protokół websocketowy, uploady, formatowanie, reakcje i sanitizacja pozostają w `chat`.

## 6. Fazy wdrożenia

### Faza 0 — uzgodnienie granic i baseline ✅ zrealizowana 2026-12-22/23

- [x] Zatwierdzić rekomendacje z sekcji 3: cache zamiast modelu — zatwierdzone w praktyce przez realizację Fazy 1 bez modeli. Pozostają otwarte do zatwierdzenia przed Fazą 2/4: domyślne wyciszenie pokoju i kontynuowanie udostępniania poza Meetings.
- [x] Skoordynować pracę z aktualnie niezatwierdzonymi zmianami dotyczącymi transkrypcji i architektury, żeby nie wykonywać dwóch równoległych przeniesin.
- [x] Ustalić baseline testów transkrypcji, screen share i boostowanej nawigacji przed refaktorem — pełny runner zielony (patrz `docs/LOG_AI.md`).

### Faza 1 — przeniesienie własności transkrypcji do `meetings` ✅ zrealizowana 2026-12-22

- [x] Utworzyć aplikację `meetings` bez modeli/migracji i zarejestrować ją w `INSTALLED_APPS`.
- [x] Dodać minimalny mechanizm providerów initial state/eventów websocketowych, żeby `chat` nie importował `meetings` — powstał `core/realtime_state_registry` z dwoma rejestrami: `register_realtime_state_provider` (fragmenty initial state; `meetings` rejestruje `transcription_state`) oraz `register_realtime_group_provider` (grupy channel-layer; używa go już `obywatele`). Powstał też `chat/discussion_sources.py` jako rejestr źródeł pokoi dyskusyjnych.
- [x] Przenieść usługi ASR, analizę, command, endpointy i JS transkrypcji zgodnie z `docs/PLAN_PORZADKOWANIA_ARCHITEKTURY.md` — `meetings/services/transcription.py`, `transcription_analysis.py`, `documents.py`, command `analyze_transcription`, `meetings/static/meetings/js/transcription.js`.
- [x] Zachować aliasy `/chat/api/transcription/...` przez jedno wydanie — zrealizowane jako cienkie trasy w `meetings/legacy_urls.py` (nazwy bez namespace).
- [x] Przenieść i uruchomić testy charakteryzujące stare zachowanie przed zmianą UI — testy w `meetings/tests/`; pełny runner zielony.

Kryterium: transkrypcja działa dokładnie jak dziś, ale domena należy do `meetings`; pełny runner przechodzi. — **spełnione**; dodatkowo naprawiono pakiet `meetings` w obrazie runtime Docker.

Uwagi po realizacji:

- Broadcast stanu transkrypcji odbywa się przez `group_send` na `PRESENCE_GROUP` z typem `transcription.state`, a konsument czatu ma cienką metodę relay `transcription_state`. Ten sam wzorzec stosujemy dla `meeting_topic_state` (zob. sekcja 5.2).
- Kontrolki transkrypcji i screen share nadal są w topbarze — ich przeniesienie to Faza 4.

### Faza 2 — strona Meetings i dedykowany czat ✅ zrealizowana 2026-12-23

- [x] Dodać routinę strony `path('', ...)` w `meetings/urls.py` (plik i include `/meetings/` w `zzz/urls.py` już istnieją) oraz wpis do `NAVIGATION_ITEMS`.
- [x] Dodać pokój systemowy `meeting` do istniejącego mechanizmu system rooms.
- [x] Zdecydowaną domyślną politykę powiadomień pokoju pokryć testami.
- [x] Zbudować responsywny szkielet strony z partialami zgodnymi ze standardami UI.
- [x] Osadzić czat przez `chat/_embedded_chat.html`; nie dodawać drugiego linku do tego samego pokoju. Uwaga: partial przeszedł już refaktor konfiguracji na `json_script` (`chat-config.js`), więc osadzenie na nowej stronie nie wymaga globalnych zmiennych czatu.
- [x] Dodać tłumaczenia.

Kryterium: użytkownik może otworzyć `/meetings/` i pisać linki w czacie spotkania; ten sam pokój działa też w pełnym czacie bez duplikacji implementacji.

### Faza 3 — bieżący temat ✅ zrealizowana 2026-12-23

- [x] Wydzielić wspólną regułę „w realizacji” w `tasks` i użyć jej zarówno w liście Działań, jak w Meetings.
- [x] Dodać serwis cache bieżącego tematu z atomową mutacją, walidacją działania i wersjonowaniem.
- [x] Dodać helper uczestnictwa w rozmowie głosowej w istniejącej infrastrukturze audio i użyć go do uprawnienia zmiany.
- [x] Dodać GET/POST tematu oraz broadcast websocketowy wzorcem z Fazy 1: provider initial state + `group_send` na `PRESENCE_GROUP` + cienki relay w konsumencie, bez zależności `chat -> meetings`.
- [x] Dodać UI aktualnego tematu i listy działań; zmiana u jednego uczestnika pojawia się u pozostałych bez reloadu.
- [x] Czyścić/odświeżać stan, gdy działanie przestanie być w realizacji.

Kryterium: każdy uczestnik rozmowy może przestawić temat, wszyscy widzą tę samą zmianę w czasie zbliżonym do rzeczywistego, a osoby spoza rozmowy mają odczyt bez prawa zmiany.

### Faza 4 — przeniesienie kontrolek mediów do Meetings ✅ zrealizowana 2026-12-23

- [x] Najpierw dodać testy charakteryzujące obecne zachowanie transkrypcji i screen share.
- [x] Zrefaktoryzować `transcription.js` tak, żeby nagrywanie było niezależne od istnienia przycisku; kliknięcia obsługiwać przez delegację albo rejestrację montowalnego UI.
- [x] Zrefaktoryzować część screen share w `citizens_list.js` tak, żeby nie trzymała wyłącznie początkowych referencji DOM z `base.html`.
- [x] Przenieść markup transkrypcji, udostępniania i wskaźnika oglądania z `base.html` do template Meetings.
- [x] W topbarze zostawić wyłącznie głośnik, mikrofon i dropdown wyboru mikrofonu.
- [x] Zachować overlay jako technicznie ciągły, ale route-gated: widoczny/interaktywny wyłącznie w Meetings.
- [x] Zapewnić poprawny stan kontrolek po mount/unmount, reconnect websocketu, reconnect LiveKit i nawigacji back/forward.
- [x] Zaktualizować `docs/UI_STANDARDS.html`, `docs/UI_DEVELOPMENT_GUIDE.md` i safelistę Tailwind, jeśli pojawią się nowe klasy.

Kryterium: kontrolki są dostępne wyłącznie w Meetings, ale rozmowa, transkrypcja i przechwytywanie nie zrywają się przy boostowanej nawigacji.

### Faza 5 — rozdziały tematów w transkrypcji ✅ zrealizowana 2026-12-23

- [x] Rozszerzyć serwis dokumentu transkrypcji o atomowe dopisywanie nagłówka tematu i wpisu mowy właściwej kolejności.
- [x] Zapisywać nagłówek przy włączeniu transkrypcji z ustawionym tematem oraz przy zmianie tematu w trakcie aktywnej transkrypcji.
- [x] Zapobiegać duplikatom bezpośrednich nagłówków.
- [x] Rozszerzyć parser transkrypcji o strukturalne wpisy tematu; wygładzanie ma je zachować bez przepisywania.
- [x] Upewnić się, że sekcja analizy nadal zostaje na końcu, a nowe wpisy nie trafiają za nią.
- [x] Nie zmieniać istniejących dokumentów ani nie wymuszać migracji danych.

Kryterium: transkrypcja ma czytelne rozdziały zgodne z chronologią omawianych działań, a analiza nadal działa dla starych i nowych dokumentów.

### Faza 6 — utwardzenie, tłumaczenia i dokumentacja ✅ zrealizowana 2026-12-23

- [x] Uzupełnić `docs/AUDIO.md` o nowy podział odpowiedzialności i route-gating screen share.
- [x] Uzupełnić `AGENTS.md` o kontrakty Meetings po zatwierdzeniu implementacji.
- [x] Uzupełnić `docs/PLAN_PORZADKOWANIA_ARCHITEKTURY.md` o powiązanie z tym planem albo oznaczyć zakres jako zrealizowany.
- [x] Wykonać `makemessages`/`compilemessages` dla nowych tekstów.
- [x] Po implementacji dopisać wpis do `docs/LOG_AI.md`.

## 7. Testy i weryfikacja

### Backend

- endpointy tematu: odczyt, brak tematu, poprawna zmiana, odrzucenie działania spoza realizacji, odrzucenie nieuczestnika, czyszczenie nieaktualnego działania;
- atomowość/ordering zmian tematu oraz ignorowanie starego broadcastu;
- pokój systemowy: tworzenie, membership, protected/public, domyślne wyciszenie;
- aliasy endpointów transkrypcji i niezmienione cache keys;
- nagłówki rozdziałów: escaping, kolejność, brak duplikatów, zachowanie sekcji analizy, kompatybilność ze starymi dokumentami;
- parser/wygładzanie: nagłówki nie są usuwane ani traktowane jak wypowiedź uczestnika.

### Frontend/Jest

- `transcription.js` startuje i zatrzymuje nagrywanie niezależnie od zamontowanego przycisku;
- kontrolki transkrypcji i screen share nie mają podwójnych listenerów po mount/unmount/mount;
- stan przycisków jest poprawny po HTMX swap, reconnect websocketu i reconnect LiveKit;
- overlay poza Meetings jest niewidoczny, a w Meetings przy aktywnej zdalnej transmisji otwiera się zgodnie z zasadą tłumienia epizodu;
- UI tematu stosuje wyłącznie świeższy `version` broadcastu i poprawnie obsługuje `topic=null`.

### E2E i testy manualne

Automatyczne Playwright:

- wejście na `/meetings/` dedykowanym kontem E2E;
- wysłanie linku w embedded czacie i jego klikalność po sanitizacji;
- wybór działania w jednej sesji i aktualizacja w drugiej sesji/przeglądarce, jeśli środowisko pozwala;
- nawigacja do/z Meetings przez boost bez zdublowanych kontrolek.

Manualne, bo `getDisplayMedia` wymaga systemowego pickera:

1. A i B wchodzą do rozmowy; B udostępnia ekran z Meetings; A widzi overlay wyłącznie w Meetings.
2. A wychodzi z Meetings — overlay znika, ale transmisja i dźwięk trwają; po powrocie A może znowu oglądać.
3. B kończy udostępnianie; kontrolki u A i B wracają do stanu spoczynku.
4. Transkrypcja włączona w Meetings działa po nawigacji innego uczestnika do innego modułu; rozdział tematu pojawia się w dokumencie.
5. Mobile: brak poziomego overflow, brak przycisku publikacji tam, gdzie `getDisplayMedia` nie istnieje, oglądanie pozostaje czytelne.

### Standardowy pipeline

Po zmianach UI/backendu uruchamiamy zgodnie z zasadami projektu:

- `npm run build:css`;
- `.venv\Scripts\python.exe scripts\regression_scan.py`;
- `.venv\Scripts\python.exe scripts\check_architecture.py`;
- `.venv\Scripts\python.exe scripts\check_generated_css.py`;
- `.venv\Scripts\python.exe scripts\ui_guard.py`, jeśli istnieje;
- pełny `.venv\Scripts\python.exe scripts\run_tests.py`, z Playwright i `E2E_BASE_URL` dla zmian przepływowych.

## 8. Główne ryzyka i mitygacje

- **Stale referencje DOM po przeniesieniu kontrolek** — najpierw refaktor kontroler/UI i testy lifecycle, dopiero potem przeniesienie markupu.
- **Utrata ciągłości screen share** — overlay pozostaje technicznie ciągły; jedynie jego widoczność zależy od trasy.
- **Naruszenie granicy `chat`/domena** — rejestry już istnieją (`core/realtime_state_registry`); websocket integrujemy wyłącznie przez nie oraz cienkie relaye w konsumencie; `chat` nie importuje `meetings`.
- **Puste lub duplikowane rozdziały** — nagłówki tylko przy aktywnej transkrypcji, bez duplikatów bezpośrednich, z testami parsera.
- **Powiadomienia z czatu spotkania zasypują grupę** — rekomendowane domyślne wyciszenie pokoju dla nowych użytkowników.
- **Wyścigi przy jednoczesnej zmianie tematu** — atomowa mutacja cache, monotoniczna wersja, last write wins.
- **Nieuczestnik przestawia temat** — uprawnienie zależne od aktywnej sesji gotowości, nie od samego zalogowania.

## 9. Kryteria akceptacji v1

- `/meetings/` jest dostępne z głównej nawigacji jako strona bieżącego spotkania.
- W topbarze są tylko głośnik, mikrofon i wybór mikrofonu; transkrypcja oraz kontrolki ekranu istnieją wyłącznie w Meetings.
- Uczestnicy mogą przekazywać linki przez czat spotkania bez nowej implementacji czatu.
- Aktualny temat pochodzi wyłącznie z Działań w realizacji i jest wspólnie widoczny dla wszystkich.
- Każdy uczestnik rozmowy może przestawić temat; zmiana propaguje się bez przeładowania.
- Zmiana tematu podczas aktywnej transkrypcji tworzy czytelny rozdział w dziennym dokumencie transkrypcji.
- Nawigacja HTMX nie zrywa rozmowy, transkrypcji ani przechwytywania ekranu; nie pojawiają się zdublowane listenery ani kontrolki.
- Wszystkie istniejące testy przechodzą, a nowe kontrakty mają pokrycie backendowe i frontendowe.
