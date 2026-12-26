> **Status prototypu (2026-12-13):** wpisy o integracji AI z tej daty opisują prototyp osadzony w Wikikracji, który został następnie wycofany z bieżącego kodu i nie trafił na produkcję. Są zapisem historycznym, nie opisem aktywnych funkcji. Aktualny kierunek przyszłych prac znajduje się w `docs/postponed/PLAN_PUBLICZNEGO_API.md`.

{% raw %}

## 2026-12-26: Ograniczenie kosztu feedu dashboardu i stronicowanie aktywności

- **Zakres:** `core/feed_registry.py`, `core/services/feed.py`, `board/feed.py`, `chat/feed.py`, `home/services/dashboard.py`, widok i szablon aktywności oraz testy.
- **Przyczyna:** dashboard przygotowywał pełny spersonalizowany feed, mimo że pokazuje najwyżej sześć ostatnich pozycji; lista aktywności renderowała całość w jednej odpowiedzi.
- **Co się zmieniło:** dashboard przygotowuje wpisy porcjami i zatrzymuje się po znalezieniu sześciu widocznych pozycji. Licznik nieprzeczytanych działa osobno, a provider czatu liczy tylko widoczne, nieprzeczytane wiadomości, zachowując wyjątki dla własnych wiadomości, odczytanych wiadomości i przeczytanych pokoi. Strona `/aktywnosc/` pokazuje po 50 wpisów; filtry, liczniki i akcja „oznacz jako przeczytane” nadal obejmują cały dopasowany zbiór.
- **Weryfikacja:** pełny runner `--no-playwright` przeszedł: Ruff, regression scan, architecture/UI guard, kontrola Tailwind, Django check, collectstatic, 1903 testy pytest i 539 testów Jest. Osobny przebieg Playwright przez runner: 74 zaliczone, 19 pominiętych.
- **Spodziewany efekt:** mniejsza liczba przygotowywanych obiektów na żądanie dashboardu oraz krótszy DOM i odpowiedź HTML strony aktywności bez zmiany widoczności ani semantyki liczników.

## 2026-12-24: Linki w opcjach ankiety otwierane osobną ikoną

- **Zakres:** `core/richtext.py`, filtr `plain_link_icons`, szablony listy i szczegółów ankiet, wyniki ankiety, wspólny komponent `tw-inline-link-icon`, tłumaczenia oraz testy.
- **Przyczyna:** wiersz opcji ankiety jest jednocześnie etykietą pola radio/checkbox, więc uczynienie całego adresu klikalnym linkiem kolidowałoby z zaznaczaniem opcji.
- **Co się zmieniło:** adres w treści opcji pozostaje zwykłym tekstem, przy czym wyświetlanie pomija schemat `http://`/`https://`. Bezpośrednio za adresem pojawia się dostępna ikona z lokalizowanym `title`/`aria-label`, która otwiera pełny adres w nowej karcie (`target="_blank"`, `rel="noopener"`). Kliknięcie tekstu nadal zaznacza opcję; kliknięcie ikony otwiera link bez zaznaczania opcji. Wzorzec jest scentralizowany, sanitizowany przez istniejącą ścieżkę `bleach` i udokumentowany w standardach UI.
- **Weryfikacja:** pełny `scripts/run_tests.py` zielony: Ruff lint/format, regression scan, architecture guard, UI guard, kontrola świeżości Tailwind CSS, Django check, compilemessages, collectstatic, 1897 testów pytest, 539 testów Jest oraz 74 testy Playwright zaliczone i 19 pominiętych. Dodatkowy test w Chromium na wyrenderowanym fragmencie potwierdził, że ikona otwiera `https://example.com/docs` bez zaznaczania radio, a kliknięcie tekstu zaznacza radio. Docelowy serwer E2E działał na tymczasowej kopii bazy i mediów z izolowanym cache/kanałami, więc ten przebieg nie zapisywał deweloperskiej bazy ani współdzielonego stanu Redis.
- **Spodziewany efekt:** uczestnik może otworzyć adres z opcji ankiety bez ryzyka przypadkowej zmiany swojego wyboru.

## 2026-12-23: Karta sterowania spotkaniem bez paska tytułowego

- **Zakres:** `meetings/index.html`.
- **Przyczyna:** pasek tytułowy z ikoną i nagłówkiem „Sterowanie spotkaniem" zajmował miejsce bez wartości — guziki są samowystarczalne.
- **Co się zmieniło:** usunięty `tw-card-header`; karta zawiera wyłącznie guziki i podpowiedź.
- **Weryfikacja:** szablon kompiluje się; brak referencji w testach.

## 2026-12-23: Embedded chat przypięty do najnowszej wiadomości przy wejściu

- **Zakres:** `chat-embedded.js` (ładowanie początkowe), test lifecycle.
- **Przyczyna:** po odświeżeniu strony czat pokazywał środek historii — jednorazowy scroll wykonywał się zanim leniwe obrazki załączników się załadowały, a one rozpychają listę w trakcie ładowania; dodatkowo `scroll-behavior: smooth` rozciągał animacje w czasie.
- **Co się zmieniło:** po zrenderowaniu początkowej paczki wiadomości widok skacze na dół natychmiastowo (`behavior: 'instant'` pomija smooth z CSS), a do czasu załadowania mediów widok jest przypięty do dołu — każdy `load` obrazka w fazie capture ponawia skok. Przypięcie kończy się przy pierwszym ręcznym przewinięciu (wheel/touchstart) albo po 10 s, więc użytkownik czytający historię nie jest szarpany.
- **Weryfikacja:** 14/14 testów lifecycle embedded chatu, w tym nowe: skok instant po joinie, ponowienie przy load obrazka, koniec pinningu na wheel/touchstart.
- **Spodziewany efekt:** odświeżenie strony zawsze otwiera czat na najnowszej wiadomości.

## 2026-12-23: Meetings przechodzi na dwie kolumny dopiero od xl

- **Zakres:** siatka `meetings/index.html` (breakpoint lg → xl).
- **Przyczyna:** w szerokościach 992–1200px prawa kolumna z czatem była tak wąska (~285px), że guzik wysyłania wiadomości nie mieścił się w pasku redaktora.
- **Co się zmieniło:** układ dwukolumnowy włącza się dopiero od 1200px; poniżej czat renderuje się na pełnej szerokości pod kartami, więc pasek redaktora zawsze ma miejsce na wszystkie guziki.
- **Weryfikacja:** build CSS generuje warianty `xl:tw-grid-cols-3`/`xl:tw-col-span-*` w media query 1200px; szablon kompiluje się.

## 2026-12-23: Naprawa ukrywania godziny w wąskim czacie (specyficzność)

- **Zakres:** reguła `@container chat-messages` w `tailwind.css`.
- **Przyczyna:** godzina nadal się łamała — reguła komponentu `.tw-chat-message .tw-chat-message-content .tw-chat-message-header .tw-message-timestamp` ma specyficzność czterech klas i zawsze wygrywała z `display: none` w zapytaniu kontenera (sam `@container` specyficzności nie dodaje). Nazwisko znikało, bo nie miało konkurencyjnej reguły — co potwierdziło diagnozę na zrzucie użytkownika.
- **Co się zmieniło:** ukrywanie jako twarde nadpisanie stanu `display: none !important` — dozwolony wyjątek, bo wąski kontener jest stanem, który musi zawsze wygrywać z wyglądem komponentu.
- **Weryfikacja:** build CSS zawiera regułę z `!important`; komentarz znormalizowany do ASCII po korupcji znaku wielobajtowego.

## 2026-12-23: Wąski czat ukrywa godzinę i nazwisko autora

- **Zakres:** szablon wiadomości `templates.js`, style czatu w `tailwind.css`.
- **Przyczyna:** w bardzo wąskiej karcie czatu (kolumna Meetings) elementy nagłówka wiadomości nie mieściły się — godzina łamała się w środku treści.
- **Co się zmieniło:** lista wiadomości `.tw-chat-messages` jest kontenerem zapytania (`chat-messages / inline-size`); poniżej 340px CSS całkowicie ukrywa `.tw-message-timestamp` i owinięte nowym spanem `.tw-username-name` nazwisko autora — avatar, guziki akcji i reakcje zostają. Wzorzec container query już istniał w projekcie (stepper). Weryfikacja pozycjonowania: `.tw-msg-meta-row` ma `position: relative`, więc containment nie zmienia kontekstów pozycjonowania dropdownów.
- **Weryfikacja:** 213/213 testów Jest czatu, build CSS zawiera zapytanie; regression scan i UI guard zielone.
- **Spodziewany efekt:** w wąskiej kolumnie Meetings nagłówek wiadomości nie zawija się brzydko; szeroki czat główny bez zmian.

## 2026-12-23: Powrót do siatki 2+1 w Meetings, czat zostaje wyższy

- **Zakres:** siatka `meetings/index.html`.
- **Przyczyna:** użytkownik zobaczył stronę złożoną w jedną kolumnę (czat pod spodem zamiast po prawej) — stan przejściowy podczas edycji, gdy szablon używał już klas `cols-5`/`span-3`, których nie generował jeszcze przebudowywany CSS, ewentualnie wzmożone przez brak cache-bustingu arkusza w trybie dev.
- **Co się zmieniło:** siatka wraca do 2+1 kolumn z trzech jak przed zmianą szerokości; parametr `tall` czatu (520px) zostaje. Klasy tej siatki istnieją także w starszych arkuszach, więc układ dwukolumnowy działa nawet z nieodświeżonym cache przeglądarki.
- **Weryfikacja:** szablon kompiluje się, build CSS przebudowany; regression scan i UI guard zielone.

## 2026-12-23: Wyższy i szerszy czat spotkania, skanowanie szablonów meetings w Tailwindzie

- **Zakres:** `_embedded_chat.html` (parametr `tall`), siatka `meetings/index.html`, `tailwind.config.js`, style.
- **Przyczyna:** czat w kolumnie Meetings pokazywał za mało treści (sufit 400px, kolumna 1/3 szerokości).
- **Co się zmieniło:** embedded chat ma opcjonalny parametr `tall` (modyfikator `tw-ec-section--tall`, sufit wiadomości 520px = +30%) analogiczny do `flush`; Meetings używa go i zmienia siatkę na 3+2 kolumn z pięciu (prawa kolumna 40% zamiast 33%). Przy okazji naprawiono pre-istniejący brak: `./meetings/templates/**/*.html` nie było skanowane przez Tailwinda, więc klasy używane wyłącznie w tym module nie generowały się w ogóle.
- **Weryfikacja:** build CSS zawiera `lg:tw-grid-cols-5`, `lg:tw-col-span-3` i modyfikator tall; szablony kompilują się; regression scan i UI guard zielone.
- **Spodziewany efekt:** czat spotkania pokazuje ~30% więcej wiadomości i ma wygodniejszą szerokość; pozostałe osadzenia czatu bez zmian.

## 2026-12-23: Jedna wspólna podpowiedź kontrolek spotkania, guziki inline

- **Zakres:** karta sterowania `meetings/index.html`, `transcription.js`, `citizens_list.js`, style w `tailwind.css`, wzorzec w UI_STANDARDS.
- **Przyczyna:** dwie niemal identyczne podpowiedzi niedostępności (transkrypcja i udostępnianie ekranu) renderowały się osobno, a pełnowymiarowy akapit między guzikami łamał rząd flex, przez co guziki nie były inline.
- **Co się zmieniło:** guziki zebrały się we własnym rzędzie flex, a pod spodem jest jedna wspólna, statyczna podpowiedź `data-meeting-controls-hint`. Każdy moduł przełącza wyłącznie własny atrybut-flagę (`data-transcription-unavailable` / `data-screen-share-unavailable`), a widoczność jest ich sumą logiczną przez CSS — niezależni autorzy nigdy się nie nadpisują. Tekst konfiguracji serwera podmieniany tylko przy braku konfiguracji ASR (stan statyczny w runtime, więc bez wyścigów). Wzorzec opisany w UI_STANDARDS sekcja 16.
- **Weryfikacja:** 72/72 testów Jest obu modułów z nowymi asercjami flag; zbudowany CSS zawiera regułę; diff django.po bez zmian netto msgid.
- **Spodziewany efekt:** guziki zawsze obok siebie, pod nimi co najwyżej jedna linia wyjaśnienia.

## 2026-12-23: Krótsze podpowiedzi niedostępności kontrolek spotkania

- **Zakres:** teksty `data-label-unavailable*` w karcie sterowania `meetings/index.html` oraz tłumaczenia pl.
- **Przyczyna:** zdaniowe opisy warunków dostępności były zbyt długie jak na tekst pomocniczy pod guzikami.
- **Co się zmieniło:** telegraficzne formuły „Requires at least two people in the conversation" / „Requires another person in the conversation" (pl. „Wymaga co najmniej dwóch osób w rozmowie" / „Wymaga jeszcze jednej osoby w rozmowie").
- **Weryfikacja:** makemessages/compilemessages, diff django.po zawiera wyłącznie dwie zamiany msgid.

## 2026-12-23: Sterowanie spotkaniem nad aktualnym tematem

- **Zakres:** układ szablonu `meetings/index.html`.
- **Przyczyna:** karta sterowania była w prawej kolumnie nad czatem, z dala od tematu, a działania w realizacji nie sąsiadowały bezpośrednio z aktualnym tematem.
- **Co się zmieniło:** lewa kolumna ma kolejność sterowanie spotkaniem → aktualny temat → działania w realizacji → uczestnicy rozmowy głosowej, a prawa kolumna zawiera wyłącznie czat spotkania.
- **Weryfikacja:** szablon kompiluje się, regression scan i UI guard zielone; testy pozycyjnie niezależne.
- **Spodziewany efekt:** najważniejsze akcje i kontekst rozmowy sąsiadują ze sobą na górze strony.

## 2026-12-23: Miniatury nowych obrazów czatu widoczne bez odświeżania

- **Zakres:** potwierdzenie optymistycznej wiadomości w `chat.js` oraz regresyjny test E2E wysyłki załącznika.
- **Przyczyna:** główny czat renderuje własną wiadomość optymistycznie, zanim serwer przetworzy komendę `send`, więc `<img src="/media/uploads/...">` trafiał do DOM, zanim powstał wiersz `MessageAttachment`. Zabezpieczony endpoint mediów zwraca wtedy 404, przeglądarka oznacza obraz jako uszkodzony i nic już nie powtarza żądania — dopiero odświeżenie strony pokazywało miniaturę, bo wiersz w bazie już istniał.
- **Co się zmieniło:** po echu serwera z `temp_id` potwierdzona wiadomość odtwarza załączniki z autorytatywnej listy serwera przez istniejący `DomApi.updateMessageAttachments` (ta sama ścieżka co edycja wiadomości). Elementy `<img>` są tworzone ponownie, więc przeglądarka pobiera plik, gdy uprawnienie już istnieje; polityka dostępu do mediów ani protokół uploadu się nie zmieniły. Embedded chat (np. w Meetings) nie renderuje optymistycznie — wiadomość powstaje dopiero z broadcastu serwera po zapisie załączników — więc reprodukcyjny skrypt potwierdził, że nie wymaga poprawki.
- **Weryfikacja:** nowy test E2E początkowo reprodukował `naturalWidth == 0` i uszkodzoną miniaturę, a po poprawce przechodzi; diagnostyczny przebieg w Chromium i Firefox pokazał krótkie 404 optymistycznego renderu i ponowne żądanie z 200 po potwierdzeniu. Pełny `scripts/run_tests.py` zielony: Ruff lint/format, regression scan, architecture guard, UI guard, kontrola Tailwind, Django check, compilemessages, collectstatic, 1891 testów pytest, 535 testów Jest oraz 74 testy Playwright zaliczone i 19 pominiętych. Uwaga operacyjna: pierwszy przebieg Playwright obniżył test `meetings` wyłącznie środowiskowo — serwer E2E był jednocześnie przeglądany przez użytkownika trwającego w rozmowie głosowej, więc stan pusty uczestników nie mógł się pokazać; pełny zestaw przechodzi na dedykowanym serwerze z czystą, izolowaną bazą Redis.
- **Spodziewany efekt:** miniaturki obrazów pojawiają się zaraz po potwierdzeniu wysłania wiadomości, bez ręcznego odświeżania strony.

## 2026-12-23: Przezroczyste tło obrazów czatu

- **Zakres:** konwersja uploadów czatu do WebP, style miniaturek i powiększonego podglądu, testy backendu oraz E2E.
- **Przyczyna:** przezroczyste obrazy mogły tracić przezroczystość na dwóch warstwach: PNG z przezroczystością zapisaną jako `tRNS` był konwertowany do nieprzezroczystego RGB, a interfejs dokładał sztywne białe tło pod miniaturą i lightboxem.
- **Co się zmieniło:** upload używa `Image.has_transparency_data`, więc zachowuje kanał alfa niezależnie od sposobu zapisu przezroczystości w pliku źródłowym; usunięto białą podkładkę z `.tw-attached-image` i `.tw-image-viewer-img`. Wycofuje to decyzję o białym tle z 2026-12-03.
- **Weryfikacja:** nowy test uploadu początkowo reprodukował zapis RGB zamiast RGBA, a po zmianie przechodzi. Pełny `scripts/run_tests.py` zielony: Ruff lint/format, regression scan, architecture guard, UI guard, kontrola Tailwind, Django check, compilemessages, collectstatic, 1891 testów pytest, 535 testów Jest oraz 74 testy Playwright zaliczone i 19 pominiętych; serwer E2E działał na izolowanej bazie Redis, bo współdzielony dev cache zawierał aktywny stan rozmowy głosowej.
- **Spodziewany efekt:** obsługiwane obrazy z przezroczystością zachowują ją po wysłaniu na czat, a przezroczyste obszary przejmują tło motywu użytkownika zamiast pozostawać białe.

## 2026-12-23: Wyjaśnienia stanów nieaktywnych jako podpowiedzi obok guzików

- **Zakres:** karta sterowania w `meetings`, kontroler transkrypcji (`transcription.js`), logika screen share w `citizens_list.js`, zasady UI.
- **Przyczyna:** wyjaśnienie niedostępności udostępniania ekranu trafiało do widocznej etykiety guzika o stałej wysokości, więc w wąskiej kolumnie wystawało poza kartę.
- **Co się zmieniło:** guziki transkrypcji i udostępniania ekranu zawsze noszą krótką nazwę akcji; powód niedostępności renderuje się w osobnym, zawijającym się akapicie `data-*-unavailable-hint` obok guzika (wyjaśnienie pozostaje też w `title`/`aria-label`). W `docs/UI_STANDARDS.html` sekcja 16 doprecyzowano twardą zasadę: nic nie może wystawać poza kartę/kontener ani ekran, a wyjaśnienie stanu nieaktywnego nie jest etykietą guzika; wzmocniono też regułę responsywności w `AGENTS.md`.
- **Weryfikacja:** 9/9 testów transcription i 63/63 citizens_list w Jest, w tym nowe asercje podpowiedzi i krótkiej etykiety; regression scan i UI guard zielone.
- **Spodziewany efekt:** karta sterowania nie przelewa treści w wąskiej kolumnie, a powód niedostępności funkcji pozostaje czytelny mimo braku tooltipów na wyłączonych guzikach.

## 2026-12-23: Dwuwariantowe logo (jasny/ciemny motyw) w referendum parametrów

- **Zakres:** `site_settings` (model, normalizacja, pochodne, aplikowanie), `glosowania` (model decyzji, formularz, widok, szablony), wyświetlanie (`_brand_mark.html`, favicon w `base.html`, manifest PWA, ikony powiadomień), testy, tłumaczenia i dokumentacja.
- **Przyczyna:** użytkownik chciał móc zaproponować w referendum osobne wersje logo dla jasnego i ciemnego motywu, żeby znak dobrze wyglądał w obu — zarówno na stronie, jak i jako favicon zgodny z motywem przeglądarki. SVG odrzucono na etapie planu: jednolity pipeline PNG wystarcza, a przezroczyste tło pozostaje zaleceniem w tekstach pomocy.
- **Co się zmieniło:**
  - `SiteParameters.brand_mark` przemianowane na `brand_mark_light` i uzupełnione o `brand_mark_dark` (analogicznie `Decyzja.proposed_brand_mark_*` i `DecyzjaWersja`); istniejące logo staje się automatycznie wariantem jasnym, więc wygląd strony nie zmienia się ani na chwilę — brakujący wariant dziedziczy wszystko po drugim;
  - pochodne (favicon.ico, apple-touch-icon, ikony PWA) generowane są per wariant do `site_branding/derived/light/` i `derived/dark/` z dziedziczeniem fallbacku;
  - formularz referendum ma dwa niezależne pola uploadu z podglądem i checkboxem usunięcia per wariant, a zatwierdzenie aplikuje warianty niezależnie;
  - na stronie renderowane są oba warianty jako dwa `<img>`, a CSS przełącza widoczność po `[data-theme]`, więc logo reaguje na ręczny wybór motywu, nie tylko na `prefers-color-scheme`; favicon używa dwóch `<link>` z `media="(prefers-color-scheme: ...)"`; konteksty bez motywu (apple-touch-icon, manifest, e-maile, push) kanonicznie biorą wariant jasny z fallbackiem do ciemnego;
  - przy okazji naprawiono pre-istniejący wyciek plików: każdy `save()` singletona parametrów (także przy referendum bez logo) normalizował znormalizowany już plik ponownie, co przez kolizję nazw zostawiało na dysku kolejną sierotę z rosnącym sufiksem; teraz normalizacja dotyczy wyłącznie świeżo wgranych (uncommitted) plików, a `apply_brand_mark` i seed przypisują `ContentFile` zamiast commitować plik obok pipeline'u.
- **Weryfikacja:** testy `site_settings` i `glosowania` zielone z nowym pokryciem dwuwariantowości (niezależne aplikowanie wariantów, fallback pochodnych, przełączanie w HTML); regression scan, UI guard i kontrola wygenerowanego CSS zielone; `npm run build:css` przebudowany.
- **Spodziewany efekt:** instancje mogą mieć logo czytelne w obu motywach bez ręcznej podmiany plików, a favicon podąża za motywem przeglądarki; katalog `site_branding` nie rośnie już przy każdym referendum parametrów.

## 2026-12-23: Układ Meetings — sterowanie nad czatem, embedded chat bez separatora

- **Zakres:** szablon strony `meetings` oraz partial `chat/_embedded_chat.html`.
- **Przyczyna:** kontrolki spotkania (transkrypcja, ekran) były zasłaniane przez długą lewą kolumnę, a osadzony w kolumnie czat miał zbędny, stronicowy separator (górny border z dużym marginesem).
- **Co się zmieniło:** karta „Sterowanie spotkaniem" przeniesiona do prawej kolumny nad czat; partial embedded chatu ma nowy opcjonalny parametr `flush` — truthy dodaje klasę `tw-ec-section--flush` zerującą separację sekcji (górny border, margines i padding), domyślne zachowanie pozostałych osadzeń (szczegóły zadania, postu, referendum, ankiety) jest bez zmian. Pierwsza wersja usuwała wyłącznie redundantne klasy utility, które dublowały wartości samej klasy komponentu `tw-ec-section` — wizualnie nic nie zmieniała, dopiero modyfikator komponentu zeruje faktyczną separację.
- **Weryfikacja:** szablony kompilują się, regression scan z lintami zielony, hooki pre-commit przechodzą.
- **Spodziewany efekt:** kontrolki mediów są widoczniejsze obok czatu, a kolumna wygląda spójnie bez podwójnej separacji.

## 2026-12-23: Panel uczestników rozmowy głosowej w module Meetings

- **Zakres:** `meetings` (endpoint, serwis projekcji uczestników, panel UI, testy), `obywatele/services.py` (projekcja sesji audio), style, tłumaczenia i dokumentacja.
- **Przyczyna:** podczas spotkania uczestnicy nie widzieli, kto jest w rozmowie głosowej, kto ma włączony mikrofon i — najważniejsze — kto aktualnie ma głos (floor control), co utrudniało zdyscyplinowaną rozmowę.
- **Co się zmieniło:**
  - nowy endpoint `GET /meetings/api/presence/` zwraca uczestników z pseudonimami: display name, stan mikrofonu (intencja użytkownika), oznaczenie mówcy i własnego wiersza; sortowanie serwerowe pod czytelność — mówca, potem włączone mikrofony alfabetycznie, na końcu słuchający;
  - `citizens_audio_participants` w `obywatele/services.py` scala gotowe sesje audio per użytkownik (mikrofon włączony, gdy którakolwiek sesja publikuje otwarty mikrofon); moduł meetings projektuje stan głosowy, ale go nie posiada;
  - nazwy nie jeżdżą broadcastem websocketu — realtime pozostaje pseudonimizowany zgodnie z kontraktem w `AGENTS.md`; klient odświeża panel przez REST, gdy globalny poller presence publikuje zdarzenia DOM `wk:citizens-audio-presence`/`wk:citizens-audio-floor` (co kilka sekund i przy zmianach), bez nowej infrastruktury realtime;
  - panel w lewej kolumnie pod kontrolkami spotkania: cztery stany ikony mikrofonu spójne ze znacznikami listy obywateli (głos, zdławiony cudzym głosem, włączony, słuchanie), a mówca jest wyraźnie wyróżniony wierszem w tokenie `--color-success` z badgem „ma głos" — decyzje użytkownika; wzorzec udokumentowany w `docs/UI_STANDARDS.html` sekcja 23.
- **Weryfikacja:** 12/12 testów backend `meetings/tests/test_presence.py` (projekcja sesji, oznaczanie mówcy, sortowanie, brak surowych ID w payloadzie, endpoint), 10/10 nowych testów Jest panelu (stany ikon, badge, zdławienie, XSS, koalescencja odświeżeń), pełny runner z pominiętym Ruff-format z powodu równoległej niezacommitowanej pracy użytkownika — format własnych plików zweryfikowany osobno; Playwright `meetings.spec.js` rozszerzony o obecność panelu.
- **Spodziewany efekt:** wszyscy uczestnicy spotkania widzą na bieżąco, kto słucha, kto może mówić i kto aktualnie przemawia, co porządkuje przekazywanie głosu bez dodatkowej komunikacji.

## 2026-12-23: Moduł Meetings — centrum spotkania z tematem, czatem i kontrolkami mediów

- **Zakres:** realizacja faz 2–6 `docs/PLAN_MEETINGS.md`: strona `/meetings/` z nawigacją, pokój systemowy `meeting` z embedded chatem, bieżący temat spotkania (serwis cache, API, realtime), przeniesienie kontrolek transkrypcji i udostępniania/oglądania ekranu z topbara do modułu, rozdziały tematów w transkrypcji oraz dokumentacja i tłumaczenia.
- **Przyczyna:** podczas rozmowy grupowej uczestnicy potrzebują przekazywać sobie linki, widzieć aktualnie omawiane działanie i sterować mediami spotkania w jednym miejscu; dotychczas kontrolki spotkania zagracały globalny topbar.
- **Co się zmieniło:**
  - strona `/meetings/` (wpis w nawigacji) pokazuje aktualny temat z autorem zmiany i czasem, listę aktywnych działań w realizacji z przyciskami „Omów teraz", kontrolki spotkania i embedded chat pokoju systemowego `meeting`; pokój jest publiczny i domyślnie wyciszony dla nowych użytkowników (`Room.DEFAULT_MUTED_SYSTEM_KEYS`), bo ruch podczas rozmowy byłby zbyt głośny;
  - bieżący temat to efemeryczny stan cache z monotoniczną wersją (last-write-wins, atomowa mutacja przez blokadę cache); kandydatami są wyłącznie działania `Task.objects.in_realization()` — współdzielona reguła z zakładką „W realizacji"; zmieniać mogą tylko uczestnicy rozmowy głosowej (nowy helper `citizens_audio_user_is_ready`, niezależnie od stanu mikrofonu); broadcast `meeting_topic_state` idzie ustalonym wzorcem: provider initial state + `group_send` na `PRESENCE_GROUP` + cienki relay w konsumencie, bez zależności `chat → meetings`, a payload zawiera wyłącznie display name, nie surowe ID; temat wygasa leniwie przy odczycie, gdy działanie wyjdzie z realizacji;
  - `transcription.js` pracuje teraz jako kontroler niezależny od DOM: konfiguracja endpointów na tagu skryptu w `<head>`, kliknięcia przez delegację na document, stan synchronizowany do wszystkich zamontowanych przycisków — nagrywanie segmentów trwa bez przerwy poza modułem; część screen share w `citizens_list.js` przestała polegać na początkowych referencjach DOM z `base.html`, a overlay jest route-gated: logiczny stan „otwarty" przetrwuje nawigację boost, ale poza `/meetings/` jest niewidoczny i nieinteraktywny; w topbarze zostały wyłącznie głośnik, mikrofon i wybór mikrofonu;
  - zmiana tematu podczas aktywnej transkrypcji dopisuje strukturalny nagłówek rozdziału `<h2 data-transcription-topic>` do dziennego dokumentu transkrypcji (także przy starcie transkrypcji z ustawionym tematem); bezpośrednie powtórzenie tematu nie duplikuje nagłówka, a parser i nocne wygładzanie zachowują rozdziały bez przepisywania (sentinel w pipeline analizy);
  - testy jednostkowe ustawiają zależności środowiskowe jawnie przez `override_settings` — pełny runner izoluje `.env` (`PYTHON_DOTENV_DISABLED`), więc poleganie na devowej konfiguracji LiveKit/ASR czyniło je kruchymi.
- **Weryfikacja:** pełny `scripts/run_tests.py` zielony: Ruff lint/format, regression scan z lintami, architecture guard, UI guard, kontrola Tailwind, Django check, compilemessages, collectstatic, 1863 testów pytest oraz 523 testów Jest w 68 suitach; nowe testy: 25+3 backend (temat, API, rozdziały, wyciszenie pokoju), 11 Jest UI tematu; Playwright: pełny zestaw zielony — 73 zaliczone i 18 pominiętych, w tym 7/7 nowych testów `meetings.spec.js` na mobile i desktop (render strony, czysty topbar, ciągłość dokumentu przy boost).
- **Spodziewany efekt:** uczestnicy spotkania mają jedno miejsce do linków, tematu i mediów, wszyscy widzą ten sam omawiany temat w czasie rzeczywistym, a transkrypcja zyskuje czytelne rozdziały chronologii omawianych działań.

## 2026-12-22: Zamknięcie planu nawigacji boostowanej czatu

- **Zakres:** dokumentacja architektury czatu i audio (`AGENTS.md`, `docs/AUDIO.md`) oraz usunięcie `docs/PLAN_CHAT_HTMX.md`.
- **Przyczyna:** test manualny potwierdził działanie — udostępnianie ekranu i dźwięk płyną bez przerwy przy nawigacji do/z `/chat/`. Ostatni otwarty punkt planu został zamknięty, więc plik planu spełnił swoją rolę.
- **Co się zmieniło:** ustalenia warte zachowania przeniesiono do dokumentacji stałej: kontrakt w `AGENTS.md` zyskał semantykę serwerowego `join`/`leave` (join opuszcza pozostałe pokoje, zdublowany leave bezpieczny), obowiązek `dispose()` w `WsApi`, bezstanowość `DomApi` i niezależność modułów globalnych od lifecycle czatu; `docs/AUDIO.md` opisuje teraz zachowanie cache-miss historii HTMX (pełny reload z działającym handoffem). Szczegóły implementacyjne (inwentaryzacja bindingów, pułapki stanu) pozostają udokumentowane w komentarzach kodu. Plik planu usunięty.
- **Weryfikacja:** test manualny użytkownika (ciągłość ekranu i dźwięku przy przejściach do/z czatu); zmiana wyłącznie dokumentacyjna — bez wpływu na kod i testy.
- **Spodziewany efekt:** inwarianty architektury lifecycle czatu są udokumentowane w miejscach stałych, a repozytorium nie niesie już zamkniętego pliku planu.

## 2026-12-22: Adaptacyjne dzielenie wadliwych partii transkrypcji

- **Zakres:** wygładzanie transkrypcji NVIDIA w `meetings`, testy regresji oraz dokumentacja audio.
- **Przyczyna:** kontrolowany test dokumentu na instancji 1 pokazał trwałe zgubienie jednego z 19 wpisów partii (`expected_entries=19`, `returned_entries=18`) mimo trzech prób z instrukcją korekcyjną. Samo ponawianie identycznego wejścia nie wystarczało, a dokument pozostawał niezmieniony.
- **Co się zmieniło:** po wyczerpaniu zwykłych prób błąd niezgodnej liczby zwróconych wpisów powoduje rekurencyjne, ograniczone do dwóch poziomów podzielenie wyłącznie wadliwej partii na połowy. Każda podpartia nadal przechodzi pełną walidację liczby, kolejności, kształtu i długości wpisów, więc mechanizm nie osłabia zasad anty-halucynacyjnych ani nie zmienia atomowego zapisu dokumentu. Diagnostyka została rozszerzona o `split_path` oraz `global_first_entry_index`, nadal bez treści transkrypcji i nazwisk uczestników.
- **Weryfikacja:** 22/22 testów `meetings/tests/test_transcription_analysis.py` przechodzi na `zzz.test_settings`, w tym sukces po podziale partii 4 wpisów na dwie podpartie oraz zachowanie zagnieżdżonej ścieżki i globalnego indeksu w terminalnym błędzie, a także ograniczenie głębokości podziału. Test end-to-end na instancji 1 dla postu 13 (`transkrypcje-2026-12-21`) zakończył się `status=analyzed`, dokument otrzymał sekcję analizy, a manualny przegląd użytkownika uznał jakość parafrazy za akceptowalną.
- **Spodziewany efekt:** sporadyczne zgubienie pojedynczego wpisu w długiej partii nie powinno już przerywać całego nocnego przetwarzania; koszt dodatkowych wywołań NVIDIA powstaje tylko dla partii, która rzeczywiście nie przechodzi walidacji.

## 2026-12-22: Pomijanie powiadomień czatu dla nieaktywnych odbiorców

- **Zakres:** dostarczanie jobów czatu z Redis Streams oraz testy regresji workera powiadomień.
- **Przyczyna:** produkcyjna instancja 6 ponawiała w nieskończoność dwa joby dla użytkowników oznaczonych jako nieaktywni, ponieważ brak aktywnego odbiorcy był zgłaszany jako `User.DoesNotExist` i traktowany jak przejściowy błąd dostarczenia.
- **Co się zmieniło:** nieaktywny albo usunięty odbiorca powoduje pominięcie konkretnego joba bez wywoływania WebSocket/FCM i bez retry; przejściowe błędy transportu i bazy nadal propagują do mechanizmu ponowień. Operacyjnie potwierdzono też zakończenie dwóch zaległych wpisów Redis instancji 6 przez `XACK`.
- **Weryfikacja:** 12/12 testów `chat/tests/test_notifications.py` przechodzi na `zzz.test_settings`; Ruff lint/format oraz Django system check przechodzą.
- **Spodziewany efekt:** dezaktywacja lub usunięcie konta po umieszczeniu powiadomienia w kolejce nie powoduje już wiecznych błędów workera ani zapychania pending entries.

## 2026-12-22: Brak pakietu meetings w obrazie runtime

- **Zakres:** kopiowanie modułów aplikacji w runtime stage `Dockerfile` oraz kontrola `manage.py check` w finalnym stage.
- **Przyczyna:** `meetings` znajdowało się w `INSTALLED_APPS`, ale nie było kopiowane z buildera do obrazu runtime. Migracje instancji 1 i 2 kończyły się więc `ModuleNotFoundError: No module named 'meetings'`, zanim Django uruchomiło migrator.
- **Co się zmieniło:** runtime kopiuje teraz `/app/meetings`; końcowy obraz wykonuje system check z izolowanymi ustawieniami testowymi, aby wykrywać brakujące aplikacje przed publikacją.
- **Weryfikacja:** lokalny `docker build --target runtime` przechodzi; runtime `manage.py check --settings=zzz.test_settings` nie zgłasza problemów, a pełne `manage.py migrate --noinput --settings=zzz.test_settings` przechodzi na izolowanej bazie SQLite `:memory:`.
- **Spodziewany efekt:** `manage.py migrate` startuje na obu instancjach, a niekompletny obraz nie przejdzie etapu budowania.

## 2026-12-22: Usunięcie fire-and-forget wątków powiadomień

- **Zakres:** `core/notification_delivery.py`, receiverzy `core/notifications.py`, pomocnik `zzz/email.py`, komenda digestu, widoki głosowań, `count_citizens`, kontrakt w `AGENTS.md` oraz testy powiadomień, czatu i digestu.
- **Co się zmieniło:** usunięto `send_notification_to_all_in_thread`, `send_bulk_email_in_thread` oraz opcje `in_thread`/`daemon`. `_dispatch_notification` zapisuje broadcast do Redis Streams, gdy włączona jest flaga kolejki, a w przeciwnym razie dostarcza go synchronicznie w procesie wywołującym; jawne przekazanie usuniętych opcji kończy się `TypeError`, więc stary kontrakt nie zostanie przypadkowo przywrócony. Ścieżka digestu bez flagi wywołuje synchroniczne `send_bulk_email` zamiast zakładać i ręcznie joinować wątek.
- **Uzasadnienie:** odłączone wątki mogły zniknąć razem z restartem procesu i ukrywać błędy poza głównym cyklem obsługi. Po etapach 1–3 powiadomienia objęte zakresem mają albo trwałą kolejkę at-least-once z retry/dead-letter, albo świadomie udokumentowaną dostawę synchroniczną.
- **Granice:** fallback bez flagi nadal jest best-effort i może wydłużać żądanie albo zadanie schedulera, więc produkcyjne włączenie kolejek powinno nastąpić dopiero po wdrożeniu `run_notification_worker`. Payloady powiadomień referendum zawierają identyfikator i metadane zdarzenia, nie kod ani wybór głosującego.
- **Weryfikacja:** pełny `scripts/run_tests.py` z Playwright zielony: Ruff lint/format, regression scan z lintem inline script, architecture guard, UI guard, kontrola Tailwind, Django check, compilemessages, collectstatic, 1831 testów pytest, 512 testów Jest w 67 suitach oraz 67 testów Playwright zaliczonych i 18 pominiętych.
- **Spodziewany efekt:** restart procesu nie zabija niewidocznych wątków powiadomień; błędy są obsługiwane w procesie wywołującym albo wracają do workera jako retryable job.

## 2026-12-22: Kanoniczny proces schedulera i jego obserwowalność

- **Zakres:** `zzz/scheduler.py`, `run_scheduler`, Docker Compose, dokumentacja wdrożeniowa oraz testy schedulera.
- **Co się zmieniło:** komenda najpierw wymaga `SCHEDULER_ENABLED=true`, a dopiero potem wykonuje `update_site`; brak startu przez zajęty lub niedostępny lock zgłasza konkretną ścieżkę locka. Logi startu, odmowy locka, uruchomienia APScheduler i pętli komendy zawierają instancję, PID, komendę oraz ścieżkę locka. Compose odzwierciedla produkcyjny podział: osobny serwis `scheduler`, a web i oba workery mają jawne `SCHEDULER_ENABLED=false`. Dokumentacja opisuje kanoniczne procesy HTTP/WebSocket, schedulera, dwóch workerów i migration Job oraz gotowe logowe kontrole operatora.
- **Uzasadnienie:** federacja zakłada niezależne instancje utrzymywane przez różne grupy, więc zamiast rozproszonego schedulera potrzebna była jednoznaczna higiena operacyjna: który proces może startować zadania cykliczne, jak rozpoznać zdrowy proces i gdzie szukać ostatniego błędu.
- **Weryfikacja:** 29/29 testów schedulera oraz pełny pipeline z Playwright zielone; inventory manifestów Flux potwierdził, że produkcyjne HTTP nie ustawia `SCHEDULER_ENABLED=true`, a dedykowane Deploymenty schedulerów używają `run_scheduler` z lockiem na PVC instancji.
- **Spodziewany efekt:** operator może z samych manifestów i logów stwierdzić, czy właściwy pojedynczy scheduler żyje, bez zgadywania ani dodawania drugiej repliki.

## 2026-12-22: Bootstrap frontendu bez wykonywalnych inline scriptów

- **Zakres:** `base.html`, strony home/activity/search/site_admin, formularze i szczegóły wydarzeń, działań, transakcji, profili, czatu oraz e-maila allauth; wspólne `dom-utils.js`, moduły `home/static/home/js`, moduły per aplikacja, testy Jest/Django, kontrakt w `AGENTS.md` oraz `scripts/regression_scan.py`.
- **Co się zmieniło:** `app.js` zmienił się z 1612 linii mieszanej logiki w 29-linijkowy bootstrap modułu ES importujący wyspecjalizowane moduły. Wczesny anti-FOUC/restore URL jest klasycznym `early-boot.js`, konfiguracja HTMX i presence — `base-boot.js`, a tłumaczenia presence trafiają przez `json_script` zamiast interpolowanego JavaScriptu. URL-e i identyfikatory przeniesiono do `data-*` albo `application/json`; logika karuzeli, kalendarza, dashboardu, chip filters, quick links, avatara, push toggle, formularza transakcji, wydarzeń, działań i potwierdzenia usunięcia e-maila trafiła do modułów statycznych. Produkcyjne szablony nie zawierają już wykonywalnych inline `<script>`; regression scan egzekwuje ten invariant, z jedynym demonstracyjnym wyjątkiem w dokumentacji UI.
- **Uzasadnienie:** boostowana nawigacja zachowuje dokument, więc inline skrypty i monolityczny `app.js` zwiększały ryzyko podwójnych listenerów, złej kolejności startu oraz regresji trudnych do przetestowania. Podział po granicach funkcji pozwala testować logikę w Jest bez przepisywania aplikacji na SPA ani dodawania frameworka.
- **Weryfikacja:** pełny pipeline z Playwright zielony: 1831 testów pytest, 512 testów Jest w 67 suitach oraz 67 testów Playwright zaliczonych i 18 pominiętych; inline script lint, UI guard, kontrola Tailwind i collectstatic przechodzą.
- **Spodziewany efekt:** kolejne zmiany UI powinny dotykać małych, nazwanych modułów zamiast jednego globalnego pliku, a boostowana nawigacja ma mniej niewidocznych zależności od miejsca wstawienia skryptu.

## 2026-12-22: Deterministyczne E2E boostowanej nawigacji czatu

- **Zakres:** `playwright.config.js`, `e2e/chat-boost-navigation.spec.js` i instrukcja uruchamiania testów E2E w dokumentacji wdrożeniowej.
- **Przyczyna regresji:** `django-browser-reload` jest deweloperskim watcherem plików i celowo przeładowuje cały dokument po ich zmianie. Podczas pełnego zestawu taka przeładowana strona niszczyła marker `window.__docAliveMarker`, przez co test boostowanej nawigacji czatu zależał losowo od timingu watchera, a nie od zachowania aplikacji.
- **Co się zmieniło:** dedykowany serwer E2E jest dokumentowany i uruchamiany z `--noreload`; spec dodatkowo ukrywa `SharedWorker` przed skryptami strony, więc klient browser-reload nie może aktywować się nawet przy błędnie uruchomionym serwerze. Aplikacja nie używa `SharedWorker`, więc test nadal mierzy wyłącznie kontrakt nawigacji produkcyjnej.
- **Weryfikacja:** izolowane powtórzenia specu przeszły 3/3 i 7/7, a pełny pipeline z Playwright zielony: 67 testów zaliczonych i 18 pominiętych.
- **Spodziewany efekt:** wynik testu boostowanej nawigacji zależy od kodu aplikacji, a nie od lokalnego narzędzia odświeżania deweloperskiego.

## 2026-12-22: Przygotowanie produkcyjnego workloadu workera

- **Zakres:** w lokalnym repo `flux-cluster` przygotowano osobną, jeszcze niezatwierdzoną zmianę GitOps dodającą `notification-worker` dla wszystkich 14 skonfigurowanych instancji. Manifest używa komendy `run_notification_worker`, wspólnej konfiguracji instancji, sekretów SMTP, SQLite/media PVC i selektora etykiet zgodnego z istniejącym patche Firebase. Warstwy Flux mają health check nowego Deploymentu, a walidacja spójności obejmuje obraz, komendę, zasób Kustomize i health check.
- **Rollout:** instancje `1` i `2` mają worker aktywny (`replicas: 1`) i pozostają image-policy managed. Instancje przypięte ręcznie `3–14` dostają manifest z `replicas: 0`, ponieważ ich obecny tag poprzedza obraz zawierający nową komendę; worker ma być skalowany do `1` dopiero razem z ręczną promocją takiej instancji. Dzięki temu starsze piny nie powodują pętli CrashLoopBackOff przed promocją.
- **Operacje:** runbooki backup/restore i skrypt restore uwzględniają nowy proces zapisujący dane instancji. Dodatkowo naprawiono istniejącą niezgodność skryptu restore, który nie traktował instancji `3` jako pozbawionej warstwy migracyjnej. Nie wykonano żadnych komend na żywym klastrze.
- **Weryfikacja:** `git diff --check` z obsługą CRLF, składnia Bash skryptu restore, dockerizowany checker manifestów, render Kustomize wszystkich 14 instancji z potwierdzeniem patcha Firebase oraz kubeconform przeszły. Kubeconform: 502 zasoby, 276 valid, 0 invalid/errors, 226 skipped. Checker zgłasza wyłącznie znane, celowe ostrzeżenia o ręcznie przypiętych tagach instancji `3–14`.
- **Stan:** flagi `DIGEST_EMAIL_QUEUE_ENABLED`, `NOTIFICATION_BROADCAST_QUEUE_ENABLED` i `PAYMENT_REMINDER_QUEUE_ENABLED` nie są włączane tą zmianą. Przed zastosowaniem GitOps trzeba najpierw opublikować obraz aplikacji zawierający `run_notification_worker`; potem instancje `1` i `2` mogą zostać zaktualizowane automatycznie, a przypięte instancje promowane ręcznie.

## 2026-12-22: Kolejka payment reminders — etap 3

- **Zakres:** przypomnienia o płatnościach dostały trzeci job wspólnej kolejki, `payment.reminder`, za domyślnie wyłączoną flagą `PAYMENT_REMINDER_QUEUE_ENABLED`. Scheduler nadal tworzy i claimuje trwały rekord `PaymentReminderDelivery`, ale przy włączonej fladze zapisuje do Redis Streams wyłącznie identyfikatory delivery/due/recipient zamiast wysyłać push w procesie cyklicznym. `run_notification_worker` obsługuje ten job przez domenową funkcję bookkeeping.
- **Co się zmieniło:** worker odczytuje aktualny rekord dostarczenia i termin płatności z bazy, pomija wpis już wysłany, opłacony, anulowany albo skierowany do nieaktywnego odbiorcy, a treść oraz język powiadomienia odtwarza bezpośrednio przed wysyłką. Transporty pojedynczego FCM/WebSocket mają opcjonalny tryb `raise_errors`; błąd jednego kanału nie blokuje próby drugiego, ale wraca do mechanizmu retry. Błąd transportu przywraca rekord do `PENDING`, więc kolejny scheduler lub retry streamu może go ponowić. Przy błędzie enqueue scheduler zachowuje dotychczasową bezpośrednią ścieżkę jako fallback.
- **Uzasadnienie:** sama kolejka RAM-only nie może być jedynym źródłem prawdy dla cyklicznych przypomnień. Połączenie trwałego statusu `PaymentReminderDelivery` z Redis Streams daje szybkie retry i odporne odzyskiwanie: jeśli Redis utraci job, wpis pozostaje w stanie wysyłania i następny przebieg schedulera może zakolejkować go ponownie. Identyfikatory zamiast wyrenderowanej treści zmniejszają też ilość danych finansowych w Redis i zapobiegają wysyłaniu nieaktualnych przypomnień po opłaceniu lub anulowaniu terminu.
- **Bezpieczeństwo i referendum:** payload nie zawiera kwoty, nazwy płatności, treści powiadomienia, surowych głosów, kodów ani wyborów referendum. Dead-letter nadal zawiera wyłącznie metadane i klasę błędu. Semantyka pozostaje at-least-once, więc awaria między wysyłką a aktualizacją/ack może sporadycznie powielić przypomnienie.
- **Weryfikacja:** pełny `scripts/run_tests.py --no-playwright` zielony: Ruff lint/format, regression scan, architecture guard, UI guard, kontrola Tailwind, Django check, compilemessages, collectstatic, 1833 testy pytest i 449 testów Jest. Testy ukierunkowane objęły enqueue zamiast wysyłki w schedulerze, fallback po błędzie Redis, stabilny job ID z numerem próby, round-trip envelope, strict delivery, aktualizację `PaymentReminderDelivery`, powrót do `PENDING`, pominięcie anulowanego terminu oraz próbę WebSocket po błędzie FCM.
- **Spodziewany efekt:** scheduler nie wykonuje już zewnętrznej wysyłki w ścieżce objętej flagą, a przejściowe błędy FCM/WebSocket nie zatrzymują cyklu generowania terminów. Domyślna ścieżka bez flagi pozostaje synchroniczna i niezmieniona; produkcyjne włączenie wymaga wdrożonego workera ogólnego.

## 2026-12-22: Kolejka broadcastów FCM/WebSocket — etap 2

- **Zakres:** generyczna kolejka nie-czatowych powiadomien została przeniesiona do `core/notification_queue.py`; `home/notification_queue.py` zawiera już tylko digestowy envelope. Dodano job `notification.broadcast`, flagę `NOTIFICATION_BROADCAST_QUEUE_ENABLED` (domyślnie wyłączoną), dekodowanie opcji kanałów i odbiorców oraz obsługę joba w `run_notification_worker`. Transporty broadcastu mają opcjonalny tryb `raise_errors`, więc worker może ponawiać rzeczywiste błędy zamiast traktować je jak dostarczenie.
- **Co się zmieniło:** przy włączonej fladze `_dispatch_notification` zapisuje wyrenderowany payload FCM/WebSocket w Redis Streams i nie uruchamia bezpośredniego wątku. Przy błędzie enqueue następuje fallback do dotychczasowej ścieżki synchronicznej/wątkowej. Worker dostarcza oba niezależne kanały nawet wtedy, gdy pierwszy z nich zawiedzie, a dopiero potem zgłasza pierwszy błąd do mechanizmu retry. Uszkodzony lub nieobsługiwany wpis nie zatrzymuje odczytu streamu: jest przekazywany do wspólnej obsługi poison messages i po limicie prób trafia do dead-letter jako same metadane.
- **Uzasadnienie:** nienasycone broadcasty społecznościowe były kolejnym kandydatem po digescie, bo ich utrata przy restarcie procesu jest niepożądana, ale nie są transakcyjnymi komunikatami konta. Wspólny envelope i worker zmniejszają liczbę rozproszonych modeli asynchroniczności bez zmiany wyspecjalizowanej kolejki czatu.
- **Bezpieczeństwo i referendum:** payload zawiera tytuł, treść powiadomienia, adres kliknięcia, typ zdarzenia i zasadę wyboru odbiorców; nie zawiera surowych głosów, kodów ani wyborów referendum. Dead-letter nie kopiuje treści powiadomienia. Redis pozostaje obowiązkowo RAM-only, a dostarczenie ma semantykę at-least-once, więc awaria po wysyłce, ale przed ack, może sporadycznie powielić powiadomienie.
- **Weryfikacja:** pełny `scripts/run_tests.py --no-playwright` zielony: Ruff lint/format, regression scan, architecture guard, UI guard, kontrola Tailwind, Django check, compilemessages, collectstatic, 1825 testów pytest i 449 testów Jest. Ukierunkowane testy objęły enqueue i round-trip envelope, flagę włączoną/wyłączoną, fallback po błędzie Redis, strict delivery, próbę obu kanałów po błędzie FCM, retry, dead-letter oraz uszkodzony JSON bez zatrzymania workera.
- **Spodziewany efekt:** restart procesu nie powoduje cichej utraty zakolejkowanych broadcastów, a przejściowe błędy FCM/WebSocket są ponawiane. Domyślne zachowanie bez flagi pozostaje niezmienione; produkcyjne włączenie nadal wymaga wdrożonego `run_notification_worker` przez osobną zmianę GitOps.

## 2026-12-22: Rejestry źródeł dyskusji i grup realtime w czacie

- **Zakres:** `chat/discussion_sources.py` wprowadza rejestr źródeł pokoi dyskusyjnych z fabryką querysetu, checkerem uprawnień i opcjonalną regułę oczekiwanych członków naprawy. Rejestrują go aplikacje `board`, `glosowania`, `ankiety` i `tasks`; checker pokoju zadań jest teraz częścią źródła dyskusji. `repair_discussion_rooms` korzysta z rejestru zamiast bezpośrednich importów modeli domen. `core/realtime_state_registry.py` dostało rejestr providerów grup websocketowych, `obywatele` rejestruje grupę stanu pokoju audio, a `ChatConsumer` dołącza wszystkie zarejestrowane grupy bez importowania `obywatele.services`.
- **Co się zmieniło:** produkcyjny kod `chat` nie importuje już aplikacji domenowych. Komenda naprawcza zachowuje `--audit`, `--dry-run`, `--repair-source-data` i wymóg potwierdzenia backupu, ale źródła, uprawnienia i ewentualne reguły membershipu pochodzą z domenowych rejestracji. Format komunikatów websocketowych ani grupa użytkownika `user_<id>` nie zmieniły się; providerzy grup realtime mogą zwracać nazwę albo kolekcję nazw, które są deduplikowane w kolejności rejestracji.
- **Uzasadnienie:** bezpośrednie importy domen w `chat` utrwalały cykle zależności i blokowały dalsze porządkowanie modularnego monolitu. Rejestr przenosi wiedzę o modelach do aplikacji właścicielskich, a czat zostaje usługą komunikacyjną z jawnym kontraktem integracyjnym.
- **Weryfikacja:** pełny `scripts/run_tests.py --no-playwright` zielony: Ruff lint/format, regression scan, architecture guard, UI guard, kontrola Tailwind, Django check, compilemessages, collectstatic, 1815 testów pytest i 449 testów Jest. Ukierunkowane testy rejestru przechodzą również pod `pytest-xdist`; pierwotny błąd pełnego runnera dotyczył serializacji funkcji w etykiecie `subTest`, nie logiki produkcyjnej. `scripts/check_architecture.py` przechodzi bez przejściowych wyjątków dla `chat/consumers.py` i `repair_discussion_rooms.py`.
- **Spodziewany efekt:** nowe źródło dyskusji można dodać przez rejestrację w aplikacji domenowej bez zmiany `chat`, a grupy realtime są rozszerzalne bez kolejnych zależności zwrotnych. Reguła membershipu naprawy jest addytywna — pozwala uzupełnić brakujących członków bez automatycznego usuwania nadmiarowych.

## 2026-12-22: Kolejka Redis Streams dla digestu — etap 1

- **Zakres:** generyczne operacje consumer-group Redis Streams trafiły do `core/redis_streams.py` i są używane zarówno przez dotychczasową kolejkę czatu, jak i nową kolejkę digestu w `home/notification_queue.py`. Dodano osobny command `run_notification_worker`, stabilne ID/deduplikację jobów, claim porzuconych wpisów, retry do pięciu prób i stream dead-letter przechowujący wyłącznie metadane. `send_email_digest` korzysta z kolejki tylko przy `DIGEST_EMAIL_QUEUE_ENABLED=true`; domyślnie pozostaje dotychczasowa ścieżka. Compose i instrukcje opisują osobny worker.
- **Co się zmieniło:** kolejka przechowuje wyrenderowany digest i `user_id`, bez adresu e-mail odbiorcy; worker pobiera aktualny adres, ponownie sprawdza aktywność, rezygnację i częstotliwość, a znacznik digestu aktualizuje dopiero po obsłużeniu joba. Po ack treść jest usuwana ze streamu. Ponowne próby używają pending-entry claim po 60 sekundach; po limicie job trafia do dead-letter bez treści wiadomości. W logach są `job_id`, typ, liczba prób, status i czas, bez treści e-maila.
- **Uzasadnienie:** digest był pierwszą bezpieczną ścieżką poza transakcyjnymi e-mailami. Osobny worker izoluje awarie i nie ingeruje w specjalne scalanie/cooldown powiadomień czatu. Redis Streams zapewnia retry po restarcie workera, ale SMTP nadal ma semantykę at-least-once i może sporadycznie powielić e-mail po awarii między wysyłką a ack.
- **Bezpieczeństwo i referendum:** ta kolejka nie zawiera surowych głosów, kodów ani wyborów referendum. Może zawierać treść digestu w Redis do czasu przetworzenia; Redis musi nadal pozostać RAM-only. Dead-letter nie kopiuje treści digestu.
- **Weryfikacja:** `scripts/run_tests.py --no-playwright` zielony: 1804 testy pytest, 449 testów Jest, Ruff lint/format, regression scan, architecture guard, UI guard, kontrola wygenerowanego CSS, Django check, compilemessages i collectstatic. Dodatkowe testy etapowe objęły flagę/niezmieniony marker przy enqueue, stabilne ID, wysyłkę, aktualizację markera, retry, dead-letter bez treści oraz pominięcie wypisanych użytkowników.
- **Spodziewany efekt:** lokalnie/dewelopersko można włączyć trwałe przetwarzanie digestu bez zmiany domyślnego zachowania. Flaga produkcyjna pozostaje wyłączona do osobnej zmiany GitOps, która wdroży workera obok schedulera i HTTP.

## 2026-12-22: Provider preferencji powiadomień poza `core`

- **Zakres:** implementacja preferencji profilu została przeniesiona do `obywatele/notification_preferences.py` i jest rejestrowana w `ObywateleConfig.ready()`. `core/services/notifications.py` stało się generycznym kontraktem providera oraz helperami unsubscribe, `core/notification_preferences.py` deleguje odczyty preferencji do zarejestrowanej implementacji, a transport nie zna już pól ani relacji `uzytkownik`. Zapora architektury straciła wpis przejściowy `core/services/notifications.py -> obywatele`; `AGENTS.md` dokumentuje kontrakt i pozostały dług `presence/utils`.
- **Co się zmieniło:** decyzja o globalnym unsubscribe, kategoriach push, wyciszonych nadawcach, odbiorcach kategorii oraz filtrowaniu urządzeń telefon/desktop należy teraz do aplikacji profilu. `core` zachowuje stabilne operacje dla transportu i starych importerów, ale nie importuje `Uzytkownik` ani nie buduje zapytań po reverse relation profilu. Mapowanie kategorii na pola profilu jest częścią implementacji `obywatele`; nazwa taksonomii kategorii pozostaje wspólna.
- **Uzasadnienie:** preferencje powiadomień są cechą profilu obywatela, a nie generycznego mechanizmu dostarczania. Bez tej separacji kolejka powiadomień utrwaliłaby zależność `core -> obywatele` i pogłębiała cykle architektoniczne. Provider rejestrowany przy starcie zachowuje prostotę monolitu bez wprowadzania frameworka pluginów.
- **Weryfikacja:** pełny `scripts/run_tests.py --no-playwright` zielony: Ruff check/format, regression scan, architecture guard, UI guard, kontrola Tailwind, Django check, compilemessages, collectstatic, 1797 testów pytest i 449 testów Jest. Ukierunkowane zielone są 103 testy powiadomień/unsubscribe oraz 301 testów usług czatu, digestu i widoków obywateli; nowe testy pokrywają rejestrację providera, kontrakt fail-fast, delegowanie i zgodność kategorii z polami profilu.
- **Spodziewany efekt:** kolejka powiadomień i transporty mogą pozostać generyczne, a zmiany modelu profilu będą lokalne dla `obywatele`. Pozostałe użycia `user.uzytkownik` w `core/presence.py` i `core/utils.py` są jawnie oznaczone jako osobny dług, nie wzorzec dla nowego kodu.

## 2026-12-22: Rozdzielenie odpowiedzialności powiadomień w `core`

- **Zakres:** mechaniczny podział `core/notifications.py` na `core/notification_payloads.py`, `core/notification_policy.py`, `core/notification_preferences.py` i `core/notification_delivery.py`; w głównym module pozostały receiver sygnałów domenowych oraz fasada kompatybilności. Mapowanie kategorii na pola preferencji należy do modułu preferencji, a `AGENTS.md` dokumentuje nowy kontrakt architektoniczny.
- **Co się zmieniło:** budowa payloadu, ikon i wiadomości FCM, walidacja `PUSH_EVENTS` i throttling, odczyt preferencji oraz transporty FCM/WebSocket/e-mail mają osobne moduły. Publiczne nazwy pozostają dostępne przez `core.notifications`; semantyka synchronicznej i wątkowej wysyłki nie zmieniła się. Porównanie AST wszystkich 39 przeniesionych funkcji i klas z wersją przed podziałem wykazało identyczne definicje.
- **Uzasadnienie:** dotychczasowy god object mieszał integracje domenowe, polityki, preferencje i transport, co blokowało bezpieczne wprowadzenie kolejki powiadomień oraz przeniesienie preferencji profilu z `core`. Rozdzielenie odpowiedzialności bez zmiany zachowania obniża ryzyko kolejnych etapów planu architektury.
- **Weryfikacja:** pełny `scripts/run_tests.py --no-playwright` zielony: Ruff check/format, regression scan, architecture guard, UI guard, kontrola Tailwind, Django check, compilemessages, collectstatic, 1792 testy pytest i 449 testów Jest. Dodatkowo zielone są ukierunkowane 362 testy receiverów domenowych, 115 testów powiadomień/unsubscribe/referendum i 75 testów usług czatu.
- **Spodziewany efekt:** kolejne prace nad providerem preferencji i retryable workerem będą dotyczyły wąskich modułów zamiast jednego pliku; istniejące aplikacje zachowują dotychczasowy interfejs `core.notifications`.

## 2026-12-22: Automatyczna kontrola głosu w rozmowie grupowej

- **Zakres:** serwerowy arbiter floor w `obywatele/services.py` i endpoint `POST /obywatele/audio/floor/`, propagacja przez `/chat/stream/`, token LiveKit oraz polling presence, klient `citizens_list.js`, ikony i etykiety mikrofonu, powiązanie transkrypcji, dokumentacja audio/UI, tłumaczenia oraz testy Django i Jest.
- **Co się zmieniło:** pierwsza osoba wykryta jako mówiąca automatycznie otrzymuje floor bez klikania; właściciel mediów wysyła heartbeat mowy co sekundę, a końcowy heartbeat na początku ciszy kotwiczy trzysekundową karencję. Serwer rozstrzyga pierwszy claim atomowo w cache i zwraca publiczny, pseudonimizowany stan z `updated_at`; klienci ignorują stare komunikaty i domykają wygaśnięcie lokalnym timerem. Pozostali uczestnicy mają chwilowo wyciszoną publikację LiveKit, ale analizator używa klonu toru, więc klient nadal rozpoznaje próbę wejścia w słowo. Taka próba daje wyłącznie lokalne, ostre „beep beep" raz na epizod mówienia, a po zwolnieniu floor łagodne „beep" słyszą tylko osoby, które wcześniej próbowały mówić. Posiadacz głosu używa `fa-microphone-lines`, zablokowani `fa-microphone-lines-slash` z ostrzegawczym kolorem i zlokalizowanymi etykietami. Transkrypcja jest dostępna tylko dla właściciela floor, więc niesłyszalne wtrącenia nie trafiają do dokumentu. Odroczona głosowa kolejka z numerowaną podniesioną ręką jest opisana w `docs/AUDIO.md`, ale świadomie nie zaimplementowana.
- **Uzasadnienie:** reaktywne wykrywanie nakładających się głosów działałoby za późno, a sterowanie wyłącznie w przeglądarce nie utrzymałoby spójności między kartami i urządzeniami. Serwerowy, lekki arbiter daje przewidywalne pierwszeństwo pierwszego mówcy bez przycisków ani schedulera; kooperacyjne wyciszenie klienta jest wystarczające dla zaufanego klienta v1, a ograniczenia wobec złośliwego klienta są jawnie udokumentowane.
- **Weryfikacja:** pełny `scripts/run_tests.py` zielony: Ruff check/format, regression scan, architecture guard, UI guard, kontrola Tailwind, Django check, compilemessages, collectstatic, 1792 testy pytest, 449 testów Jest oraz Playwright (67 zaliczonych, 18 pominiętych). Ukierunkowane testy obejmują first-speaker-wins, zwolnienie i przejęcie floor, odrzucenie niegotowej sesji i niepoprawnego payloadu, migawkę w presence/tokenie, wyciszenie przerywającego, lokalne sygnały, publikację już wyciszonego mikrofonu dla VAD oraz zatrzymanie transkrypcji poza właścicielem floor.
- **Spodziewany efekt:** rozmowa grupowa ma jednego słyszalnego mówcę bez ręcznego zarządzania kolejnością; po trzech sekundach ciszy mikrofony pozostałych odblokowują się, osoby przerywające dostają zrozumiałe lokalne sygnały, a transkrypcja pozostaje zgodna z tym, kogo uczestnicy faktycznie słyszeli.

## 2026-12-22: Przeniesienie transkrypcji spotkań do aplikacji `meetings`

- **Zakres:** nowa aplikacja `meetings` przejęła komplet istniejącej domeny transkrypcji bez zmiany zachowania: stan i zapis segmentów (`meetings/services/transcription.py`), analizę NVIDIA (`meetings/services/transcription_analysis.py`), format dziennego dokumentu (`meetings/services/documents.py`), endpointy REST, command `analyze_transcription`, moduł `meetings/static/meetings/js/transcription.js` oraz testy wcześniej rozłożone między `core`, `board` i `chat`. `board` nie zna już formatu transkrypcji; pozostaje generycznym modelem posta/dokumentu używanym przez `meetings`. Kanoniczne adresy są pod `/meetings/api/transcription/`, a stare `/chat/api/transcription/...` działają przejściowo jako cienkie aliasy dla otwartych zakładek. Initial state websocketu jest złożony przez nowy `core.realtime_state_registry`: `meetings` rejestruje dostawcę `transcription_state`, więc `chat` nie importuje aplikacji domenowej. Cache keys (`meeting_transcription:*`), nazwa command, harmonogram, katalog `transkrypcje`, protokół websocket i format dokumentu pozostały bez zmian.
- **Uzasadnienie:** transkrypcja w `core` importowała `board`, a endpointy i integracja websocket w `chat` importowały `obywatele`, pogłębiając cykle zależności. Przeniesienie wykonuje Fazę 1 planu architektury i pozwoliło usunąć trzy wpisy z przejściowej allowlisty zapory importów. Aliasowane stare adresy ograniczają ryzyko deploymentu przy otwartych kartach przeglądarki.
- **Spodziewany efekt:** domena spotkań ma jednego właściciela, `core` jest bliżej roli warstwy wspólnej, a `chat` pozostaje transportem komunikacji bez wiedzy o polach domenowych. Istniejące operacje ASR, analizy nocnej i dokumentów dziennych powinny działać identycznie jak przed przeniesieniem.
- **Weryfikacja:** pełny `scripts/run_tests.py --no-playwright` zielony: Ruff check/format, regression scan, architecture guard, UI guard, kontrola Tailwind, Django check, compilemessages, collectstatic, 1791 testów pytest i 449 testów Jest. Dodatkowo 3/3 testy rejestracji initial state i samego rejestru zielone; testy endpointów obejmują nowe kanoniczne adresy oraz przejściowe aliasy `/chat/api/transcription/...`.

## 2026-12-22: Diagnostyka i korekcyjne retry wygładzania transkrypcji

- **Zakres:** `core/services/transcription_analysis.py`, testy `core/test_transcription_analysis.py`, dokumentacja operacyjna `docs/AUDIO.md` i ten log.
- **Co się zmieniło:** błędy walidacji wygładzania są teraz typowane jako `SmoothingValidationError` i niosą techniczny kontekst bez treści transkrypcji ani nazwisk uczestników: numer partii, lokalny i globalny indeks wpisu, etykietę czasu, numer próby oraz liczby znaków wejścia, wyjścia, limitu i przekroczenia. Prompt wygładzania wprost zakazuje wydłużania wpisu, a po odrzuceniu odpowiedzi kolejna próba dostaje dodatkową instrukcję korekcyjną z bezpiecznym powodem walidacji — m.in. przypomnienie, aby nie kopiować `time`/`speaker` do `text`, nie dodawać streszczeń ani nie przekraczać długości wejścia. Logika zapisu dokumentu pozostaje bez zmian: błąd nadal przerywa przetwarzanie przed jakimkolwiek nadpisaniem.
- **Uzasadnienie:** produkcyjne przetworzenie dokumentu `transkrypcje-2026-12-21` (instancja 12, post 35, ok. 115 tys. znaków, 499 wpisów, 19 partii) dwukrotnie kończyło się po kilku minutach ogólnym `NVIDIA transcript smoothing entry is too long`. Nie było wiadomo, która partia i wpis powodują błąd ani czy model dopisuje metadane, parafrazuje czy halucynuje; identyczne retry bez informacji zwrotnej nie było skuteczne. Prostsze dzielenie nie rozwiązywało problemu, bo najdłuższy pojedynczy wpis miał tylko 462 znaki, a chunki już były stosowane.
- **Weryfikacja:** `pytest core/test_transcription_analysis.py -n 0` — 19 testów zielonych, w tym diagnostyka długości bez ujawniania treści/nazwisk, instrukcja korekcyjna w kolejnej próbie oraz globalny indeks wpisu dla błędu w drugiej partii; Ruff check i format dla zmienionych plików Python zielone; `manage.py check --settings=zzz.test_settings` z bazą w pamięci zielony.
- **Spodziewany efekt:** jeśli błąd się powtórzy po wdrożeniu, log schedulera wskaże konkretną partię i wpis do inspekcji bez zapisu poufnej treści w logach, a część przejściowych błędów modelu zostanie skorygowana automatycznie zamiast przerywać całe nocne przetwarzanie.

## 2026-12-22: Zapora importów architektonicznych z ratcheting baseline

- **Zakres:** nowy `scripts/check_architecture.py` analizuje AST produkcyjnych plików aplikacji i egzekwuje kierunek zależności modularnego monolitu: `core` nie może importować domen, `chat` nie może znać aplikacji domenowych, a aplikacje domenowe nie mogą importować warstwy kompozycji `home`/`zzz`. Obecne naruszenia są przypięte w jawnej allowliście przejściowej jako ratchet — nie wolno im się rozprzestrzeniać na kolejne pliki, a po naprawie wpis trzeba usunąć. Kontrola została podpięta do pre-commit, pełnego runnera, CI oraz dokumentacji weryfikacji.
- **Uzasadnienie:** przegląd architektury pokazał cykle zależności między `core`, `chat` i aplikacjami domenowymi. Przed rozpoczęciem przenosin kodu trzeba zablokować pogłębianie problemu; automatyczna kontrola jest tańsza i bardziej wiarygodna niż wyłącznie review.
- **Spodziewany efekt:** nowe importy łamiące kontrakt zatrzymają commit/CI natychmiast, a istniejący dług będzie mógł wyłącznie maleć wraz z kolejnymi fazami planu architektury.
- **Weryfikacja:** `scripts/check_architecture.py` zwraca OK dla obecnego baseline; Ruff check i format dla zmienionych plików Python zielone.

## 2026-12-22: Automatyczna miesięczna aktualizacja katalogu miejscowości w schedulerze

- **Zakres:** `zzz/scheduler.py` — nowe zadanie `import_localities` uruchamiane cronowo pierwszego dnia miesiąca w nocy (od 03:00, rozłożenie instancji co 7 minut, więc czternaście instancji kończy przed 04:31 i nie pobiera z GeoNames jednocześnie) oraz jednorazowe zadanie bootstrapowe `import_localities_bootstrap`, które dwie minuty po starcie schedulera sprawdza `Locality.objects.exists()` i przy pustym katalogu odpala import od razu. Oba zadania wykonują `import_localities --download` pod wspólną blokadą `_db_lock` jak inne ciężkie zadania; parsowanie numeru instancji wydzielone do `_parse_instance_number` współdzielonego z istniejącym rozłożeniem zadań dziesięciominutowych; `_run_command` akceptuje teraz argumenty komendy. Dokumentacja w `docs/LOCALITY_CATALOG.md`.
- **Uzasadnienie:** katalog GeoNames nie jest zasilany migracjami i dotychczas wymagał ręcznego importu per środowisko — produkcyjne instancje pozostawione bez importu zwracały puste wyniki wyszukiwania miejscowości, co blokowało onboarding i edycję profilu („Brak pasujących miejscowości" / „wybierz miejscowość z listy"). Zadanie w schedulerze aplikacji zamiast CronJoba w klastrze, bo projekt już przeniósł wszystkie zadania cykliczne do APScheduler — jedna zmiana pokrywa wszystkie instancje i środowiska deweloperskie bez zmian w GitOps.
- **Spodziewany efekt:** po wdrożeniu instancje z pustym katalogiem zasilą się automatycznie przy pierwszym restarcie procesu `run_scheduler`, a katalog będzie odświeżany co miesiąc bez interwencji operatora. Importy nocą ograniczają wpływ blokad zapisu SQLite na ruch użytkowników.
- **Weryfikacja:** 24 testy `zzz/tests/test_scheduler.py` zielone, w tym nowe: miesięczny cron w pierwszą noc miesiąca z rozłożeniem instancji (14 unikalnych slotów, instance-1 o 03:00, instance-14 o 04:31), rejestracja zadania bootstrapowego z `run_date`, import pod `_db_lock` z argumentem `--download`, bootstrap pomija import przy zapełnionym katalogu, odpala przy pustym i toleruje błędy bazy.

## 2026-12-21: Czat jako strona boostowana — udostępnianie ekranu i audio przetrwują nawigację

- **Zakres:** `/chat/` przestał być granicą pełnej nawigacji — wejście i wyjście z czatu podmienia `<body>` przez HTMX jak każda inna strona, więc dokument przeglądarki przeżywa nawigację, a z nim `MediaStream` udostępniania ekranu i połączenie audio LiveKit. Usunięto wykluczenia `/chat/` z `htmx.config.disableSelector`, przywrócono `hx-boost` na stronach czatu i odblokowano `wkNavigate`. `chat.js` i `handlers.js` przeszły restrukturyzację na lifecycle mount/unmount napędzany MutationObserverem obecności `.tw-chat-rooms` (wzorzec z `chat-embedded.js`): moduły ES nie re-ewaluują się po swapie, więc listenery window/document-level są podpinane symetrycznie tylko na czas mountu, unmount wysyła `leave` aktywnego pokoju (współdzielony socket przeżywa nawigację — bez leave wiadomości płynęłyby w próżnię), czyści timery i resetuje stan modułowy. `WsApi` dostał `dispose()` zdejmujący subskrypcje z websocket-magazynu. Listenery `handlers.js` wiązane są per-mount przez rejestr `listenChat` — delegacja aktywna poza `/chat/` powodowałaby podwójne akcje, bo embedded chat używa tych samych klas (`.tw-send-message`, `.tw-fmt-btn`). `initFormattingToolbar` dostał `dispose()` dla listenera `selectionchange`. Poprawiono też znaleziony w audycie błąd: continuation in-flight joinu nie sprawdzała generacji mountu — przy unmount w trakcie joinu wskrzeszała stan na martwym DOM i nie wysyłano leave, bo `CurrentRoomId` nie był jeszcze ustawiony; teraz continuation wykrywa zmianę generacji i kompensuje leave fire-and-forget (komendy FIFO na tym samym sockecie). Rejoin po remount bierze pokój z hasha URL (deep linki działają), a przy czystym `/chat/` z ostatnio używanego. Aktualizacja kontraktów w `AGENTS.md` i `docs/AUDIO.md` (nowa sekcja „Ciągłość dokumentu przy nawigacji").
- **Uzasadnienie:** zgłoszenie użytkownika — przejście do czatu zrywało udostępnianie ekranu. To twardy constraint platformy: `MediaStream` umiera z dokumentem, a specyfikacja `getDisplayMedia` zabrania trwałej zgody, więc żadna aplikacja webowa nie może przenieść przechwytywania przez pełne przeładowanie — jedyna realna naprawa to nie zabijać dokumentu. Przy okazji znika cała procedura handoffu audio dla przejść czatowych: `pagehide` nie odpala się przy nawigacji boostowanej, połączenie LiveKit płynie bez przerwy, a wejście do pokoju jest niemal natychmiastowe, bo socket nie jest zamykany.
- **Spodziewany efekt:** w trakcie rozmowy z udostępnianiem ekranu przejście na czat i powrót nie przerywa ani transmisji ekranu, ani dźwięku. Czat po powrocie otwiera ostatnio używany pokój, deep linki `/chat/#room_id=X` działają jak wcześniej, historia back/forward odtwarza stronę czatu z cache HTMX (rejoin odświeża wiadomości). Pełny reload strony czatu zachowuje się identycznie jak dotychczas.
- **Weryfikacja:** 7 nowych testów Jest lifecycle w wzorcu eval-source (prawdziwy kod `chat.js` z wstrzykniętymi zależnościami): mount z auto-joinem, leave+dispose przy unmount, remount z nową instancją WsApi i rejoinem ostatniego pokoju, deep link z hashu, symetria listenerów window/media po trzech cyklach mount/unmount, leave kompensujący przy unmount w trakcie joinu, brak instancji bez DOM czatu. Pełny `scripts/run_tests.py` zielony: Ruff, regression scan, UI guard, kontrola Tailwind, Django check, compilemessages, collectstatic, 1775 pytest i 444 Jest. Nowy spec `e2e/chat-boost-navigation.spec.js` (mobile+desktop): marker na `window` przetrwuje wejście, wyjście i powrót na czat — dokument nie umiera — a auto-join przywraca pokój bez klikania; pełny zestaw Playwright zielony (67 passed, 0 failed), w tym zaktualizowany test nawigacji z aktywności, który wcześniej piął stary kontrakt pełnego reloadu. Do weryfikacji ręcznej na żywym systemie: udostępnić ekran w rozmowie, przejść na `/chat/` i z powrotem — transmisja i dźwięk powinny płynąć bez przerwy.

## 2026-12-21: Automatyczne wyciszenie jedynego aktywnego mikrofonu po 5 minutach

- **Zakres:** `citizens_list.js` odmierza 5 minut (`SOLO_MIC_AUTO_MUTE_MS`), gdy użytkownik jest jedyną osobą z włączonym mikrofonem, i wycisza go wtedy przez standardową ścieżkę `applyMutedPreference` z toastem wyjaśniającym przyczynę. Ocena warunku dzieje się w `updatePresence` na scalonych stanach mikrofonów z presence i LiveKit; timer startuje od nowa po przerwaniu i ponownym zaistnieniu warunku, a ręczne wyciszenie, opuszczenie pokoju albo `pagehide` anulują go. Etykieta toastu w `base.html` z tłumaczeniem w `django.po`, dokumentacja w `docs/AUDIO.md`.
- **Uzasadnienie:** zgłoszenie użytkownika — po zakończonej rozmowie zdarza się zapomnieć o wyciszeniu mikrofonu, a otwarty mikrofon jednej osoby nie niesie wartości, bo nikt inny nie mówi. Użytkownik odrzucił kryteria oparte na ciszy/detekcji mowy i wybrał regułę „jedyna osoba z włączonym mikrofonem".
- **Spodziewany efekt:** mikrofon zapomniany po rozmowie wycisza się sam po 5 minutach, o ile nikt inny nie ma włączonego mikrofonu; w trakcie normalnej rozmowy (co najmniej dwie osoby odciszone) mechanizm nigdy nie odpala. Klucz presence jest per konto, więc drugie urządzenie tej samej osoby nie liczy się jako inny uczestnik. Świadome ograniczenie: osoba oczekująca samotnie w pokoju z włączonym mikrofonem również zostanie wyciszona po 5 minutach — zgodnie z literalną regułą.
- **Weryfikacja:** cztery nowe testy Jest: auto-mute dokładnie po 5 minutach z toastem, brak auto-mute przy aktywnym mikrofonie innej osoby, restart timera po chwilowym odciszeniu cudzego mikrofonu, anulowanie timera przy ręcznym wyciszeniu. Pełny zestaw Jest `citizens_list.test.js` (58 testów) zielony; `node --check`, `compilemessages`, `regression_scan.py`, `ui_guard.py` i Django check zielone.

## 2026-12-21: Handoff zwalnia lease własności audio zamiast go odnawiać

- **Zakres:** serwerowy heartbeat readiness (`obywatele/views/audio.py`) przy `handoff: true` nie odnawia już lease własności mediów, tylko zwalnia go warunkowo przez nowe `_release_audio_ownership_if_owner` (`obywatele/services.py`) — wyłącznie gdy lease należy do umierającej sesji, więc handoff sesji pasywnej nie rusza własności żywego właściciela. Bez zmian po stronie klienta, w modelu first-owner-wins ani w ścieżce transferu po wygaśnięciu.
- **Uzasadnienie:** zgłoszenie użytkownika — po przejściu do `/chat/` w trakcie rozmowy głosowej zamiera dźwięk w obu kierunkach. `/chat/` jest granicą pełnej nawigacji, więc strona przeładowuje się, a odtworzona sesja dostaje nowe `session_id` (ciągłość id zachowana jest tylko dla reloadu). Tymczasem heartbeat handoff wysyłany przy `pagehide` odnawiał lease właściciela do pełnych 90 s dokładnie w momencie śmierci starej sesji — nowa sesja nie mogła przejąć własności (`cache.add` przegrywa) i lądowała w roli pasywnej na 90-120 s: token bez granta `microphone` (nikomu nie słychać użytkownika) oraz klient bez podpiętego zdalnego audio (użytkownik nie słyszy rozmówców). Mechanizm jest niezależny od przeglądarki; zaobserwowana różnica Chrome/Firefox wynika najpewniej z czasowych zbiegów okoliczności (moment nawigacji względem cyklu heartbeatu zmienia długość martwego okna o dziesiątki sekund).
- **Spodziewany efekt:** po pełnej nawigacji (wejście na `/chat/`, ale też przeładowanie strony) odtworzona sesja przejmuje własność mediów przy pierwszym heartbeatcie albo pobraniu tokenu, więc dźwięk wraca w ciągu sekund od załadowania strony zamiast po 1,5-2 minutach. Gdy heartbeat `pagehide` nie dotrze do serwera (keepalive odrzucone, sieć), zachowanie pozostaje jak dotychczas — transfer po wygaśnięciu lease — czyli brak regresji. Usunięto też przypadkowy pusty plik `nul` w katalogu głównym (artefakt Windows), który zatrzymywał `ui_guard.py` na zarezerwowanej nazwie urządzenia.
- **Weryfikacja:** trzy nowe testy Django: handoff właściciela zwalnia lease i następca z nowym id przejmuje własność natychmiast, handoff nie wywołuje `_claim_audio_ownership` wcale, handoff sesji pasywnej pozostawia lease nietknięty. Pełny `scripts/run_tests.py --no-playwright` zielony: Ruff check/format, regression scan, UI guard, kontrola Tailwind, Django check, compilemessages, collectstatic, 1775 testów pytest i 433 testy Jest. Do weryfikacji ręcznej na żywym systemie: rozmowa głosowa, przejście do `/chat/` w trakcie — dźwięk powinien wrócić w ciągu kilku sekund od załadowania strony.

## 2026-12-21: Mono capture jako zabezpieczenie przed podwójnym głosem z Firefoksa

- **Zakres:** domyślne opcje przechwytywania mikrofonu pokoju obywateli otrzymały `channelCount: 1`; backend przekazuje wartość w `capture_options` jako konfigurowalne `CITIZENS_AUDIO_CHANNEL_COUNT` (domyślnie 1), a klient akceptuje z serwera wyłącznie dodatnie liczby całkowite. `docs/AUDIO.md` opisuje powód, ograniczenia korekcji echa w Firefox oraz praktyczne zalecenia (słuchawki/domyślne wyjście systemowe, włączone tłumienie szumów).
- **Uzasadnienie:** Firefox potrafi domyślnie pozyskiwać mikrofon w stereo, gdy urządzenie udostępnia dwa kanały. W rozmowie głosowej stereo nie daje korzyści, a różnice fazy między kanałami albo osobne wejścia interfejsu audio mogą brzmieć jak pogłos/„podwojenie" i utrudniać pracę korekcji echa.
- **Spodziewany efekt:** przeglądarki są proszone o mono przy nadawaniu mowy, co zmniejsza ryzyko efektu podwójnego głosu z Firefoksa i daje prostszy sygnał dla przetwarzania audio. Zmiana nie usuwa w całości akustycznego echa z głośników ani ograniczeń samej przeglądarki — echo cancellation nadal wykonuje się wyłącznie po stronie nadawcy.
- **Weryfikacja:** `node --check` kontrolera i testu; 54 testy Jest `citizens_list.test.js` zielone, w tym walidacja ignorowania nieliczbowego `channelCount` i przyjmowania liczbowej wartości serwerowej; 35 testów `CitizenAudioTokenViewTest` oraz — po dodaniu asercji przekazywania `capture_options` — pojedynczy test tokena zielone; Ruff dla zmienionych plików Pythona i Django check z `zzz.test_settings` zielone.

## 2026-12-21: Odróżnienie podglądu cudzego ekranu od własnego udostępniania

- **Zakres:** wskaźnik `[data-citizens-screen-share-indicator]` w `base.html`, synchronizacja jego stanu w `citizens_list.js`, test `citizens_list.test.js` oraz dokumentacja UI.
- **Uzasadnienie:** wskaźnik pokazywania/ukrywania cudzej transmisji używał glifu monitora `fa-display`, identycznego jak przycisk własnego udostępniania ekranu, co zaciemniało rozróżnienie obu akcji.
- **Spodziewany efekt:** przycisk podglądu pokazuje `fa-eye`, gdy overlay jest widoczny, oraz `fa-eye-slash`, gdy jest ukryty; `fa-display` pozostaje wyłącznie ikoną udostępniania własnego ekranu i tytułu overlayu.
- **Weryfikacja:** 54/54 testów Jest `citizens_list.test.js`, `node --check` dla skryptu i testu, `npm run build:css`, `scripts/check_generated_css.py`, `scripts/regression_scan.py`, `scripts/ui_guard.py` oraz Django check w `zzz.test_settings` — wszystkie zielone.

## 2026-12-21: Resize overlayu udostępniania za wszystkie krawędzie

- **Zakres:** `citizens_list.js` rozpoznaje kierunek skalowania w strefie 10 px przy wszystkich krawędziach i narożnikach overlayu udostępnionego ekranu, przelicza rozmiar względem przeciwległej krawędzi oraz zmienia kursor zgodnie z kierunkiem gestu. Prawy dolny uchwyt i obsługa strzałek z klawiatury pozostają zachowane. `tailwind.css` otrzymał regułę dziedziczenia kursora podczas gestu, a `base.html` poprawkę błędnie zamkniętego atrybutu `aria-label` uchwytu. Kontrakt zaktualizowano w `docs/UI_STANDARDS.html` i `docs/UI_DEVELOPMENT_GUIDE.md`.
- **Uzasadnienie:** dotychczas skalowanie działało wyłącznie za prawy dolny róg, co było nieergonomiczne szczególnie wtedy, gdy ten róg znajdował się poza wygodnym zasięgiem kursora.
- **Spodziewany efekt:** na desktopie okienko można rozciągać za lewą, prawą, górną i dolną krawędź oraz za wszystkie narożniki; przeciwległa krawędź pozostaje nieruchoma, a rozmiar nadal jest ograniczony viewportem i minimum 260×180 px. Zachowanie na mobile oraz przesuwanie za nagłówek są bez zmian.
- **Weryfikacja:** pełny zestaw Jest zielony (433 testy), w tym rozszerzony scenariusz wszystkich ośmiu kierunków oraz górnej krawędzi w nagłówku; `node --check`, `npm run build:css`, `check_generated_css.py`, `regression_scan.py` i `ui_guard.py` zielone.

## 2026-12-20: Metadane dokumentu — pary autor/utworzenie i aktualizacja

- **Zakres:** w `_post_detail_meta.html` etykiety metadane szczegółów dokumentu pogrupowano w pary `(Autor, Utworzenie)` i `(Zaktualizowane przez, Zaktualizowane)`, a kolejne etykiety (kategoria, ważny, widoczność) pozostają pojedynczymi elementami w tym samym rzędzie. W `tailwind.css` dodano klasę `tw-detail-meta-pair` — wewnętrzny kontener `inline-flex` z `gap: inherit`, dzięki czemu para etykiet zawija się jako całość względem pozostałych elementów, a na bardzo wąskich ekranach jej elementy mogą przejść na osobne linie.
- **Uzasadnienie:** poprzednia kolejność oddzielała autora od daty utworzenia i osobę aktualizującą od daty aktualizacji, co utrudniało skojarzenie „kto / kiedy". Nawiasy w żądaniu określały jedynie jednostki zawijania — stąd para jest kontenerem elastycznym, a nie nienaruszalnym blokiem.
- **Spodziewany efekt:** na szczegółach dokumentu autor stoi obok daty utworzenia, a edytor obok daty aktualizacji; para nie rozdziela się między wierszami przy zwykłym zwężaniu ekranu, lecz na bardzo małych ekranach każda etykieta może zająć osobną linię. Widok publiczny (bez autora i edytora) renderuje te same daty w niezmienionej kolejności logicznej.
- **Weryfikacja:** `npm run build:css`, `scripts/regression_scan.py`, `scripts/ui_guard.py` oraz `pytest board/test_views.py` (29 testów) zielone.

## 2026-12-20: Etykieta „Updated by" → „Editor" w metadanych dokumentu

- **Zakres:** widoczna etykieta osoby ostatnio edytującej dokument w `_post_detail_meta.html` zmieniona z „Updated by" na „Editor" (w lokalizacji polskiej „Redaktor"); `title` atrybutów analogicznie. `verbose_name` pól `updated_by` w modelach pozostaje bez zmian — to nazwa pola w panelu, nie etykieta UI.
- **Uzasadnienie:** „Zaktualizowane przez" było nieintuicyjne dla użytkownika; „Redaktor" krócej i jaśniej oddaje rolę.
- **Spodziewany efekt:** etykieta czytelniejsza; `django.po` zregenerowany przez `makemessages` (stąd normalizacja zawijania wierszy w całym pliku) z ręcznie ustawionym `msgstr "Redaktor"` dla nowego `msgid "Editor"` — makermessages nadał mu fuzzy „Edytuj".
- **Weryfikacja:** `compilemessages` i sprawdzenie `gettext('Editor') == 'Redaktor'`.
- **Uzupełnienie:** etykieta daty zmieniona z „Updated" na „Update" (w polskim „Aktualizacja"), wyłącznie w metadanych dokumentu — `msgid "Updated"` pozostaje używany w liście dokumentów i szczegółach wydarzeń.

## 2026-12-20: Pytanie o zgodę na mikrofon przy włączeniu bez kworum

- **Zakres:** `citizens_list.js` — kliknięcie włączenia mikrofonu przy niepołączonym pokoju (typowo: oczekiwanie na drugie konto, bo LiveKit łączy się dopiero przy kworum dwóch gotowych kont) wywołuje preflight `getUserMedia({audio: true})` i natychmiast zwalnia strumień, więc przeglądarka pyta o zgodę w momencie kliknięcia zamiast w środku późniejszej rozmowy. Preflight jest pomijany, gdy pokój jest aktywny albo właśnie się łączy (prompt obsługuje wtedy prawdziwe przechwytywanie LiveKit), i nigdy nie uruchamia się z automatycznych przepływów (przywracanie sesji, synchronizacje `wk:citizens-audio-mute`), więc prompt nie może pojawić się bez gestu użytkownika. Odmowa zgody albo brak `navigator.mediaDevices` (kontekst bez HTTPS/localhost) cofa stan mikrofonu na wyciszony i pokazuje toast z nowym tłumaczonym komunikatem (`data-microphone-permission-failed-label` w `base.html`) — wcześniej niepowodzenie pozyskania mikrofonu failowało w ciszy tylko z `console.warn`. Zachowanie udokumentowane w `docs/AUDIO.md`.
- **Uzasadnienie:** testujący samodzielnie (jedno konto) nigdy nie widział pytania o mikrofon, bo pokój LiveKit nie łączy się bez kworum, a bez połączenia `setMicrophoneEnabled` nie dociera do `getUserMedia`. Wyglądało to jak zepsuty mechanizm zgód, a dodatkowo pierwsza realna rozmowa zaczynała się od systemowego promptu w nieprzewidywalnym momencie — dopiero gdy drugie konto dołączyło.
- **Spodziewany efekt:** kliknięcie mikrofonu w oczekiwaniu na rozmówców od razu pokazuje pytanie przeglądarki o zgodę; po jej udzieleniu wejście do rozmowy po uzyskaniu kworum nie wymaga już żadnego pytania. Odmowa daje czytelny toast zamiast cichego cofnięcia przycisku. Bez zmian w architekturze pokoju, kworum, tokenach ani modelu własności mediów — preflight dotyczy wyłącznie uprawnienia przeglądarki, nie przechwytywania.
- **Weryfikacja:** trzy nowe testy Jest: preflight przy włączaniu solo (strumień zwalniany, brak toastu), revert i toast przy odmowie, brak preflightu przy synchronizacji stanu bez kliknięcia; dotychczasowe testy połączonego pokoju (bez `mediaDevices`) potwierdzają, że preflight nie odpala się, gdy przechwytywanie LiveKit obsługuje prompt. Pełny `scripts/run_tests.py --no-playwright` zielony: Ruff check/format, regression scan, UI guard, kontrola Tailwind, Django check, compilemessages, collectstatic, 1772 testy pytest i 433 testy Jest.

## 2026-12-19: Edytor rich text działa po nawigacji HTMX — globalne skrypty widgetów

- **Zakres:** `richtext-input.js` i `textarea-counter.js` są ładowane globalnie w `home/base.html` — tak jak już `form-autosave.js` i skrypty `tw-*` — zamiast przez `Media` widgetu renderowane w bloku `extra_css` w `<head>`. Klasy `Media` obu widgetów usunięte, co eliminuje podwójne wykonanie przy pełnym załadowaniu strony formularza. Regresja E2E obejmuje pełny przepływ: wejście do edycji działania wyłącznie kliknięciami w aplikacji (boost), wpisanie treści w edytorze, synchronizację ukrytego pola i zapis opisu widoczny na stronie szczegółu. Kontrakt udokumentowany w `docs/UI_DEVELOPMENT_GUIDE.md`.
- **Uzasadnienie:** HTMX przy podmianie `<body>` całkowicie wycina `<head>` odpowiedzi, więc skrypty widgetów dostarczane przez `{{ form.media }}` docierały do strony wyłącznie przy pełnym przeładowaniu. Po nawigacji wewnątrz aplikacji edytor rich text nigdy się nie inicjalizował: wpisana treść nie synchronizowała się do ukrytego pola formularza i serwer zapisywał starą wartość — użytkownik zgłosił, że zmiana opisu działania oczekującego się nie zapisuje. Skrypty były zaprojektowane jako sesyjno-globalne (samoinicjalizacja i reinicjalizacja na zdarzeniu `wk:page-content-loaded`), czego dowodzi też obecność `form-autosave.js` w `base.html`; widget zakładał zresztą globalne DOMPurify od początku. Błąd dotyczył wszystkich formularzy z `RichTextWidget` (Działania, Ankiety, Wydarzenia), a liczniki znaków w Głosowaniach traciły animację licznikową.
- **Spodziewany efekt:** edycja opisu działania, ankiety czy wydarzenia zapisuje się niezależnie od tego, czy użytkownik trafił do formularza pełnym przeładowaniem czy nawigacją wewnątrz aplikacji; liczniki znaków działają w obu ścieżkach. Bez zmian w modelu danych, widokach, uprawnieniach ani sanitizacji HTML.
- **Weryfikacja:** nowa regresja E2E padała przed poprawką na asercji synchronizacji ukrytego pola (timeout), a po poprawce przechodzi wraz z pozostałymi testami specu. Pełny `scripts/run_tests.py` zielony: Ruff check/format, regression scan, UI guard, kontrola Tailwind, Django check, compilemessages, collectstatic, 1772 testy pytest, 430 testów Jest i 63 testy Playwright (18 pominiętych) — nowa regresja w obu projektach przeglądarkowych.

## 2026-12-19: Sekcyjne guziki edycji i dwukolumnowe kafelki w szczegółach działania

- **Zakres:** strona szczegółów działania trafia do siatki `lg:tw-grid-cols-2`, więc karty opisu, specyfikacji, planowania, notatek i podzadań układają się w dwóch kolumnach na dużych ekranach i w jednej na mniejszych. Termin wykonania przeniesiony z siatki specyfikacji do nowej karty „Szczegóły planowania" obok wyświetlanej kategorii, a wewnętrzna siatka specyfikacji zwężona do dwóch kolumn adekwatnie do szerokości karty. Edycja jest rozproszona po sekcjach zamiast jednego guzika w nagłówku: specyfikacja dostaje guzik widoczny wyłącznie dla koordynatora w fazie propozycji, planowanie — dla koordynatora w obu fazach, a notatki — dla każdego zatwierdzonego członka zespołu; wszystkie prowadzą do wspólnego adresu edycji z kotwicą właściwej sekcji formularza. Z nagłówka szczegółów usunięto powielony guzik edycji, zostaje w nim wyłącznie usuwanie dla twórcy.
- **Uzasadnienie:** członek zespołu widział dwa identyczne guziki edycji notatek — w nagłówku i przy notatkach. Pojedynczy guzik nagłówka nie mógł też uczciwie opisać zakresu edycji koordynatora, który obejmuje różne pola zależnie od fazy. Guziki przy sekcjach, których dotyczą, czynią zakres edycji oczywistym bez dynamicznych etykiet i eliminują powielenie, a rozbitość formularza na sekcje z kotwicami już istniała — wystarczyło z niej skorzystać.
- **Spodziewany efekt:** członek zespołu widzi dokładnie jeden guzik edycji — przy notatkach; koordynator w fazie propozycji widzi trzy guziki (specyfikacja, planowanie, notatki), a w fazie realizacji dwa (planowanie, notatki), zgodnie z uprawnieniami formularza. Termin wykonania i kategoria są prezentowane w sekcji, którą edytuje sąsiedni guzik. Bez zmian w uprawnieniach, formularzach, widokach ani schemacie bazy — zmienił się wyłącznie układ i rozmieszczenie linków.
- **Weryfikacja:** pełny `scripts/run_tests.py` zielony: Ruff check/format, regression scan, UI guard, kontrola Tailwind (`lg:tw-grid-cols-2` była już w buildzie, generowany plik bez zmian), Django check, compilemessages, collectstatic, 1772 testy pytest, 430 testów Jest i 61 Playwright (18 pominiętych). Nowe regresje w `tasks` obejmują: obecność guzika planowania u koordynatora w obu fazach, specyfikacji tylko w propozycji, ukrycie obu przed członkiem zespołu, brak gołego linku edycji bez kotwicy oraz położenie terminu i kategorii w sekcji planowania poza siatką specyfikacji. Przewijanie do sekcji formularza z kotwicy działa natywnie w HTMX (fragment przenoszony do podmiany i przewijany po settle).

## 2026-12-19: Działania bez dwutorowej architektury JSON+JS

- **Zakres:** akcje Działań (głosy za/przeciw, podejmowanie i rezygnacja z koordynacji, zatwierdzanie członków zespołu, odhaczanie i usuwanie podzadań) korzystają wyłącznie ze zwykłych formularzy POST z redirectem i renderowaniem stanu po stronie serwera — jak reszta serwisu, włącznie z referendum. Usunięto rozgałęzienia `is_ajax` ze wszystkich widoków akcji, endpointy `helpers.json`/`against.json` wraz z serializatorami popoverów (maszyna popoverów była martwym kodem — żaden szablon jej nie używał) oraz ~600 linii `tasks.js` ręcznie łatających DOM po odpowiedziach JSON. Wspólne mechanizmy zyskały deklaratywne kontrakty: `data-tw-autosubmit` (checkbox/select sam wysyła formularz przy zmianie), rozszerzone atrybuty `data-vote-confirm-*` (tytuł pozycji i ostrzeżenie o nieodwracalności w modalu potwierdzenia) oraz przywracanie scrolla również po podmianach `<body>` przez HTMX. `tasks.js` (173 linie) obsługuje już tylko drag-drop podzadań i retargeting wspólnego modala dodaj/edytuj — zgodnie z zasadą minimalizacji JS do interakcji, które tego wymagają. Wzorzec udokumentowano w `docs/UI_DEVELOPMENT_GUIDE.md`.
- **Uzasadnienie:** Działania jako jedyny moduł obsługiwały zwykłe akcje CRUD przez własne API JSON i ręczne odtwarzanie w JS tego, co Django renderuje za darmo (przyciski, liczniki, listy głosujących, chipy koordynatora, optymistyczne checkboxy z rollbackiem), mimo że połowa akcji tego samego modułu (`reopen`, `evaluate`, podzadania) działała już prostym POST+redirect. Podwójne ścieżki uprawnień i błędów w każdej akcji oraz rozjeżdżanie się kształtu JSON z łataniem DOM znikają w całości, gdy serwer renderuje stan.
- **Spodziewany efekt:** głosowanie, koordynacja i zatwierdzanie zachowują się jak wszędzie indziej w serwisie: pełny POST z zachowaniem scrolla (`data-preserve-scroll`) i zabezpieczeniem przed podwójnym wysłaniem, bez zmian w logice odrzucania zadań, przejść faz, schemacie bazy ani migracjach — zmieniła się wyłącznie warstwa transportu. Bilans: 388 dodań przy 1199 usunięciach; usuwanie podzadań potwierdzane wspólnym modalem z przetłumaczonymi tekstami.
- **Weryfikacja:** pełny `scripts/run_tests.py` zielony: Ruff check/format, regression scan, UI guard, kontrola Tailwind, Django check, compilemessages, collectstatic, 1767 testów pytest, 430 testów Jest i 61 Playwright (18 pominiętych). Testy AJAX zastąpiono asercjami zachowania przez zwykłe POST; nowe testy Jest obejmują retargeting modala, serializację drzewa podzadań i reguły zagnieżdżania, a nowe testy `dom-utils` kontrakty `data-tw-autosubmit` i rozszerzonego potwierdzenia. Usunięto przypadkowy zerowy plik `nul` w katalogu głównym, który zatrzymywał `ui_guard.py` na zarezerwowanej nazwie urządzenia Windows.

## 2026-12-19: Przypomnienie e-mail przed usunięciem konta

- **Zakres:** `DeletionRequest` otrzymuje nullable pole `reminder_sent_at` (migracja `0067`); `count_citizens` zyskuje etap `send_deletion_reminders` uruchamiany przed faktycznym usuwaniem, który dla żądań wchodzących w ostatnie 3 dni przed terminem wysyła jednorazowy, zlokalizowany e-mail transakcyjny (plain text + HTML) z dokładną datą usunięcia, informacją o trwałym usunięciu wszystkich danych oraz linkiem do ustawień profilu umożliwiającym anulowanie. Wysyłka przechodzi przez nowy sygnał `citizen_deletion_reminder` i wspólny dispatcher w `core/notifications.py` z `transactional=True` oraz `raise_on_error=True`, więc znacznik jest zapisywany dopiero po udanej wysyłce, a błąd SMTP jest ponawiany w kolejnych przebiegach. Dotychczasowy szablon `account_blocked.html` uogólniono do wspólnego `account_alert.html` (akapitowa treść + opcjonalny link akcji) zamiast duplikowania go dla drugiej wiadomości. Zaktualizowano tłumaczenia i `docs/POWIADOMIENIA_EMAIL_PUSH_AKTYWNOSC.md`.
- **Uzasadnienie:** osoba rezygnująca z konta nie dostawała żadnej wiadomości przed trwałym usunięciem danych, mimo że przez 30 dni mogła jeszcze anulować żądanie. Komenda cykliczna działa co 10 minut, więc bez trwałego znacznika e-mail byłby wysyłany wielokrotnie; okno czasowe bez znacznika znowu zawodziłoby przy przestoju serwera. Zapis `reminder_sent_at` po udanej wysyłce daje semantykę dokładnie-raz przy normalnej pracy i co-najmniej-raz w oknie po awariach, a anulowanie i ponowne złożenie żądania naturalnie resetuje stan, bo powstaje nowy wpis żądania.
- **Spodziewany efekt:** w pierwszym przebiepie `count_citizens` po wejściu w 3-dniowe okno użytkownik dostaje jeden e-mail z datą usunięcia, informacją o trwałym usunięciu wszystkich danych ze strony i klikalnym linkiem do ustawień profilu, niezależnie od częstotliwości digestu i globalnego wypisania. Żądania przeterminowane nie dostają już przypomnienia, a istniejące żądania w oknie po wdrożeniu dostają je przy najbliższym przebiegu. E-mail o blokadzie renderuje się niezmieniony.
- **Weryfikacja:** pełny `scripts/run_tests.py --no-playwright` zielony: Ruff check/format, regression scan, UI guard, kontrola Tailwind, Django check, compilemessages, collectstatic, 1773 testy pytest i 428 testów Jest. Nowe testy `DeletionReminderTest` obejmują wysyłkę w oknie z pełną treścią i linkiem, dokładnie jednokrotność przy powtórzonych przebiegach, brak wysyłki przed oknem i po terminie, wysyłkę przy częściowo przegapionym oknie oraz ponowienie po błędzie wysyłki; testy `test_reputation.py` potwierdzają niezmieniony render wiadomości o blokadzie. Render obu wariantów szablonu oraz polskie tłumaczenia sprawdzone przez `gettext`.

## 2026-12-19: Transakcyjny e-mail o zablokowaniu obywatela

- **Zakres:** `count_citizens` przygotowuje zlokalizowaną treść tekstową i HTML informacji o blokadzie, `citizen_blocked` wysyła ją natychmiast jako osobny e-mail transakcyjny do zablokowanej osoby, a wspólny dispatcher e-maili obsługuje alternatywę HTML przez `EmailMultiAlternatives`. Dodany jest czytelny czerwony szablon `obywatele/emails/account_blocked.html` z powodem blokady i zasadą automatycznego odblokowania. Powiadomienie push/WebSocket dla pozostałych obywateli pozostaje zachowane. Zaktualizowano tłumaczenia, `docs/ONBOARDING_PROCESS.md` i `docs/POWIADOMIENIA_EMAIL_PUSH_AKTYWNOSC.md`.
- **Uzasadnienie:** zablokowana osoba nie otrzymywała żadnej wiadomości, mimo że komenda przygotowywała już pola osobistego e-maila przekazywane w sygnale. Blokada jest zdarzeniem cyklu życia konta, nie wpisem aktywności społeczności, więc osobny natychmiastowy e-mail jest prostszy i bardziej spójny z istniejącą wiadomością powitalną niż umieszczanie tego komunikatu w cyklicznym digeście wysyłanym do aktywnych użytkowników.
- **Spodziewany efekt:** przy przejściu aktywny → zablokowany użytkownik dostaje jeden wyraźnie wyróżniony e-mail z powodem blokady i informacją, że wzrost reputacji ponad wymagany próg automatycznie odblokuje konto. Zgodnie z decyzją produktową wiadomość transakcyjna jest wysyłana niezależnie od częstotliwości digestu i globalnego wypisania; pozostali obywatele nadal dostają powiadomienie zgodnie z własnymi preferencjami, a sygnał bez realnej zmiany stanu nie wysyła nic.
- **Weryfikacja:** pełny `scripts/run_tests.py --no-playwright` zielony na finalnym diffie: Ruff check/format, regression scan, UI guard, kontrola Tailwind, Django check, compilemessages, collectstatic, 1767 testów pytest i 428 testów Jest. Ukierunkowane testy obejmują wysyłkę HTML, wysyłkę mimo globalnego wypisania dla e-maila transakcyjnego, jednoczesne zachowanie powiadomienia pozostałych obywateli, brak wysyłki bez przejścia stanu oraz treść przygotowywaną przez `count_citizens`. Dodatkowo sprawdzono render szablonu i polskie tłumaczenia przez `gettext`.

## 2026-12-18: Wspólna nawigacja szczegółów w Głosowaniach, Partnerach i Obywatelach

- **Zakres:** Głosowania, Partnerzy, aktywni Obywatele i poczekalnia korzystają z jednego uporządkowanego źródła listy oraz wspólnych `build_detail_navigation` i `home/includes/detail_navigation.html`. Linki kart przenoszą wyszukiwanie, sortowanie i filtr aktywności, a kolejność poczekalni jest ustalona w widoku zamiast w szablonie. Usunięto trzy modułowe szablony nawigacji. Dodatkowo linki dni w kalendarzu nie są boostowane przez HTMX, więc lokalny filtr dnia nie uruchamia równoległego żądania i nie nadpisuje historii miesiąca.
- **Uzasadnienie:** strzałki szczegółów wyliczano osobno od list: głosowania zawsze po `pk` i bez warunków listy, partnerzy bez sortowania ani wyszukiwania, a obywatele z powtórzonym i odwróconym sortowaniem bez filtra aktywności. W kalendarzu boostowany link dnia powodował wyścig z lokalnym filtrem i mógł zostawić adres poprzedniego miesiąca przy treści nowego miesiąca.
- **Spodziewany efekt:** „Poprzednie” i „Następne” prowadzą w kolejności widocznej na liście, pomijają pozycje odfiltrowane i zachowują kontekst listy. Bez zmian w logice głosowań, członkostwa, onboardingu ani schemacie bazy. Zmiana miesiąca i powrót Wstecz w kalendarzu zachowują jeden spójny stan.
- **Weryfikacja:** nowe regresje Django dla kolejności, wyszukiwania, podpisu autora, filtru aktywności i poczekalni; pełny zestaw w przebiegach runnera: 1763 pytest, 428 Jest, kontrole statyczne i Django oraz 61 Playwright (18 pominiętych). Test kalendarza na desktopie i mobile potwierdza zmianę miesiąca, otwieranie dnia w nowej karcie i powrót Wstecz.

## 2026-12-18: Kategoria w metadanych aktualnego dokumentu

- **Zakres:** szczegóły dokumentu otrzymują `document_category_name` dla aktualnej treści i zapisanej wersji; wspólny fragment metadanych wyświetla kategorię z ikoną tak jak w szczegółach Działań.
- **Uzasadnienie:** kategoria była pokazywana wyłącznie dla historycznej wersji, mimo że aktualny dokument miał przypisaną kategorię.
- **Spodziewany efekt:** `/board/view/<id>/` pokazuje kategorię aktualnego dokumentu, podgląd wersji nadal pokazuje kategorię zapisaną w tej wersji, a dokumenty bez kategorii nie dostają pustego pola.
- **Weryfikacja:** 29 testów `board/test_views.py`; Ruff check/format dla zmienionych plików; `npm run build:css`, `regression_scan.py`, `ui_guard.py` i `check_generated_css.py` przechodzą.

## 2026-12-18: Jedno renderowanie miesiąca w Kalendarzu

- **Zakres:** strzałki miesiąca i wybór roku na stronie Kalendarza korzystają z żądań GET do widoku listy, który zwraca mini-kalendarz, agendę i siatkę razem. Usunięto wewnętrzny endpoint agendy, duplikowany fragment siatki, ręczne zastępowanie DOM i stan oczekującego miesiąca. Kafelek Pulpitu zachowuje lekkie przeładowanie samego kalendarza. Filtrowanie dnia pozostaje lokalne, a Ctrl/środkowy klik dnia korzysta z natywnego otwierania karty.
- **Uzasadnienie:** zmiana miesiąca wcześniej synchronizowała dwa niezależne fragmenty; niepowodzenie drugiego żądania zostawiało nowy miesiąc w kalendarzu i adresie przy agendzie oraz siatce poprzedniego miesiąca.
- **Spodziewany efekt:** adres, kalendarz, agenda i siatka zmieniają się jako jeden stan, a Wstecz przywraca poprzedni miesiąc i filtr dnia. Bez zmian w zakresie widocznych wydarzeń, adresach dni ani zachowaniu kafelka Pulpitu.
- **Weryfikacja:** 27 testów `events`; pełny runner bez etapu pytest: Ruff, regression scan, UI guard, kontrola Tailwind, Django check, tłumaczenia, collectstatic, 428 Jest i 61 Playwright (18 pominiętych). Pełny pytest: 1757 przeszło; niezależnie dodany w drzewie roboczym test `board/test_views.py::BoardDetailNavigationTests::test_detail_shows_current_document_category` nadal nie przechodzi, ponieważ oczekuje jeszcze niezaimplementowanej zmiany dokumentu.

## 2026-12-18: Wspólna kolejność listy i szczegółów Działań

- **Zakres:** lista i strzałki w szczegółach korzystają z tych samych uporządkowanych sekcji; liczniki używają tych samych kryteriów przynależności do zakładek.
- **Uzasadnienie:** szczegóły wcześniej pomijały grupowanie, więc „Poprzednie” mogło prowadzić do karty niżej na liście „Moje” lub „Zakończone”.
- **Spodziewany efekt:** strzałki przechodzą między kartami w kolejności z listy, także między sekcjami, bez utraty wyszukiwania, sortowania i wielokrotnego wyboru kategorii.
- **Weryfikacja:** nowe regresje odtwarzają błąd w zakładkach „Moje” i „Zakończone”. Runner: 1757 pytest, 428 Jest i 59 Playwright (18 pominiętych; etap E2E powtórzony po uruchomieniu serwera z aktualnym kodem).

## 2026-12-18: Natywna nawigacja i przyciski Aktywności

- **Zakres:** tytuły wpisów Aktywności i kafla Pulpitu korzystają z natywnych linków, a przełączniki przeczytania i zakładek z przycisków. Jeden delegat obsługuje zapis na obu ekranach bez inicjalizacji przy każdej podmianie HTMX.
- **Uzasadnienie:** poprzedni delegat przechwytywał Ctrl+klik, osobno emulował otwieranie nowej karty i obsługiwał klawiaturę dla imitacji przycisków.
- **Spodziewany efekt:** zwykłe otwarcie nadal oznacza wpis jako przeczytany przed przejściem, inne sposoby otwierania zachowują działanie przeglądarki, a podgląd tekstu nie przechwytuje kliknięć. Bez zmian w filtrach, licznikach i adresach wiadomości czatu.
- **Weryfikacja:** pełny `scripts/run_tests.py`: 1755 testów pytest, 428 Jest i 59 Playwright (18 pominiętych). Scenariusze przeglądarkowe obejmują otwieranie w nowej karcie bez zapisu, klawiaturę, oba filtry, otwarcie z Pulpitu i przejście do wiadomości po użyciu Wstecz.

## 2026-12-18: Natywne odnośniki do szczegółów na kartach

- **Zakres:** linki HTML w 14 szablonach zamiast nawigacji z atrybutu danych; usunięcie dedykowanych globalnych listenerów i mechanizmu blokowania ich dla akcji na kartach.
- **Uzasadnienie:** przeglądarka obsługuje klawiaturę, menu kontekstowe i otwieranie w nowej karcie bez emulacji w JavaScripcie.
- **Spodziewany efekt:** linki zachowują kontekst listy oraz zwykłą nawigację HTMX, akcje obok linku pozostają niezależne, a opisy i notatki nie działają jak przyciski.
- **Weryfikacja:** pełny `scripts/run_tests.py`: 1755 testów pytest, 425 Jest i 57 Playwright (18 pominiętych). Test Działań potwierdza otwieranie szczegółów w nowej karcie z zachowaniem filtrów, nawigację klawiszem Enter i dotknięciem oraz brak nawigacji po kliknięciu opisu.

## 2026-12-18: Jeden menedżer kategorii Transakcji

- **Zakres:** dodawanie, edycja i usuwanie kategorii tylko we wspólnym modalu i przez jego istniejące API. Lista i szczegóły kategorii zachowują adresy; ze szczegółów można wrócić do listy z menedżerem.
- **Uzasadnienie:** osobne formularze HTML dublowały zapis oraz reguły ochrony. Stare odnośniki GET prowadzą do listy kategorii, ale nie przyjmują już żądań zapisu.
- **Spodziewany efekt:** jedna ścieżka zarządzania, bez zmian w modelach, API ani ochronie kategorii powiązanych z transakcjami, planami i należnościami.
- **Weryfikacja:** pełny `scripts/run_tests.py`: 1755 testów pytest, 426 Jest i 57 Playwright (18 pominiętych). Scenariusz przeglądarkowy na desktopie i mobile przechodzi od starego adresu do dodania, zmiany nazwy oraz usunięcia kategorii w modalu.

## 2026-12-18: Status decyzji w wynikach wyszukiwania

- **Zakres:** tekstowa normalizacja statusu decyzji w metadanych globalnych wyników wyszukiwania oraz test nieznanej wartości statusu.
- **Uzasadnienie:** `get_status_display()` zwraca surową wartość liczbową, gdy status nie pasuje do żadnej opcji; łączenie jej z tekstem powodowało `TypeError` na `/search/`.
- **Weryfikacja:** 10 testów `home/test_search.py` i Ruff dla zmienionych plików przechodzą.
- **Spodziewany efekt:** wyszukiwanie nie kończy się błędem dla nieznanego statusu, a jego wartość jest bezpiecznie prezentowana jako tekst.

## 2026-12-18: Spójne adresy list przy wyszukiwaniu, sortowaniu i zmianie zakładki

- **Zakres:** wspólny cykl sortowania dla Dokumentów, Działań, Transakcji, Partnerów i Aktywności; składanie adresów na podstawie `QueryDict`.
- **Uzasadnienie:** osobne składanie parametrów powodowało utratę typu i dat przy wyszukiwaniu transakcji, frazy przy zmianie zakładki Działań oraz typów wpisów przy sortowaniu Aktywności z niektórych zapisanych adresów.
- **Spodziewany efekt:** zmiana jednej kontrolki nie usuwa pozostałego stanu listy. Zachowano dotychczasowe domyślne sortowanie, powtarzane parametry kategorii i osobne preferencje zakładek Dokumentów.
- **Weryfikacja:** pełny `scripts/run_tests.py` na odizolowanym środowisku: 1751 testów pytest, 426 Jest i 55 Playwright (18 pominiętych). Scenariusze desktop/mobile sprawdzają zachowanie filtrów przy wyszukiwaniu transakcji i zmianie zakładki Działań.

## 2026-12-18: Jeden filtr kategorii dla Dokumentów, Działań i Transakcji

- **Zakres:** wspólny formularz GET w toolbarze, listy w `board`, `tasks` i `bookkeeping`, preferencje URL, testy i dokumentacja UI.
- **Uzasadnienie:** wcześniejsze trzy ścieżki (ukrywanie grup w DOM, ręczne pobieranie HTML i nawigacja) pozwalały na rozjazd adresu, zaznaczenia, listy i linków do szczegółów. Django renderuje teraz cały stan listy z tego samego żądania. Usunięto skrypt filtra i używany wyłącznie przez niego wariant AJAX widoku Działań.
- **Spodziewany efekt:** można zaznaczyć kilka kategorii i zatwierdzić je jednym żądaniem; czyszczenie usuwa tylko kategorie. Linki do szczegółów, historia przeglądarki i zapisany adres listy pozostają spójne. Zachowano format parametrów, sposób liczenia zakładek i wspólną nawigację HTMX.
- **Weryfikacja:** wszystkie etapy `scripts/run_tests.py` w dwóch przebiegach: kontrole statyczne i Django, 1750 testów pytest, 426 Jest, 55 Playwright (18 pominiętych). Nowe testy Playwright obejmują trzy listy na desktopie i mobile, stosowanie kilku kategorii bez przeładowania dokumentu, czyszczenie oraz powrót przyciskiem Wstecz.

## 2026-12-18: Umiejętności i nauka jako zasoby — usunięcie pól profilu

- **Zmienione obszary:** migracja `obywatele/0066_migrate_skills_to_resources` (dane + schemat), model `Uzytkownik`, `ProfileForm` i `OnboardingDetailsForm`, szablony `my_profile`, `onboarding_details`, `candidate_edit`, `dodaj`, `szczegoly`, `_citizens_list_content`, kafelek dashboardu „Skills and resources", `obywatele/dashboard.py`, `seed_demo_data`, testy, `docs/ONBOARDING_PROCESS.md`.
- **Co się zmieniło:** pola `skills_knowledge_hobby`, `want_to_learn` i `why` zniknęły z całego systemu — ustawień profilu, formularza onboarding kandydatów, edycji kandydata w poczekalni, profilu publicznego, listy obywateli (wiersz „Hobby") i dashboardu — a ich kolumny zostały usunięte z bazy. Migracja przenosi dotychczasowe treści do zasobów (`resources.Entity`): „Umiejętności / Wiedza / Hobby" stają się zasobami typu `give` (Odam), a „Chcę się nauczyć" typu `need` (Potrzebuję), przypisanymi do członka z autorem. Tekst jest dzielony po przecinkach, średnikach i nowych liniach na osobne zasoby; wpisy bez separatorów trafiają w całości jako jeden zasób, a pozycje dłuższe niż 200 znaków mają skróconą nazwę z pełnym tekstem w opisie. Duplikaty (case-insensitive) i kolizje z istniejącymi zasobami członka są pomijane. Treść `why` nie jest zachowywana — decyzja o usunięciu pytania obejmuje także onboarding, więc nowi kandydaci nie są już o nie pytani. Sekcja „Zasoby" w profilu publicznym i ustawieniach już linkowała do zasobów profilu, więc migrowane wpisy są naturalnie widoczne w dotychczasowym miejscu. Z kafelka dashboardu zniknęły liczniki `skills`/`knowledge` oparte na usuniętym polu; liczniki zasobów (oddam/pożyczę/sprzedam) pozostały i po migracji obejmują także dawne umiejętności.
- **Uzasadnienie:** decyzja użytkownika — umiejętności i chęć nauki to z natury oferty i potrzeby, więc ich właściwym miejscem jest moduł zasobów z wyszukiwaniem i dopasowaniem ofert do potrzeb, a nie wolny tekst w profilu; przeniesienie zapobiega utracie tego, co ludzie już wpisali.
- **Weryfikacja:** 11 testów migracji (`obywatele/tests/test_migrations.py`) — czyste funkcje `split_items`/`truncate_name` oraz pełny przebieg migracji na testowej bazie (rodzaje zasobów, deduplikacja, brak duplikowania istniejących zasobów, usunięcie kolumn); migracja end-to-end na kopii deweloperskiej bazy z prawdziwymi danymi (wpisy stały się zasobami `give`/`need` właściwego członka, istniejące zasoby nietknięte, produkcyjna baza dev bez zmian); `makemigrations --check` bez zmian; pełny runner `E2E_BASE_URL=http://localhost:8006 scripts/run_tests.py` zielony: Ruff, regression scan, UI guard, kontrola Tailwind, Django check, compilemessages, collectstatic, 1750/1750 pytest, 438/438 Jest, 51/51 uruchomionych testów Playwright (18 skipped zgodnie z konfiguracją).
- **Spodziewany efekt:** po wdrożeniu `migrate` na produkcji dotychczasowe umiejętności i cele nauki pojawią się jako zasoby ich właścicieli, dopasowanie ofert do potrzeb zacznie działać na tych danych, a formularze profilu i onboarding będą krótsze. Migracja jest nieodwracalna w sensie danych: treść `why` zostanie usunięta, a rollback przywróci puste kolumny.

## 2026-12-18: Zamknięcie planu katalogu miejscowości — konsolidacja w dokumentacji stałej

- **Zmienione obszary:** `docs/LOCALITY_CATALOG.md` (nowa sekcja „Zakres i konwencje"), `AGENTS.md` (kontrakt architektoniczny katalogu), usunięty `docs/ongoing/PLAN_KATALOG_MIEJSCOWOSCI.md`. Bez zmian w kodzie.
- **Co się zmieniło:** zrealizowany plan katalogu miejscowości został zamknięty zgodnie z konwencją projektu. Trwała wiedza z planu, której brakowało w dokumentacji stałej, została przeniesiona: wybieralne typy osad (PPL/PPLA*/PPLC/PPLF/PPLG/PPLL/PPLR/PPLS), rozróżnianie powtarzających się nazw kontekstem administracyjnym, zasada że wybór z katalogu służy identyfikacji a nie geokodowaniu ani ujawnianiu dokładniejszej lokalizacji, niezależność kraju numeru telefonu od adresu, tekstowy charakter pól filtrowania GET oraz zachowana wymagalność/opcjonalność adresów. Kontrakt „miejscowość wyłącznie z katalogu, import dezaktywuje zamiast usuwać" trafił do sekcji kontraktów architektonicznych `AGENTS.md`.
- **Uzasadnienie:** decyzja użytkownika — dokumentacja stała opisuje mechanizmy systemu, a `docs/ongoing/` zawiera wyłącznie aktywne prace.
- **Weryfikacja:** zmiana wyłącznie dokumentacyjna; treść zweryfikowana z implementacją w `obywatele/localities.py`, formularzach i komendach zarządczych.

## 2026-12-18: Katalog miejscowości — wybór zamiast dowolnego tekstu

- **Zmienione obszary:** modele `obywatele` (`Locality`, `LocalityName`, `Uzytkownik.locality`/`city_legacy`), `bookkeeping` (`Partner.locality`/`country` FK + legacy), `resources` (`Entity.locality`/`city_legacy`); moduł `obywatele/localities.py` (normalizacja, parser GeoNames, dopasowanie); komendy `import_localities` i `migrate_localities`; endpoint `/obywatele/localities/search/`; picker `locality-picker.js` z widgetem; formularze `ProfileForm`, `PartnerForm`, `ResourceEntityForm`; ścieżki odczytu (mapa, listy, wyszukiwanie); testy (36 nowych testów Django, 8 testów Jest, aktualizacja ~200 istniejących); tłumaczenia; dokumentacja `docs/LOCALITY_CATALOG.md` i sekcja 12 `UI_STANDARDS.html`.
- **Co się zmieniło:** miejscowość w profilach, partnerach i zasobach jest wybierana z lokalnego katalogu GeoNames (268 tys. rekordów, import ~30 s), zawsze w kontekście wybranego kraju — dowolny tekst nie jest już zapisywany dla nowych/edytowanych rekordów. Katalog jest lokalny (CC-BY 4.0, atrybucja w pickerce): żadne zapytanie formularza nie trafia do zewnętrznego dostawcy. Normalizacja kluczy wyszukiwania obejmuje casefold, NFKD i jawną transliterację liter bez dekompozycji (ł→l, ø→o, æ→ae…), więc „Lodz" trafia w „Łódź". Dotychczasowe wartości tekstowe są zachowane w polach legacy i rozstrzygane komendą `migrate_localities`: automatycznie tylko jednoznaczne dopasowania w obrębie kraju rekordu, a korekta kraju (np. „Londyn" przy kraju PL) wymaga jawnej decyzji w pliku resolutions — nic nie jest zgadywane ani tracone po cichu. Import jest idempotentny: zniknięte miejscowości są dezaktywowane, nigdy usuwane, więc istniejące relacje pozostają poprawne. Walidacja serwerowa odrzuca miejscowość nieistniejącą, nieaktywną, z innego kraju oraz sam wpisany tekst bez wyboru z listy.
- **Uzasadnienie:** realizacja zatwierdzonego planu `PLAN_KATALOG_MIEJSCOWOSCI.md` — dowolny tekst powodował duplikaty i literówki („Warszawa"/„warszawa"/„Warsaw") psujące wyszukiwanie i grupowanie; katalog lokalny wygrywa z API na żywo integralnością kluczy, prywatnością (brak wycieku naciśnięć klawiszy), niezawodnością i czasem odpowiedzi.
- **Weryfikacja:** ukierunkowane testy zielone: 36 testów katalogu (normalizacja, import idempotentny/dezaktywujący, endonimy, ranking wyszukiwania, endpoint z kontrolą dostępu, walidacja formularzy, migracja z resolutions), 198 testów obywatele, 66 testów bookkeeping, 17 testów resources, 8 testów Jest maszyny stanu pickera. `npm run build:css`, `regression_scan.py` i `ui_guard.py` zielone. Testy wykryły i naprawiły realny bug: `ł`/`ø`/`æ` nie dekompunują się w NFKD, co psuło dopasowanie bez diakrytyków.
- **Spodziewany efekt:** wszystkie nowe lokalizacje są spójne i grupowalne; wyszukiwanie po mieście, mapa i listy działają jak dotychczas na danych katalogowych z fallbackiem do tekstu legacy. Na bazie deweloperskiej wykonano import katalogu (268 331 miejscowości) oraz automatyczną migrację: 6 rekordów przypisanych jednoznacznie, teksty kraju partnerów („Poland"/„Polska") ujednolicone do relacji PL; 4 rekordy (Szczecin — niejednoznaczny, Berlin/London/Londyn — cross-country) pozostawiono nierozstrzygnięte na decyzję użytkownika zgodnie z procedurą w `docs/LOCALITY_CATALOG.md`.

## 2026-12-18: Przekierunkowanie planu AI na plan publicznego API

- **Zmienione obszary:** `docs/postponed/PLAN_PUBLICZNEGO_API.md` (nowy, zastępuje `PLAN_LOKALNEGO_AI_JAKO_CZLONKA.md`) oraz ten log.
- **Co się zmieniło:** plan lokalnego AI jako członka został przemianowany i przebudowany wokół publicznego API jako produktu pierwszego rzędu. Oś narracji przeniosła się z bota na klientowo-neutralny kontrakt: bot AI stał się przykładowym konsumentem w osobnej sekcji (wraz z wnioskami z prototypu), a wymagania dotyczące tożsamości, idempotencji, zdarzeń i prywatności uogólniono na dowolnych klientów zewnętrznych. Dodano sekcję relacji z istniejącymi klientami: server-rendered UI nie staje się klientem API, a aplikacja mobilna z `PLAN_MOBILE_APP.md` (WebView) nie potrzebuje API poza rejestracją push — kontrakt rośnie etapami tylko pod realnych konsumentów, nie „na zapas". Usunięto nieaktualny etap wycofywania prototypu (osadzona integracja AI została usunięta z kodu wcześniej); etap bota demonstracyjnego zmienił rolę na pierwszego klienta weryfikującego kontrakt. Naprawiono także nieaktualną ścieżkę planu w nagłówku tego logu.
- **Uzasadnienie:** decyzja użytkownika — API ma być uniwersalne dla potencjalnych zewnętrznych UI, aplikacji mobilnych i botów, a nie interfejsem projektowanym pod AI. Poprzednia narracja planu pozostawała bot-centryczna mimo zgodnej z tym kierunkiem treści technicznej.
- **Weryfikacja:** zmiana wyłącznie dokumentacyjna, bez wpływu na kod; spójność treści z `PLAN_MOBILE_APP.md` i stanem repozytorium (prototyp wycofany) zweryfikowana przy przeróbce.
- **Spodziewany efekt:** plan opisuje API neutralnie względem klientów i nie przesądza o przyszłości frontendu; decyzje o rozwoju API będą uzasadniane pojawieniem się realnego konsumenta.

## 2026-12-18: Konsolidacja zrealizowanego planu ciągłości udostępniania w dokumentacji

- **Zmienione obszary:** `docs/AUDIO.md` (nowa sekcja „Stan pokoju i przejściowe błędy sieci" oraz drobne uzupełnienia), usunięty `docs/ongoing/PLAN_CIAGLOSCI_UDOSTEPNIANIA_EKRANU.md`. Bez zmian w kodzie.
- **Co się zmieniło:** zrealizowany plan ciągłości udostępniania ekranu został zamknięty — trwała wiedza architektoniczna (fail-open polling presence, 8-sekundowa histereza teardown przy `room_active: false`, zakaz globalnego wyłączania `stopLocalTrackOnUnpublish`, jawne `stopOnUnpublish=true` przy unpublish mikrofonu, instrumentacja diagnostyczna `console.warn`, znane ograniczenie 10-sekundowego TTL handoffu gotowości) trafiła do dokumentacji stałej, a plik planu usunięty.
- **Uzasadnienie:** dokumentacja stała ma opisywać mechanizmy systemu, a katalog `docs/ongoing/` tylko aktywne prace; proces implementacji pozostaje zapisany we wpisie „Ciągłość udostępniania ekranu przy transjentnych rozłączeniach" z tego samego dnia.
- **Weryfikacja:** zmiana wyłącznie w dokumentacji; treść zweryfikowana z implementacją w `chat/static/chat/js/presence.js`, `obywatele/static/obywatele/js/citizens_list.js` i `obywatele/services.py`.

## 2026-12-18: Wake Lock ekranu i odzyskiwanie mikrofonu po powrocie z tła

- **Zmienione obszary:** `obywatele/static/obywatele/js/citizens_list.js` (Wake Lock i kontrola capture mikrofonu), `home/templates/home/base.html` (komunikat błędu), testy Jest `citizens_list.test.js`, `docs/AUDIO.md`, `locale/pl/LC_MESSAGES/django.po` oraz ten log.
- **Co się zmieniło:** dołączony uczestnik aktywnego pokoju prosi przeglądarkę o `screen` Wake Lock, gdy strona jest widoczna; blokada jest zwalniana przy ukryciu strony, świadomym wyjściu z rozmowy i `pagehide`, a po powrocie do widoczności pozyskiwana ponownie. Po powrocie z tła klient z krótkim opóźnieniem sprawdza, czy lokalny tor mikrofonu właściciela audio nadal jest żywy i niewyciszony przez system. Gdy capture wygląda na ucięty, restartuje istniejący tor LiveKit i ponownie wykonuje `setMicrophoneEnabled(true)`, więc odzyskuje też tor logicznie wyciszony przez nieudaną próbę restartu SDK; bez toru samo `setMicrophoneEnabled(true)` tworzy publikację. Kontrola jest ponawiana po `RoomEvent.Reconnected`, gdy powrót do widoczności zbiegnie się z reconnectem pokoju. Nieudane odzyskanie zapisuje ostrzeżenie w konsoli i pokazuje użytkownikowi komunikat o sprawdzeniu uprawnienia albo ponownym dołączeniu. Dwa handlery `visibilitychange` zostały scalone w jeden spójny przepływ. Testy kontrolera izolują teraz listenery `document`/`window` i wymuszają spójny początkowy stan widoczności, więc kolejne scenariusze nie dziedziczą handlerów poprzednich instancji skryptu.
- **Uzasadnienie:** Android/Chrome może odebrać mikrofon aplikacji przeniesionej do tła i strona WWW nie może uruchomić wymaganej natywnej usługi foreground typu `microphone`. Nie da się więc zapewnić nadawania po świadomej minimalizacji, ale można zmniejszyć liczbę przypadkowych przerwań powodowanych automatycznym wygaszeniem ekranu oraz sprawić, że powrót do widocznej aplikacji nie wymaga ręcznego rozłączania i ponownego dołączania.
- **Weryfikacja:** pełny `scripts/run_tests.py` zielony przy dedykowanym serwerze E2E na odizolowanej kopii lokalnej bazy — Ruff check/format, regression scan, UI lint/guard, świeżość Tailwind, Django check, compilemessages, collectstatic, 1704 testów pytest, 430 testów Jest (35 suites) oraz Playwright (51 zaliczonych, 18 pominiętych). Ukierunkowane `citizens_list.test.js` ma 51/51 zielonych testów, a `node --check` kontrolera przechodzi bez błędów. Zachowanie na prawdziwym telefonie z Androidem nadal wymaga manualnego potwierdzenia, bo jsdom i chromium desktop nie emulują systemowego odbierania mikrofonu w tle.
- **Spodziewany efekt:** telefon odłożony na biurku z widoczną kartą rozmowy nie powinien samoczynnie gasnąć i odcinać mikrofonu, a po przełączeniu do innej aplikacji mikrofon ma dużą szansę wznowić się automatycznie po powrocie. Koszt jest świadomy: większe zużycie baterii podczas aktywnej rozmowy, a system może odrzucić Wake Lock. Minimalizacja przeglądarki nadal może ucinać nadawanie — użytkownik powinien trzymać kartę na wierzchu albo używać podziału ekranu.

## 2026-12-18: Ciągłość udostępniania ekranu przy transjentnych rozłączeniach

- **Zmienione obszary:** `chat/static/chat/js/presence.js` (fail-open polling presence), `obywatele/static/obywatele/js/citizens_list.js` (histereza teardown, utrzymanie i republikacja torów ekranu, instrumentacja), testy Jest `citizens_list.test.js`, `docs/AUDIO.md`, plan i ten log.
- **Co się zmieniło:** nieudany lub niekompletny poll `/obywatele/audio/presence/` nie publikuje już zmyślonego `room_active: false` i nie chowa wskaźnika sidebara; boolean `room_active` jest propagowany tylko wtedy, gdy backend go rzeczywiście zwrócił. Odczyt `room_active: false` w kliencie audio uruchamia 8-sekundowy timer łaski zamiast natychmiastowego rozłączenia, a odczyt `true` kasuje timer i łączy bez opóźnienia. Udostępnianie ekranu przeszło z `setScreenShareEnabled` na jawne `createScreenTracks` + `publishTrack`; przy transjentnym teardown (`applyRoomState` po łasce, flip własności, przerwana lub nieudana próba połączenia) pokój jest rozłączany przez `disconnect(false)`, tory ekranu pozostają żywe, a po reconnect żywy tor jest republikowany bez ponownego `getDisplayMedia`. Stan połączeniowy (kafelki i przejęcia) jest czyszczony osobno od intencji i przechwytywania; zakończony tor czyści intencję zamiast ją wznawiać. Świadome wyjście z rozmowy i `pagehide` nadal zatrzymują capture, a przełączanie mikrofonu przekazuje jawne `stopOnUnpublish=true`. Dodano stałe `console.warn` dla teardown, flipu własności, powodu `Disconnected` oraz republikacji.
- **Uzasadnienie:** zgodnie z planem — pojedynczy błąd sieci lub odczytu presence nie może zrywać pokoju i ubijać przechwytywania ekranu u źródła, ale świadome teardowny mają zachować poprzednią semantykę prywatności.
- **Weryfikacja:** pełny `scripts/run_tests.py` zielony przy dedykowanym serwerze E2E na kopii lokalnej bazy — Ruff check/format, regression scan, UI lint/guard, świeżość Tailwind, Django check, compilemessages, collectstatic, 1704 testów pytest, 424 testy Jest (35 suites) oraz Playwright (51 zaliczonych, 18 pominiętych). Zaktualizowane testy Jest obejmują fail-open presence, histerezę, republikację bez ponownego pickera, brak republikacji martwego toru oraz zatrzymanie capture przy wyjściu/pagehide. Test manualny przez internet z drugim uczestnikiem pozostaje do wykonania — automatyczne testy localhost nie dowodzą zachowania przy realnym transjentnym zakłóceniu sieci.
- **Spodziewany efekt:** chwilowe błędy polla/broadcastu i flip własności nie zrywają rozmowy ani nie gaszą udostępniania; po reconnect uczestnicy widzą ten sam obraz bez ponownego systemowego pickera, a logi przeglądarki wskazują, która ścieżka zainicjowała teardown. Prawdziwe zakończenie pokoju następuje z opóźnieniem do 8 s, ale reload i świadome wyjście nie wznawiają capture.

## 2026-12-17: Swobodny resize overlayu udostępniania i obraz zawsze dopasowany contain

- **Zmienione obszary:** `home/static/home/css/tailwind.css` + wygenerowany `tailwind.build.css` (model rozmiarów overlayu i wideo), `obywatele/static/obywatele/js/citizens_list.js` (uproszczenie geometrii), test `citizens_list.test.js`, `docs/UI_STANDARDS.html`, `docs/UI_DEVELOPMENT_GUIDE.md`, plan i ten log.
- **Co się zmieniło:** odwrócono kierunek rozmiarowania okienka udostępnianego ekranu — zamiast „wideo narzuca rozmiar kontenera" jest „kontener narzuca rozmiar wideo". Wideo `.tw-screen-share-video` nie ma już `aspect-ratio` z `--tw-video-ar`; wypełnia kafelek (`flex: 1 1 auto; min-height: 0`), kafelek wypełnia wiersz siatki, a wiersze siatki dzielą wysokość panelu (`grid-auto-rows: minmax(0, 1fr)`), więc `object-fit: contain` zawsze mieści cały przychodzący obraz w okienku (letterbox zamiast ucięcia). Resize uchwytem i klawiaturą jest zawsze swobodny — usunięto `screenShareVideoAspect`, `screenShareChromeHeight`, `screenShareGridPadding` i blokadę proporcji przy pojedynczym kafelku; `clampScreenShareSize` to proste klamrowanie min/max. Przed pierwszym ręcznym resize domyślna wysokość overlayu wynika z szerokości (`aspect-ratio: 8 / 5` — niemal idealne dopasowanie dla poziomych transmisji wraz z nagłówkiem, na desktopie i mobile), a `max-height` z jednostek `dvh` bez zmian.
- **Uzasadnienie:** zgłoszenia użytkownika — przy normalnym widoku okienkowym dolna część przychodzącego obrazu wystawała poza okienko (wysokość wideo liczona wyłącznie z szerokości nigdy nie adaptowała się do wysokości okna), a przy zmianie rozmiaru okna przeglądarki overlay zachowywał się nieprzewidywalnie (`reclampScreenShareOverlay` wymuszał proporcje). Decyzja użytkownika: użytkownik kontroluje rozmiar okienka swobodnie, a obraz ma zawsze mieścić się w całości. We fullscreen obraz był i jest poprawny.
- **Weryfikacja:** pełny `scripts/run_tests.py --no-playwright` zielony — Ruff, regression scan, UI guard, świeżość Tailwind, Django check, compilemessages, collectstatic, 1704 testy pytest i 417 testów Jest (w tym przepisany scenariusz swobodnego resize: niezależne delty width/height, brak `--tw-video-ar`, drugi nadawca bez wpływu na geometrię); `node --check` bez błędów. Geometria wymaga potwierdzenia ręcznego na żywym udostępnieniu (`getDisplayMedia` poza zasięgiem automatów).
- **Spodziewany efekt:** żaden fragment obrazu nigdy nie wystaje poza okienko ani nie jest ucięty, niezależnie od rozmiaru okna przeglądarki i proporcji nadawanej treści (pionowe ekrany mieszczą się z pasami bocznymi); znika martwa pusta przestrzeń pod wideo; zmiana rozmiaru okna jedynie klamruje pozycję/rozmiar overlayu do viewportu bez przeskoków. Koszt świadomy: czarne pasy letterbox przy niezgodności proporcji.

## 2026-12-17: Zmniejszenie hałasu logów deweloperskich

- **Zmienione obszary:** `zzz/settings.py`, `zzz/apps.py`, `zzz/scheduler.py` oraz ten log.
- **Co się zmieniło:** logger `apscheduler.executors.default` i `watchfiles.main` są ustawione na poziom `WARNING`, więc cykliczne komunikaty uruchamiania jobów co minutę oraz „1 change detected” nie trafiają już do konsoli przy domyślnym `INFO`. Informacja o konfiguracji połączenia SQLite z trybu `INFO` została przeniesiona do `DEBUG`, a zbędny wpis `Running scheduler command=...` został usunięty jako duplikat komunikatu APScheduler. Zachowane zostały błędy schedulerów oraz zakończenie komendy z czasem trwania i rozmiarem WAL.
- **Uzasadnienie:** zadanie powiadomień o starcie wydarzeń działa co minutę i APScheduler wypisywał dwa wpisy `INFO` nawet wtedy, gdy funkcja kończyła się po cichlu bez znalezionych wydarzeń. Podobnie konfiguracja SQLite i zmiany plików w trybie debugowania generowały powtarzalny szum bez nowej informacji operacyjnej.
- **Weryfikacja:** `.venv/Scripts/python.exe --version` — Python 3.14.3; `pytest zzz/tests/test_scheduler.py -n 0` — 17 testów zielonych; `ruff check` i `ruff format --check` dla zmienionych plików; `manage.py check` bez problemów; `git diff --check` bez błędów.
- **Spodziewany efekt:** konsola deweloperska pokazuje głównie realne zdarzenia i błędy zamiast rytmicznych wpisów schedulera, a problemy APScheduler/watchfiles nadal pojawiają się przy `WARNING` lub wyższych.

## 2026-12-17: Trójstan kontrolek transkrypcji i udostępniania ekranu

- **Zmienione obszary:** `obywatele/services.py` i `obywatele/views/audio.py` (bezpieczny odczyt stanu pokoju i wspólna nazwa pokoju), `chat/views.py`, `chat/static/chat/js/presence.js`, `chat/static/chat/js/transcription.js`, `obywatele/static/obywatele/js/citizens_list.js`, `home/templates/home/base.html`, testy Django/Jest, `locale/pl/LC_MESSAGES/django.po` oraz dokumentacja UI/audio.
- **Co się zmieniło:** transkrypcja może się włączyć tylko przy skonfigurowanym ASR i aktywnym kworum dwóch unikalnych kont; jej stan REST udostępnia `room_active`, `ready_account_count` i `can_activate`, a aktywna transkrypcja pozostaje możliwa do wyłączenia po utracie kworum. Stan pokoju jest przekazywany w spójnym snake_case i dostępny klientom przez WebSocket oraz polling. Przyciski transkrypcji i udostępniania ekranu przechodzą między szarym/niedostępnym, niebieskim/dostępnym i zielonym/aktywnym; aktywna transkrypcja miga, a aktywne udostępnianie można zatrzymać. Udostępnianie jest ukryte bez `getDisplayMedia`; przy potencjalnym kworum kliknięcie dołącza do rozmowy i czeka na połączenie LiveKit przed startem publikacji. Czerwone stany wyciszonego mikrofonu i głośnika pozostają bez zmian.
- **Uzasadnienie:** same warunki serwerowe nie wystarczały do czytelnego przedstawienia dostępności funkcji, a rozbieżność camelCase/snake_case w zdarzeniu obecności uniemożliwiała spójne odświeżanie stanu pokoju. Rozdzielony odczyt readiness nie konsumuje flagi wykrywania zmian, więc endpoint transkrypcji nie zabiera innym klientom broadcastu stanu.
- **Weryfikacja:** `.venv/Scripts/python.exe --version` — Python 3.14.3; ukierunkowane testy: 156 testów Django i 42 testy Jest. Pełny `scripts/run_tests.py` przeszedł: Ruff check/format, regression scan, UI guard, świeżość Tailwind, Django check, compilemessages, collectstatic, 1699 testów pytest, 414 testów Jest oraz Playwright (51 zaliczonych, 18 pominiętych). `git diff --check` bez błędów. Testy jednostkowe mockują LiveKit; rzeczywisty systemowy picker `getDisplayMedia` nadal wymaga ręcznej próby w dwóch profilach/przeglądarkach.
- **Spodziewany efekt:** użytkownik od razu widzi, czy może uruchomić transkrypcję lub udostępnianie, aktywna transkrypcja jest widoczna także bez mówienia, a rozpoczęcie udostępniania z potencjalnego kworum faktycznie następuje po dołączeniu do pokoju.

## 2026-12-17: Tor audio poza podmienianym body i bootstrap menedżera kategorii bez inline

- **Zmienione obszary:** `home/templates/home/base.html`, `obywatele/static/obywatele/js/citizens_list.js`, `obywatele/tests/test_views.py`, `categories/templates/categories/_category_manager_init.html`, `home/static/home/js/category-manager.js` oraz testy Jest w `obywatele` i `home`.
- **Co się zmieniło:** kontener `#citizens-audio-tracks` z elementami `<audio>` zdalnych uczestników nie jest już renderowany w `base.html`; `citizens_list.js` tworzy go (lub przenosi istniejący) jako dziecko `documentElement`, czyli poza `<body>`, którego zawartość htmx podmienia przy nawigacji boostowanej. Handler `wk:page-content-loaded` dodatkowo wywołuje `retryAudioPlayback()`, więc ewentualne wstrzymanie odtwarzania jest wznawiane natychmiast po swapie zamiast czekać na interwał 5-sekundowy. Niezależnie bootstrap menedżera kategorii przestał polegać na inline'owym skrypcie wywołującym `window.initCategoryManager`: partial `_category_manager_init.html` emituje teraz inertny `<div data-category-manager-config>` z konfiguracją w data-atrybutach, a `category-manager.js` sam skanuje te elementy przy wykonaniu, na `DOMContentLoaded` i na `wk:page-content-loaded` (strażnik przed podwójną inicjalizacją w dataset). Kontrakt `initCategoryManager(modalId, urls, msg)` pozostał niezmieniony.
- **Uzasadnienie:** przy przejściach między zwykłymi stronami (np. Ludzie → Dokumenty) słychać było krótką przerwę w audio pokoju. Połączenie LiveKit i publikacja mikrofonu są podczas nawigacji stabilne (zweryfikowane logami webrtc w obu przeglądarkach), więc problem dotyczył toru przychodzącego: htmx fizycznie przenosiło elementy `hx-preserve` z żywymi `<audio>` podczas swapu (w Firefox przez remove+insert, bo `moveBefore` jest dostępne dopiero od wersji 144), a wstrzymane odtwarzanie nie było wznawiane aż do interwału lub interakcji. Umieszczenie kontenera poza `<body>` eliminuje przenoszenie z definicji i nie zależy od wsparcia `moveBefore`; htmx nie może go też odnaleźć po `id`, bo przychodzący HTML nie zawiera już tego elementu. Błąd `window.initCategoryManager is not a function` przy wejściu na `/board/` wynikał z kolejności wykonania: dynamicznie wstawiane przez htmx skrypty zewnętrzne są asynchroniczne, więc inline'owy init wykonywał się przed załadowaniem `category-manager.js` — inicjalizacja sterowana markupiem usuwa tę zależność w obu trybach ładowania.
- **Weryfikacja:** pełny `scripts/run_tests.py --no-playwright` zielony — Ruff check/format, regression scan, UI guard, kontrola Tailwind, Django check, compilemessages, collectstatic, 1695 testów pytest i 408 testów Jest. Nowe testy Jest: kontener pozostaje poza body po symulowanym swapie, kontener jest tworzony gdy strona go nie renderuje, wznawianie odtwarzania po `wk:page-content-loaded` oraz inicjalizacja menedżera kategorii z nośnika konfiguracji po zdarzeniu nawigacji. Test widoku obywateli asertuje teraz brak statycznego kontenera w HTML.
- **Spodziewany efekt:** przejścia między stronami w trakcie rozmowy głosowej nie powodują słyszalnej przerwy w odtwarzaniu zdalnych uczestników, a menedżer kategorii na boardzie, w działaniach i w rozliczeniach działa również po nawigacji boostowanej, nie tylko po pełnym przeładowaniu. Jeśli przerwa nadal będzie słyszalna, pozostaje mechanizm zagłodzenia wątku głównego podczas synchronicznego swapu — wtedy następnym krokiem jest rozbicie pracy settle na krótsze porcje.

## 2026-12-17: Odporność wygładzania transkrypcji na błędy NVIDIA

- **Zmienione obszary:** `core/services/transcription_analysis.py`, testy `core/test_transcription_analysis.py` i ten log.
- **Co się zmieniło:** `SMOOTHING_CHUNK_CHARS` zmniejszono z 12 000 do 6 000, więc każdy request do modelu zawiera mniej wpisów transkrypcji. Wywołanie wygładzania jednego chunka jest ponawiane do `SMOOTHING_MAX_ATTEMPTS` (3) razy z rosnącym opóźnieniem `SMOOTHING_RETRY_BACKOFF_SECONDS` (2 s × numer próby) przy błędach walidacji odpowiedzi, błędach JSON, błędach HTTP i timeoucie; po wyczerpaniu prób wyjątek jest rzucany dalej bez zapisu. Prompt i kontrakt odpowiedzi nie zmieniły się.
- **Uzasadnienie:** na produkcji `analyze_transcription --date 2026-12-16` dla instancji 12 raz zakończył się `ValueError: NVIDIA transcript smoothing response has invalid entries`, bo model zwrócił inną liczbę elementów `entries` niż chunk wejściowy — strict JSON schema nie gwarantuje liczby elementów. Mniejszy chunk zmniejsza szansę zgubienia wpisu, a retry z backoffiem pokrywa błędy przejściowe bez ręcznego powtarzania komendy; sama analiza (osobne wywołanie) nie została objęta retry.
- **Weryfikacja:** `pytest core/test_transcription_analysis.py -n 0` — 18 testów zielonych, w tym nowe: retry po nieprawidłowej liczbie wpisów kończy się sukcesem (3 wywołania HTTP, jeden `sleep(2)`) i rezygnacja po `SMOOTHING_MAX_ATTEMPTS` bez nadpisania dokumentu. Istniejące testy odrzucania nieprawidłowych odpowiedzi wygładzania patchują `time.sleep`, żeby nie czekać na backoff.
- **Spodziewany efekt:** sporadyczne błędy modelu przy wygładzaniu nie przerywają nocnej analizy; przy trwałej awarii chunku komenda nadal kończy się kontrolowanym błędem bez nadpisania transkrypcji.

## 2026-12-16: Redis w CI bez kontenera Docker Hub

- **Zmienione obszary:** `.github/workflows/status-checks.yml` (job `playwright`) i ten log.
- **Co się zmieniło:** usunięto serwisowy kontener `redis:7` pobierany anonimowo z Docker Hub; zamiast tego job instaluje `redis-server` z repozytorium apt runnera Ubuntu 24.04 (Redis 7.0.x), uruchamia go przez `systemctl` i weryfikuje `redis-cli ping`. Zmienne `REDIS_HOST` wskazujące `127.0.0.1:6379` pozostają bez zmian.
- **Uzasadnienie:** anonimowe pobrania obrazów z Docker Hub ze współdzielonych adresów IP runnerów GitHub Actions są losowo odcinane rate limitem (`toomanyrequests`), co powodowało niestabilność CI niezależną od zmian w kodzie. Instalacja z apt usuwa zależność od Docker Hub całkowicie, bez nowych sekretów ani zewnętrznych mirrorów; Redis nadal jest prawdziwą instancją wersji 7 na localhost, więc wierność testów Channels/cache się nie zmienia.
- **Weryfikacja:** lokalna walidacja składni YAML i struktury joba (brak `services`, obecność kroku instalacji); pełna weryfikacja nastąpi przy najbliższym przebiegu CI po wypchnięciu zmiany.
- **Spodziewany efekt:** job `playwright` przestaje losowo padać na starcie z powodu limitów Docker Hub; czas instalacji Redisa z apt jest porównywalny z czasem pobierania obrazu.

## 2026-12-16: Plan opcji „Wstrzymuję się” odłożony do decyzji

- **Zmienione obszary:** nowy dokument `docs/postponed/PLAN_WSTRZYMUJE_SIE.md` i ten log; kod aplikacji niezmieniony.
- **Co się zmieniło:** analiza obecnego stanu (neutralny `Rate=0` w `obywatele`, binarne `VoteCode.vote` + bufor Redis w `glosowania`, usuwanie głosu przy pustym wyborze w `ankiety`) została zebrana w plan wraz z zakresem prac i sześcioma otwartymi decyzjami (reguła wyniku referendum, relacja do „Indifferent”, semantyka ankiet wielokrotnego wyboru, obsługa danych historycznych, lokalizacja fundamentalnych zasad, jednolita etykieta).
- **Uzasadnienie:** obszary dotknięte zmianą (schemat bazy, logika głosowań, zasady członkostwa) wymagają konsultacji, a użytkownik chce przemyśleć decyzje przed wdrożeniem — plan utrwala ustalenia bez ruszania kodu.
- **Weryfikacja:** nie dotyczy — zmiana wyłącznie dokumentacyjna.
- **Spodziewany efekt:** po podjęciu decyzji plan stanowi zatwierdzoną podstawę implementacji w trzech modułach.

## 2026-12-16: Nocne wygładzanie i analiza transkrypcji przez NVIDIA

- **Zmienione obszary:** `core/services/transcription_analysis.py` (nowa usługa), `board/management/commands/analyze_transcription.py`, `board/services.py` (sekcja analizy, format wpisów i kolejność dopisków), `zzz/scheduler.py`, `zzz/settings.py`, `.env.example`, `locale/pl`, testy `core/test_transcription_analysis.py` oraz `zzz/tests/test_scheduler.py`, `docs/AUDIO.md`, `docs/DEPLOYMENT_INSTRUCTIONS.md` i ten log.
- **Co się zmieniło:** scheduler uruchamia codziennie o 04:00 komendę `analyze_transcription`; zadanie nie trzyma wspólnego `_db_lock` podczas długiego oczekiwania na zewnętrzne API. Komenda wybiera najnowszy dokument `transkrypcje-YYYY-MM-DD` (opcjonalnie `--date`) i najpierw wygładza transkrypcję przez NVIDIA Chat Completions. Prompt modelu usuwa wypełniacze typu „yy”, „mm”, „eee”, zająknięcia, powtórzenia oraz adnotacje hałasu/reakcji w nawiasach kwadratowych, zachowując nawiasy z treścią merytoryczną i bez streszczania. Godziny i mówcy są zachowywani poza odpowiedzią modelu; odpowiedź jest walidowana pod kątem liczby, kolejności, indeksów, kształtu wpisów oraz nienaturalnego wydłużenia tekstu. Wygładzona treść trwale zastępuje surową transkrypcję w dokumencie, a wpisy oczyszczone do pustego tekstu znikają; standardowy mechanizm wersji board zachowuje stan sprzed nadpisania, o ile dzienna wersja nie istnieje. Dopiero wygładzona transkrypcja jest analizowana z wymuszonym JSON schema; na końcu dokumentu powstaje sekcja „Analiza transkrypcji” z widoczną informacją o automatycznym wygładzeniu, wiedzą merytoryczną oraz zadaniami do wykonania pogrupowanymi po osobach. Zgodnie z decyzją użytkownika action points pozostają listą tekstową w dokumencie — nie są tworzone zadania w module działań. Sekcja ma znacznik `data-transcription-analysis="1"`, więc dokument nie jest przetwarzany ponownie bez `--force`; późniejsze dopiski transkrypcji trafiają przed sekcję analizy. Wiedza, action points i wygładzanie są wykonywane promptem modelu, bez regexowej interpretacji treści. Brak `NVIDIA_API_KEY` oznacza kontrolowany no-op. Odpowiedź modelu jest escapowana przed zapisem HTML, status HTTP 202 NVIDIA jest odpytywany w ramach limitu czasu, a zapis jest atomowy i przerywany, gdy transkrypcja zmieni się podczas wywołań API.
- **Uzasadnienie:** nocne przetworzenie ma poprawić czytelność surowej transkrypcji oraz zachować wiedzę i przypisania zadań bez ręcznej analizy. Model dostaje transkrypcję jako niezaufane dane, a strukturalna walidacja indeksów oraz liczby wpisów ogranicza ryzyko nadpisania dokumentu niepoprawną odpowiedzią. Użytkownik wybrał `nvidia/nemotron-3.5-lightning-30b-a3b` jako model domyślny ze względu na duży kontekst. Wywołanie wyłącza reasoning przez `chat_template_kwargs.enable_thinking=false`, ponieważ w przeciwnym razie Lightning może zużyć limit tokenów na `reasoning_content` i zwrócić puste `content`; żywy smoke potwierdził, że endpoint przyjmuje wtedy strict `response_format=json_schema` mimo braku tego pola w opublikowanym schema.
- **Weryfikacja:** pełny `scripts/run_tests.py --no-playwright` zielony — Ruff check/format, regression scan, UI guard, kontrola Tailwind, Django check, compilemessages, collectstatic, 1693 testów pytest i 404 testy Jest. Smoke `manage.py analyze_transcription` bez klucza zwraca `status=not_configured` bez wywołania API. Testy obejmują zapis sekcji, escaping, deduplikację, widoczną informację o wygładzeniu AI, usuwanie wpisów samych hałasów, chunking długiej transkrypcji, odrzucenie zmienionej kolejności, pustego wyniku oraz nienaturalnie wydłużonego wpisu bez nadpisania dokumentu, zachowanie surowej wersji dokumentu, idempotencję, `--force`, `--date`, polling 202, brak klucza, niepoprawny JSON, rejestrację crona o 04:00 i nietrzymanie `_db_lock` podczas wywołania. Przez prawdziwe API NVIDIA finalny smoke Lightning przeszedł strict schema po wyłączeniu reasoning: usunięto wypełniacze, powtórzenia i hałas oraz zachowano merytoryczny nawias. W prostym teście analizy Lightning poprawnie rozdzielił fakty i zadanie, ale przekręcił polską formę słowa („prześłać” zamiast „przesłać”), więc jakość parafraz tego modelu trzeba obserwować; model pozostaje konfigurowalny. Wcześniej, gdy lokalna konfiguracja wskazywała Bolt, po zgodzie użytkownika przetworzono lokalny dokument `transkrypcje-2026-12-15`: `status=analyzed`, 11 linii surowej treści zredukowano do 7 wpisów, 4 nietemporalne adnotacje nawiasowe usunięto, sekcja analizy powstała raz, a surowy stan pozostał w wersji dokumentu.
- **Spodziewany efekt:** po skonfigurowaniu `NVIDIA_API_KEY` najnowsza transkrypcja jest raz na dobę czytelnie wygładzana oraz dostaje podsumowanie wiedzy i zadań w tym samym dokumencie, bez duplikowania analizy i bez tworzenia niezatwierdzonych zadań systemowych.

## 2026-12-16: Zachowanie podziałów linii transkrypcji w TinyMCE

- **Zmienione obszary:** `core/richtext.py` (`plain_text_to_tinymce_html`), `board/forms.py`, `board/services.py`, testy `board/test_services.py`, `board/test_views.py` i `zzz/tests/test_richtext.py`, `docs/AUDIO.md` oraz ten log.
- **Co się zmieniło:** nowe wpisy transkrypcji są zapisywane jako escapowane akapity HTML `<p>[HH:MM] Mówca: tekst</p>`, z `<br>` dla wieloliniowych fragmentów. Starsze dokumenty czysto tekstowe są konwertowane do równoważnego HTML przy otwarciu w edytorze TinyMCE oraz przed pierwszym dopisaniem nowego wpisu HTML. Dopiski transkrypcji trafiają przed ewentualną sekcję analizy.
- **Uzasadnienie:** TinyMCE interpretuje treść jako HTML, więc surowe `\n` są w edycji nieznaczącym białym znakiem; zapis sklejał wypowiedzi, a po powstaniu tagów HTML sanitizer przestawał zamieniać `\n` na `<br>` również przy podglądzie.
- **Weryfikacja:** pełny `scripts/run_tests.py --no-playwright` zielony — 1693 testów pytest i 404 testy Jest wraz z kontrolami statycznymi. Ukierunkowane testy obejmują escaping mówcy i treści, konwersję legacy plaintext, wartość początkową formularza oraz zachowanie wielu wpisów w jednym dokumencie.
- **Spodziewany efekt:** transkrypcja zachowuje osobne linie/akapity zarówno przy wyświetlaniu, jak i po otwarciu oraz zapisaniu w TinyMCE; istniejące teksty nie są dodatkowo psute przez kolejne dopiski.

## 2026-12-16: Twarda granica nawigacji czatu z aktywności

- **Zmienione obszary:** konfiguracja `hx-boost` w `base.html`, `wkNavigate` w `app.js`, linki tytułów feedu na stronie aktywności i dashboardzie, kontrakt architektoniczny w `AGENTS.md`, testy Jest oraz regresja Playwright.
- **Co się zmieniło:** Wejście do `/chat/` z linków i z `wkNavigate` wykonuje pełne załadowanie dokumentu zamiast podmiany `<body>` przez HTMX. Linki czatu są wykluczone z boostowania, a tytuły elementów feedu mają `hx-boost="false"`, więc kliknięcie obsługuje wyłącznie logika wiersza po zapisaniu przeczytania. Test E2E sprawdza wejście przez fragment wiadomości, powrót Wstecz i ponowne wejście do pokoju.
- **Uzasadnienie:** HTMX traktował fragment `#room_id=...&message_id=...` jak nieprawidłowy selektor, a ponownie wstawiony moduł ES czatu nie inicjalizował się po podmianie `<body>`. Czat jest osobną warstwą realtime z własnym WebSocketem, więc wejście do niego powinno być granicą pełnej nawigacji, analogicznie do wyjścia z czatu.
- **Weryfikacja:** pełny `scripts/run_tests.py` z Playwright przechodzi: Ruff check/format, regression scan, UI guard, kontrola Tailwind, Django check, compilemessages, collectstatic, 1668 testów pytest, 404 testy Jest oraz 51 testów Playwright zaliczonych i 18 pominiętych.
- **Spodziewany efekt:** Kliknięcie fragmentu wiadomości w aktywności otwiera właściwy pokój również po powrocie Wstecz, bez błędów JS, utraty inicjalizacji czatu i podwójnych żądań przy kliknięciu tytułu.

## 2026-12-16: Korekta deduplikacji normalizacji sortowania list

- **Zmienione obszary:** `core/utils.py`, widoki list `board`, `glosowania`, `home` i `tasks`, testy `board/test_views.py` oraz `tasks/tests/test_views.py`, `locale/pl/LC_MESSAGES/django.po` (regeneracja referencji).
- **Co się zmieniło:** Normalizację parametrów sortowania zebrano w publicznym `normalize_sort_order`; przywrócono inicjalizację `active_categories`; zachowano dotychczasowe fallbacki (`title/asc` na boardzie, `date/desc` w pozostałych listach); poprawiono wcięcia, kolejność importów i zakończenia linii LF w `board/views.py`; dodano testy regresji dla nieprawidłowych parametrów sortowania. Plik tłumaczeń zaktualizowano generatorem — zmieniły się wyłącznie referencje linii i data POT, bez utraty lub zmiany tłumaczeń.
- **Uzasadnienie:** Niezatwierdzona deduplikacja powodowała `NameError` na boardzie i zmieniała domyślne zachowanie fallbacków; pomocnicze funkcje prywatne importowane między modułami były też podatne na błędne użycie.
- **Weryfikacja:** pełny `scripts/run_tests.py --no-playwright` zielony — Ruff check/format, regression scan, UI guard, kontrola Tailwind, Django check, compilemessages, collectstatic, 1693 testów pytest i 404 testy Jest. Smoke `manage.py analyze_transcription` bez klucza zwraca `status=not_configured` bez wywołania API. Testy obejmują zapis sekcji, escaping, deduplikację, widoczną informację o wygładzeniu AI, usuwanie wpisów samych hałasów, chunking długiej transkrypcji, odrzucenie zmienionej kolejności, pustego wyniku oraz nienaturalnie wydłużonego wpisu bez nadpisania dokumentu, zachowanie surowej wersji dokumentu, idempotencję, `--force`, `--date`, polling 202, brak klucza, niepoprawny JSON, rejestrację crona o 04:00 i nietrzymanie `_db_lock` podczas wywołania. Przez prawdziwe API NVIDIA finalny smoke Lightning przeszedł strict schema po wyłączeniu reasoning: usunięto wypełniacze, powtórzenia i hałas oraz zachowano merytoryczny nawias. W prostym teście analizy Lightning poprawnie rozdzielił fakty i zadanie, ale przekręcił polską formę słowa („prześłać” zamiast „przesłać”), więc jakość parafraz tego modelu trzeba obserwować; model pozostaje konfigurowalny. Wcześniej, gdy lokalna konfiguracja wskazywała Bolt, po zgodzie użytkownika przetworzono lokalny dokument `transkrypcje-2026-12-15`: `status=analyzed`, 11 linii surowej treści zredukowano do 7 wpisów, 4 nietemporalne adnotacje nawiasowe usunięto, sekcja analizy powstała raz, a surowy stan pozostał w wersji dokumentu.
- **Spodziewany efekt:** Listy zachowują poprzednie sortowanie i wartości domyślne, board nie pada przy filtrach kategorii, a wspólny helper jest mniej podatny na nieprawidłowe użycie.

## 2026-12-15: Posprzątaj — podział dużych views.py na pakiety domenowe (C3)

- **Zmienione obszary:** `glosowania/views.py` (864 linie) → `glosowania/views/` (7 modułów), `tasks/views.py` (974) → `tasks/views/` (7), `obywatele/views.py` (1344) → `obywatele/views/` (5), `bookkeeping/views.py` (1287) → `bookkeeping/views/` (7); testy glosowania/obywatele (przepięcie targetów patchy), `docs/AUDIO.md` (aktualizacja ścieżki).
- **Co się zmieniło:** cztery monolityczne pliki widoków podzielone mechanicznie (ekstrakcja AST) na pakiety z modułami domenowymi — czysta reorganizacja bez zmian zachowania:
  - **Struktura:** glosowania: `common/proposals/voting/details/history/parameters/lists`; tasks: `common/lists/crud/actions/subtasks/categories/stats`; obywatele: `common/audio/onboarding/citizens/profile`; bookkeeping: `base/assets/resources/categories/partners/transactions/payments` (topologia gwiazdy — wszystko zależy tylko od `base`). Grafy zależności zweryfikowane jako acykliczne przed wykonaniem.
  - **Kontrakt importów zachowany w 100%:** `__init__.py` re-eksportuje wszystkie publiczne i prywatne nazwy, więc `from x import views`, `from x.views import Y` i `v.foo` działają bez zmian w urls/testach/komendach — kompletność ekstrakcji udowodniona maszynowo (porównanie zbiorów nazw top-level: identyczne, zero strat, zero dodatków).
  - **Testy przepięte na właściwe przestrzenie nazw** zgodnie z zasadą „patch where it's used": pomocnicze lokalne (np. `_safe_send_vote_state_changed`) patchowane w module konsumującym (`glosowania.views.proposals/...`), singletony obce (sygnały, `httpx.post`, `time.sleep`) patchowane kanonicznie u źródła — obiekt ten sam, semantyka identyczna.
  - **Napotkane pułapki ekstrakcji, obie wykryte i naprawione:** ast w Pythonie 3.14 raportuje `lineno` funkcji na linii `def` — pierwsza iteracja ucięła wszystkie dekoratory (wykrył test `test_status_lists_require_login`: brak 302 dla anonima); importy relatywne `from .models` wymagały pogłębienia do `from ..models` w gnieździe pakietu (wykrył `ModuleNotFoundError: tasks.views.models` przy budowie bazy testowej).
  - **Przywrócone komentarze merytoryczne** wypadające między definicjami (semantyka `score` zadań, klucze wtórne sortowania, kolejność statusów głosowań); świadomie nie przeniesiono czysto ozdobnych banerów sekcji bookkeeping (`# ##### Asset #####`), których funkcję nawigacyjną przejęły nazwy modułów.
  - **Kosmetyka:** label `sender='obywatele.views.dodaj'` zaktualizowany do faktycznej ścieżki (wartość czysto diagnostyczna — receiver nie filtruje po senderze).
- **Uzasadnienie:** punkt C3 audytu — nawigowalność i granice domenowe; monolit 800-1300 linii utrudniał orientację i recenzje.
- **Weryfikacja:** pełny `scripts/run_tests.py --no-playwright` zielony — ruff check+format, regression_scan, ui_guard, check_generated_css, django check, compilemessages, collectstatic, pytest 1666/1666, Jest 402/402; kompletność ekstrakcji zweryfikowana AST; spójność importów potwierdzona przejściem pełnego zestawu (import-chainy innych aplikacji konsumujących widoki).
- **Spodziewany efekt:** największy moduł widoków ma teraz 413 linii zamiast 1344; granice domenowe jawne w strukturze plików; koszt: importy zduplikowane w nagłówkach modułów (+~600 linii netto w 30 plikach zamiast 4).


## 2026-12-15: Posprzątaj — usunięcie warstwy kompatybilności legacy resources (C2)

- **Zmienione obszary:** `resources/models.py` + `resources/migrations/0009_remove_legacyentityreference.py` (usunięcie modelu `LegacyEntityReference`), `bookkeeping/views.py` + `urls.py` (usunięcie ścieżek i gałęzi legacy), `obywatele/views.py` + `urls.py` (usunięcie widoków-przekierowań legacy), `bookkeeping/apps.py` (usunięcie sygnału legacy), `bookkeeping/templates/bookkeeping/_asset_card.html` (uproszczenie), testy bookkeeping/obywatele/resources, `bookkeeping/tests/test_migrations.py` + klasy migracyjne w `resources/tests.py` (usunięte).
- **Co się zmieniło:** migracja resources zakończona dwa miesiące temu, więc zdjęta cała warstwa kompatybilności:
  - **`LegacyEntityReference` i stałe `LEGACY_*_SOURCE` usunięte** — nowa migracja `resources.0009` (RemoveConstraint + DeleteModel). Tabela mapowała stare klucze `Asset`/`ResourceListing` na `Entity`; po cutoverze była martwa.
  - **Legacy ścieżki URL usunięte** (`asset/<pk>/`, `resource/<pk>/...` bez `entity/` oraz redirecty w obywatele) — zostają kanoniczne `asset/entity/<pk>/` i `resource/entity/<pk>/...`. Stare zakładki/linki zwrócą 404 — celowe: ścieżka legacy cicho rozwiązywała by obiekt w kontekście finansowym, co przy kolizji kluczy było niebezpieczne.
  - **Widoki bookkeeping odchudzone** — zniknęły `_financial_entity_for_legacy_asset_pk`, gałęzie `legacy=True`, adnotacja `legacy_asset_pk` i wrappery legacy; logika zarządza wyłącznie encjami.
  - **Sygnał usuwania zasobów przy kasowaniu profilu zunifikowany** — dotąd kasował encje tylko gdy miały powiązanie legacy (zachowanie `on_delete=CASCADE` sprzed migracji); teraz wszystkie encje jednolicie podpadają pod projektowe `SET_NULL` — zasób po usunięciu profilu zostaje nieprzypisany. Potwierdza to istniejący test `test_deleting_assigned_member_leaves_entity_unassigned` w resources.
  - **Jednorazowe testy migracyjne usunięte** (18 testów bookkeeping + klasy w resources, ~630 linii) — weryfikowały jednorazowe przenosiny danych z października, dawno zaaplikowane na produkcji; na świeżych instalacjach przenosiny są puste. Padły nie przez błąd w zmianach, lecz przez kruchość rollbacków: ich poprawna kolejność trzymała się na przypadkowym tie-breaku sortowania topologicznego, zaburzonym przez 0009 (próba naprawy zależnościami pogorszyła wynik 1→6 faili, co potwierdziło diagnozę). Pliki migracji pozostają nienaruszone — historia i świeże instalacje nietknięte. Decyzja użytkownika.
- **Uzasadnienie:** warstwa kompatybilności po zakończonej migracji to czysty dług — podwójne ścieżki, podwójna logika, pułapki kolizji kluczy.
- **Weryfikacja:** pełny `scripts/run_tests.py --no-playwright` zielony — ruff check+format, regression_scan, ui_guard, check_generated_css, django check, compilemessages, collectstatic, pytest, Jest 402/402; smoke rozwiązywania wszystkich kanonicznych nazw URL; sweep referencji legacy w kodzie/szablonach/JS czysty; test profilu potwierdza unifikację na `SET_NULL`.
- **Spodziewany efekt:** jeden sposób adresowania zasobów i aktywów; brak podwójnej logiki zarządzania; spójna semantyka usuwania profilu. Uwaga operacyjna: produkcyjna migracja `resources.0009` usuwa tabelę `resources_legacyentityreference` (dane już nieużywane); stare linki bez `/entity/` zwrócą 404.


## 2026-12-15: Posprzątaj — deduplikacja serializacji użytkownika (C1)

- **Zmienione obszary:** `core/utils.py` (wspólne `serialize_user_brief` + `get_avatar_url`), `chat/serializers.py`, `chat/room_repository.py`, `chat/consumers.py`, `chat/command_handlers.py`, `tasks/views.py` (podpięcie pod wspólny helper), `chat/tests/test_services.py`, `locale/pl` (kosmetyka).
- **Co się zmieniło:** trzy rozjeżdżone kopie serializacji użytkownika (blok read_by w `chat/serializers.py` i `chat/room_repository.py` — kopie 1:1, oraz `tasks/views.py::_serialize_user`) zastąpione jednym helperem `serialize_user_brief` w `core/utils.py` — zgodnie z kontraktem „usługi współdzielone w core". Zachowania rozjechane zunifikowane: `get_avatar_url` łapał `Exception` w czacie, a tylko `ValueError` w tasks — teraz jedna semantyka. `tasks/views.py::_serialize_user` pozostał jako cienki wrapper dokładający `profile_url` (specyfika modułu).
- **Uzasadnienie:** deduplikacja — jedna definicja zamiast trzech dryfujących kopii.
- **Weryfikacja:** testy chat/tasks/obywatele zielone; pełny pipeline zielony łącznie z C2.
- **Spodziewany efekt:** zmiany serializacji (np. nowe pola) w jednym miejscu; brak dryfu semantyki awatarów.

## 2026-12-15: Posprzątaj — CORS no-op, deduplikacja resetu hasła, deduplikacja legacy CSS, skrypty ops, piny

- **Zmienione obszary:** `zzz/settings.py` + `requirements.txt` (usunięty `django-cors-headers`), `home/urls.py` + `home/templates/home/home.html` + `obywatele/management/commands/count_citizens.py` (jedno flow resetu hasła), `obywatele/tests/test_reputation.py` (test aktywacji na formacie allauth + żywe kliknięcie w link), `home/static/home/css/tailwind.css` + `tailwind.build.css` (deduplikacja legacy/canonical), `scripts/` (dwa jednorazowe skrypty ops usunięte), szablony `home/password_reset_*` i `templates/registration/` (usunięte).
- **Co się zmieniło:** drugi etap audytu uproszczeń (decyzje B użytkownika):
  - **`django-cors-headers` usunięty** — był no-opem: w żadnym miejscu nie ustawiono `CORS_*`, więc middleware jedynie dokładał `Vary: Origin` do każdej odpowiedzi, nigdy nie dodając nagłówków CORS. Usunięte z `INSTALLED_APPS`, `MIDDLEWARE` i `requirements.txt`.
  - **Jedno flow resetu hasła zamiast dwóch.** Dotąd współistniały: contrib (`/password_reset/`, link „Reset password" na stronie głównej, linki aktywacyjne z `count_citizens`) i allauth (`/accounts/password/reset/`, używane w testach). Zostaje allauth — lepszy bezpieczeństwem (token `EmailAwarePasswordResetTokenGenerator` unieważnia się przy zmianie e-maila, rate limiting). `count_citizens` generuje teraz linki aktywacyjne w formacie allauth (`account_reset_password_from_key`, uid base36 + ten sam token generator, którego używa walidacja — `allauth.account.forms.default_token_generator`). Usunięte: 4 ścieżki contrib z `home/urls.py`, szablony `home/password_reset_{form,done,confirm,complete}.html`, osierocony `password_reset_subject.txt` oraz katalog `templates/registration/` (jego jedyny plik obsługiwał wyłącznie flow contrib). Link na stronie głównej kieruje do `account_reset_password`.
  - **Deduplikacja legacy/canonical w `tailwind.css`.** Region „scalonych arkuszy etap 5.5" (linie 72–3184) pokrywał się z sekcją kanoniczną w 26 grupach selektorów: 10 reguł to dokładne duplikaty lub w pełni pokryte konflikty (kanoniczne wygrywa kaskadę — obie wersje w jednym `@layer components`, identyczna specyficzność, kanoniczne później), kolejne reguły skrócono do właściwości, których kanoniczne w ogóle nie ustawiają (`tw-sort-arrow` zostaje tylko `margin-left`, `tw-main-area` tylko `transition:none`, media `tw-sidebar-bottom` bez paddingu/marginesu/font-size nadpisywanych zerami). Po zabiegu analiza raportuje 0 duplikatów i 0 konfliktów (−132 linie źródła). Większość „konfliktów" była pozorna — kosmetyka zapisu `.65rem` vs `0.65rem`.
  - **Skrypty jednorazowe ops usunięte** (`audit_discussion_rooms_pods.sh`, `normalize_email_case_all_instances.sh`) — bez referencji; komenda `normalize_email_case` zostaje (idempotentna, przydatna dla instancji odtwarzanych ze starych kopii).
  - **Piny `setuptools`/`urllib3`/`msgpack` zweryfikowane jako celowe** — zastępują przeterminowane kopie z bundla obrazu bazowego `python:3.14` (runtime Dockerfile asertuje ich wersje); dodano komentarze wyjaśniające w `requirements.txt`, zgodnie z konwencją komentarza przy Twisted.
- **Uzasadnienie:** deduplikacja i prostota zgodnie z nadrzędnym celem; usunięcia potwierdzone skanami referencji i analizą kaskady CSS.
- **Weryfikacja:** ekwiwalencja kaskady CSS udowodniona maszynowo — efektywne (wygrywające) mapy deklaracji wszystkich dotkniętych selektorów identyczne przed i po, we wszystkich kontekstach media, zero zmian poza zakresem; test aktywacji przepięty na allauth rozszerzony o żywe kliknięcie w link (strona formularza, brak „Bad Token") oraz zachowane asercje unieważnienia tokenu po zmianie hasła; pełny `scripts/run_tests.py --no-playwright` zielony. Reorganizacja pozostałych ~690 grup legacy-only świadomie odłożona — przemieszczanie reguł między sekcjami zmienia kolejność kaskady dla różnych selektorów trafiających w ten sam element, więc wymaga pokrycia regresją wizualną.
- **Spodziewany efekt:** jeden audytowalny flow auth zamiast dwóch rozjechanych; mniej warstw middleware; koniec z pułapką edycji martwych reguł legacy w pokrytych konfliktach; dokumentacja pinów zamyka powtarzalne pytania audytowe.

## 2026-12-15: Posprzątaj — martwe CSS, szablony crispy, fixtures, zależności, vendored htmx

- **Zmienione obszary:** `home/static/home/css/tailwind.css` + `tailwind.build.css` + `tailwind.config.js` (martwe rodziny klas i wpisy safelist), `home/templates/tw/` (24 nieużywane szablony pakietu crispy), `scripts/import_fixtures.sh` + fixtures w `glosowania`/`chat`/`board` (usunięte), `requirements.txt` (`django-phonenumber-field`), `zzz/settings.py` + `home/templates/home/base.html` (htmx z `node_modules`), `obywatele/tests/test_views.py` (asercja nowej ścieżki htmx).
- **Co się zmieniło:** po audycji uproszczeń usunięto potwierdzone zerowymi referencjami śmieci (łącznie −1090 linii w 36 plikach):
  - **CSS:** 66 martwych reguł i 8 oczyszczonych list selektorów w `tailwind.css` (−283 linie źródła, −308 linii w buildzie). Usunięte rodziny m.in. `tw-citizens-toolbar` (markup zniknął w `9ef0b748`), `*-card-badges-row`, `tw-detail-status-badge--s1..s5`, `tw-status-dot*` (żywy system to `tw-presence-*`), nieużywane `tw-d-*` poza `none`/`flex`, `tw-hidden-mobile/tablet/desktop`, `tw-width-30`, `tw-min-w-12/20`, `tw-avatar-3xl/4xl` (jedyne nieużywane rozmiary) oraz wpisy tych klas w safelist; pattern avatarów zawężony do używanych rozmiarów. Selektory mieszane (np. `.tw-sort-btn:hover, .tw-arg-edit-btn:hover`) zostały oczyszczone tylko z martwych członów — żywe zachowane.
  - **Crispy:** 24 z 43 szablonów pakietu `tw/` nie miało ścieżki użycia — projekt używa wyłącznie `Layout`/`Field`/`Row`/`Column`/`Submit`; zostało dokładnie 19 szablonów domknięcia include'ów.
  - **Fixtures:** `board/fixtures/board.json` był zepsuty (pole `is_public` nie istnieje od migracji na `visibility`), a `import_fixtures.sh` ładował wszystkie fixtures bezwarunkowo mimo odpowiedzi „nie"; zero referencji w repo.
  - **Zależności:** `django-phonenumber-field` nie był w `INSTALLED_APPS` ani w żadnym imporcie — telefony obsługuje bezpośrednio `phonenumbers`.
  - **htmx:** vendored kopia bajt-w-bajt identyczna z `htmx.org@2.0.8` zastąpiona serwowaniem z `node_modules` przez `STATICFILES_DIRS` — ten sam mechanizm co leaflet; obraz produkcyjny zbiera pliki przez `collectstatic` w builderze, więc runtime nie potrzebuje `node_modules`.
- **Uzasadnienie:** deduplikacja i prostota zgodnie z nadrzędnym celem projektu; wszystkie usunięcia potwierdzone skanem referencji (szablony/JS/Python z uwzględnieniem konstrukcji dynamicznych `tw-avatar-{{ size }}`, `tw-toast-{{ level_tag }}`, `tw-detail-meta-status-{{ task.status }}`) i archeologią gita.
- **Weryfikacja:** pełny `scripts/run_tests.py --no-playwright` zielony — ruff, regression_scan, ui_guard, check_generated_css, django check, collectstatic (327 plików), pytest (1695), Jest (402/402); dodatkowo zweryfikowano, że żywe klasy dynamiczne są obecne w buildzie, a martwe całkowicie wypurged, oraz smoke-test renderowania crispy i rozwiązywania `{% static 'htmx.min.js' %}`.
- **Spodziewany efekt:** mniej martwego kodu do przeczesywania przy zmianach UI; build CSS mniejszy; brak ręcznie kopiowanych zasobów przy upgrade htmx. Punkty audytu celowo niewykonane: martwe poddrzewo federacji w `chat/federation.py` (A3 — poza zakresem), decyzje użytkownika z sekcji B (CORS, `federated_read_by`, deduplikacja resetu hasła, scalanie legacy regionu tailwind.css).

## 2026-12-15: Naprawa regresji hx-boost — zagnieżdżony hx-preserve usuwał przyciski audio

- **Zmienione obszary:** `home/templates/home/base.html` (usunięcie `hx-preserve` z elementów zagnieżdżonych w `#citizens-audio-controls`), `e2e/dashboard-tiles.spec.js` (oczekiwanie na zapis preferencji przed reloadem).
- **Co się zmieniło:** htmx 2.0.8 nie obsługuje `hx-preserve` na elementach zagnieżdżonych w innym zachowywanym elemencie — podczas boostowanej nawigacji stare węzły potomków są wynoszone do „pantry”, a przy odtwarzaniu `Re()` kolidują z już przeniesionym kontenerem, przez co przyciski `global-citizens-audio-join`/`-mute`/`-device` znikały z DOM (test E2E „internal navigation preserves the authenticated audio document" padał na desktop i mobile). `hx-preserve` pozostało tylko na najbardziej zewnętrznym `#citizens-audio-controls`, który zachowuje całą grupę jako jednostkę — spójnie z resztą `base.html` (np. overlay udostępniania ekranu). Przy okazji utwardzony test `dashboard-tiles.spec.js`: po kliknięciu wiersza czeka teraz na odpowiedź POST `/dashboard-tiles/`, eliminując wyścig między optymistycznym UI a `page.reload()`.
- **Weryfikacja:** `npx playwright test` lokalnie na serwerze dev — cały zestaw E2E (w tym wcześniej padający test na obu viewportach) przechodzi; `scripts/regression_scan.py` OK.
- **Spodziewany efekt:** wewnętrzna nawigacja hx-boost zachowuje przyciski audio i wybór mikrofonu; mniej flakesów w E2E.

## 2026-12-15: Topbar — grupa segmentowa kontrolek audio, kolejność przycisków

- **Zmienione obszary:** `home/templates/home/base.html` (join+mute+picker w `tw-btn-group`, transkrypcja przed udostępnianiem ekranu), `home/static/home/css/tailwind.css` + `tailwind.build.css` (nowy komponent `tw-btn-group`), `obywatele/static/obywatele/js/citizens_list.js` (odsłanianie wrappera dropdownu), testy Jest, `docs/UI_STANDARDS.html`, `docs/UI_DEVELOPMENT_GUIDE.md`.
- **Co się zmieniło:** przyciski głośnika (dołącz/rozłącz), mikrofonu i wyboru mikrofonu zlewają się w jedną segmentową grupę o wspólnych krawędziach, więc widać, że tworzą grupę ustawień pokoju głosowego. Kolejność w topbarze: grupa audio → transkrypcja → udostępnianie ekranu. `tw-btn-group` to nowy wspólny komponent (zaokrąglenie tylko na końcach, nachodzące bordery, dziećmi mogą być `tw-btn` albo wrapper `tw-dropdown`); udokumentowany w UI_STANDARDS i UI_DEVELOPMENT_GUIDE.
- **Weryfikacja:** 401/401 Jest, `build:css`, `check_generated_css`, `regression_scan`, `ui_guard`, parsowanie `base.html`.
- **Spodziewany efekt:** topbar czytelniej komunikuje powiązanie kontrolek audio; wzorzec grupy segmentowej można reuse'ować.

## 2026-12-15: Wybór mikrofonu w pokoju głosowym

- **Zmienione obszary:** `obywatele/static/obywatele/js/citizens_list.js` (picker urządzeń, preferencja, constraint `deviceId`, republikacja toru), `home/templates/home/base.html` (caret + dropdown obok przycisku mikrofonu), `obywatele/static/obywatele/js/__tests__/citizens_list.test.js` (3 nowe testy), `locale/pl` (3 nowe msgid).
- **Co się zmieniło:** obok przycisku mikrofonu w topbarze jest caret otwierający dropdown z wyborem mikrofonu: „Domyślny mikrofon systemowy" plus urządzenia z `enumerateDevices()` (lista odświeżana po `devicechange` i po pierwszym nadaniu uprawnienia — wcześniej etykiety są niedostępne). Wybór zapisywany w `localStorage` per użytkownik jako `{id, label}`; Firefox rotuje `deviceId` między sesjami bez trwałego uprawnienia, więc nieaktualne `id` jest dopasowywane ponownie po etykiecie. Constraint trafia do `audioCaptureDefaults` jako `{ideal: id}` — odłączone urządzenie fallbackuje na domyślne zamiast wywalać przechwytywanie. Zmiana w trakcie rozmowy republikuje tor (`unpublishTrack` + `setMicrophoneEnabled(true)`), bo w LiveKit v2 `setMicrophoneEnabled(false)` tylko wycisza istniejący track; przy wyciszeniu tor jest odrzucany i odtwarzany przy najbliższym włączeniu mikrofonu.
- **Uzasadnienie:** Firefox (ani inne przeglądarki) nie daje trwałej kontroli nad wyborem mikrofonu — zawsze używa domyślnego urządzenia systemowego; wybór musi być po stronie aplikacji.
- **Weryfikacja:** 401/401 testów Jest (28 w `citizens_list.test.js`, w tym 3 nowe: renderowanie/persistencja pickera, constraint `{ideal}` + remap po etykiecie, republikacja w trakcie rozmowy), `npm run build:css`, `regression_scan`, `ui_guard`, `compilemessages`.
- **Spodziewany efekt:** użytkownik może wybrać inny mikrofon niż domyślny systemowy, także w trakcie rozmowy; wybór przeżywa odświeżenia i rotację deviceId w Firefoxie.

## 2026-12-15: Transkrypcja — auto-wyłączanie po 10 min ciszy, porządki

- **Zmienione obszary:** `core/services/transcription.py` (`note_speech`, `silence_exceeded`, `SILENCE_AUTO_DISABLE_SECONDS`, `set_active(auto=)`), `chat/views.py` (auto-disable przy segmencie), `chat/static/chat/js/transcription.js` (usunięte logi debugowe), `chat/tests/test_transcription.py`, `.env` (usunięte `ASR_KEEP_SEGMENTS`), `docs/AUDIO.md`.
- **Co się zmieniło:** transkrypcja wyłącza się automatycznie po 10 minutach bez rozpoznanej mowy żadnego uczestnika (licznik resetuje każdy niepusty transkrypt; baseline to moment włączenia). Oceniane leniwie przy napływie segmentu — wyłączenie broadcastuje stan jak ręczny toggle, więc klienci przestają nagrywać. Usunięte diagnostyczne `console.debug` z klienta i testowe segmenty audio z `media/transkrypcje/`.
- **Weryfikacja:** 13/13 testów `test_transcription.py` (w tym 3 nowe: auto-disable, reset licznika przez mowę, znacznik mowy po transkrypcji), 4/4 Jest, `ruff`.
- **Spodziewany efekt:** oszczędność kosztów ElevenLabs przy ciszy lub zakończonym spotkaniu bez ręcznego wyłączania; czystsze logi przeglądarki.

## 2026-12-15: Transkrypcja — ElevenLabs Scribe zamiast NVIDIA, grace period

- **Zmienione obszary:** `core/services/transcription.py` (`_transcribe_elevenlabs`, wybór transportu HTTP > ElevenLabs > gRPC, `accepts_segments` z grace period, logowanie toggle), `zzz/settings.py` (`ELEVENLABS_API_KEY`, `ELEVENLABS_STT_MODEL`, `ASR_KEEP_SEGMENTS`), `chat/views.py` (logi odrzuceń/segmentów), `chat/static/chat/js/transcription.js` (trailing flush, logi debug, resync przy 409), `chat/tests/test_transcription.py`, `docs/AUDIO.md`.
- **Co się zmieniło:** hostowany Parakeet RNNT zawsze auto-wykrywa język (polskiego nie da się wymusić — wariant `prompt` go nie obsługuje), więc polska mowa była transkrybowana po rosyjsku. Dodano backend ElevenLabs Scribe (`POST /v1/speech-to-text`, `model_id=scribe_v1`, `language_code` z `ASR_LANGUAGE`), który ma pierwszeństwo przed gRPC NVIDII gdy ustawiony `ELEVENLABS_API_KEY`. Segmenty są akceptowane jeszcze 120 s po wyłączeniu transkrypcji (trailing flush klienta), a klient po 409 resynchronizuje stan. `ASR_KEEP_SEGMENTS=True` pozwala zatrzymać audio do debugowania.
- **Weryfikacja:** live test ElevenLabs — polska mowa TTS → poprawny polski tekst („Dzień dobry. To jest test polskiej transkrypcji spotkania."), rosyjska próbka → poprawny angielski; 10/10 testów `test_transcription.py`, 4/4 Jest, `ruff`.
- **Spodziewany efekt:** transkrypcje po polsku bez cyrylicy; brak utraty segmentów przy wyłączaniu transkrypcji.

## 2026-12-15: Transkrypcja — poprawki po teście na żywo

- **Zmienione obszary:** `core/services/transcription.py` (`_transcribe_grpc` → `StreamingRecognize`, `_wav_pcm_bytes`), `chat/static/chat/js/transcription.js` (żądanie stanu mikrofonu przy każdym komunikacie stanu).
- **Co się zmieniło:** hostingowy NIM NVIDIA nie zwraca transkryptu przez unary `Recognize` ani przez streaming bez `max_alternatives=1` — `_transcribe_grpc` wysyła teraz config + chunki PCM (~200 ms) przez `StreamingRecognize` i skleja finalne transkrypcje; z pliku WAV wycinany jest sam PCM (wcześniej wysyłany był kontener WAV). W `transcription.js` zdarzenie `wk:citizens-audio-mic-sync` wysyłane jest przy każdym stanie `active=true` (nie tylko przy przejściu OFF→ON), więc użytkownik, który włączył transkrypcję po dołączeniu do pokoju z mikrofonem, zaczyna nagrywać.
- **Uzasadnienie:** test na żywo nie tworzył dokumentu — segmenty nie docierały albo ASR zwracało puste wyniki.
- **Weryfikacja:** end-to-end przez `manage.py shell` — prawdziwy WAV (mowa TTS) przeszedł gRPC NVIDIA i utworzył dokument `transkrypcje-YYYY-MM-DD` z dopiskiem; 12/12 testów `test_transcription.py` + `board/test_services.py`; `ruff`.
- **Spodziewany efekt:** segmenty z mikrofonu faktycznie trafiają do dziennego dokumentu transkrypcji.

## 2026-12-15: Transkrypcja — obsługa hostowanego API NVIDIA (gRPC)

- **Zmienione obszary:** `core/services/transcription.py` (wybór transportu HTTP/gRPC, `_transcribe_grpc` przez `riva.client.proto`), `zzz/settings.py` (`ASR_NIM_GRPC_TARGET`, `ASR_NIM_FUNCTION_ID`), `.env.example`, `requirements.txt` (`grpcio==1.86.1`, `nvidia-riva-client==2.28.0`, `websockets==15.0.1`), test `test_transport_prefers_http_then_grpc`, `docs/AUDIO.md`.
- **Co się zmieniło:** hostowany endpoint NVIDIA z build.nvidia.com jest dostępny wyłącznie przez gRPC — dodano drugą ścieżkę ASR (`Recognize` na `RivaSpeechRecognition`, metadane `function-id` + `authorization: Bearer`). Przy obu ustawionych URL i target gRPC wygrywa HTTP. `.env` deweloperskie przełączone na `grpc.nvcf.nvidia.com:443` + function-id modelu; `ASR_LANGUAGE` naprawione z `polish` na `multi` (wymagany kod BCP-47).
- **Weryfikacja:** probe gRPC na `grpc.nvcf.nvidia.com:443` z kluczem nvapi- przeszedł (połączenie + auth OK); 12/12 testów `test_transcription.py` + `board/test_services.py`; `ruff`.
- **Spodziewany efekt:** transkrypcja działa bez self-hosted GPU — audio idzie do hostowanego NVIDIA NIM.

## 2026-12-15: Transkrypcja głosu spotkań (NVIDIA Parakeet RNNT)

- **Zmienione obszary:** `core/services/transcription.py` (nowy — stan w Redis, klient Riva ASR NIM, zapis/obróbka segmentów), `board/services.py` (nowy — dokument dzienny + atomowy dopisek), `chat/views.py` + `chat/urls.py` (endpointy stanu/toggle/segmentu), `chat/consumers.py` (`transcription_state` w connect i relay), `chat/static/chat/js/transcription.js` (nowy moduł ES — toggle, miganie, nagrywanie WAV), `chat/static/chat/js/__tests__/transcription.test.js`, `obywatele/static/obywatele/js/citizens_list.js` (zdarzenie `wk:citizens-audio-mic`), `home/templates/home/base.html` (przycisk topbara + moduł), `home/static/home/css/tailwind.css` + `tailwind.build.css` (`tw-transcription-active`/`tw-transcription-blink`), `zzz/settings.py` + `.env.example` (`ASR_NIM_URL`, `ASR_NIM_API_KEY`, `ASR_LANGUAGE`), `locale/pl`, `docs/UI_STANDARDS.html`, `docs/UI_DEVELOPMENT_GUIDE.md`, `docs/AUDIO.md`, `board/test_services.py`, `chat/tests/test_transcription.py`, plan `docs/postponed/PLAN_TRANSKRYPCJI_SPOTKAN.md`.
- **Co się zmieniło:** globalny przełącznik transkrypcji w topbarze — każdy zalogowany może go włączyć/wyłączyć; stan trzymany w Redis i rozsyłany przez `/chat/stream/` (`transcription_state`), więc przycisk miga wszystkim zalogowanym. Przy włączonej transkrypcji każdy uczestnik z aktywnym mikrofonem nagrywa własny tor LiveKit jako ~30-s segmenty WAV 16 kHz mono (AudioContext + ScriptProcessor przez węzeł zerowego wzmocnienia — bez odtwarzania lokalnego) i wysyła je binarnie na `/chat/api/transcription/segment/`; backend transkrybuje przez Riva ASR NIM (`POST /v1/audio/transcriptions`) i dopisuje `[HH:MM] Mówca: tekst` do dokumentu board `transkrypcje-YYYY-MM-DD` (`visibility=group`, kategoria System, jeden dokument dziennie, dopiski atomowe przez `select_for_update`). Pliki audio są usuwane po udanej transkrypcji.
- **Uzasadnienie:** realizacja zatwierdzonego planu; wariant A (przechwytywanie per uczestnik po stronie klienta) daje etykiety mówców bez dekodowania audio na serwerze i bez nowych zależności.
- **Weryfikacja:** 11/11 testów Django (`chat/tests/test_transcription.py`, `board/test_services.py`), 4/4 testy Jest (`transcription.test.js`), 25/25 `citizens_list.test.js`, `npm run build:css`, `check_generated_css`, `regression_scan`, `ui_guard` (ikonę `fa-closed-captioning` dodano do słownika), `manage.py check`, `makemessages`/`compilemessages`.
- **Spodziewany efekt:** tekst rozmów trafia do dziennych dokumentów na tabie `group` w board; bez `ASR_NIM_URL` funkcja jest wyłączona. Znane ograniczenia v1: nakładające się wypowiedzi dają osobne fragmenty, brak retry/jobów porządkowych, audio z ukrytych kart może być niekompletne.

## 2026-12-15: Przycisk pełnego ekranu kafelka jako przełącznik

- **Zmienione obszary:** `obywatele/static/obywatele/js/citizens_list.js` (handler kliknięcia kafelka + nasłuchiwanie `fullscreenchange`), `home/templates/home/base.html` (`data-fullscreen-exit-label`), `locale/pl/LC_MESSAGES/django.po`/`.mo`, test `citizens_list.test.js`, `docs/UI_STANDARDS.html`, `docs/UI_DEVELOPMENT_GUIDE.md` i ten log.
- **Co się zmieniło:** przycisk pełnego ekranu na kafelku udostępniania wcześniej wołał `requestFullscreen()` bezwarunkowo — w trybie fullscreen klik nie robił nic. Teraz jest przełącznikiem: `document.fullscreenElement` → `exitFullscreen()`, inaczej `requestFullscreen()`. Ikona i etykieta ARIA podążają za zdarzeniem `fullscreenchange`: `fa-expand`/„Fullscreen" ↔ `fa-compress`/„Exit fullscreen".
- **Uzasadnienie:** zgłoszenie użytkownika — ikona powiększania nie pozwalała wyjść z pełnego ekranu.
- **Weryfikacja:** 29/29 testów Jest w `citizens_list.test.js` (nowy scenariusz toggle: wejście, podmiana ikony/etykiety, wyjście, powrót ikony), `node --check`, `ui_guard` (`fa-compress` dopisany do słownika ikon), `regression_scan`, `compilemessages`.
- **Spodziewany efekt:** kafelek wchodzi i wychodzi z pełnego ekranu tym samym przyciskiem; ikona zawsze odzwierciedla kolejny stan.

## 2026-12-15: Ikona stanu udostępniania — monitor na zielonym tle

- **Zmienione obszary:** `home/templates/home/base.html` (`[data-screen-share-on]` → `fa-display`), `docs/UI_STANDARDS.html`, `docs/UI_DEVELOPMENT_GUIDE.md` i ten log.
- **Co się zmieniło:** stan „trwa transmisja" przycisku udostępniania używa tego samego glifu monitora `fa-display` co stan spoczynku — stan jest rozróżniany kolorem tła (`tw-btn-success`). `fa-tower-broadcast` wprowadzone wcześniej tego dnia zostało wycofane na wniosek użytkownika.
- **Weryfikacja:** `ui_guard` (słownik ikon — `fa-tower-broadcast` usunięty jako nieużywany).

## 2026-12-15: Usunięcie limitu wysokości overlayu do 640 px

- **Zmienione obszary:** `home/static/home/css/tailwind.css` + wygenerowany `tailwind.build.css`.
- **Co się zmieniło:** `.tw-screen-share-overlay` miało `max-height: min(40rem, calc(100dvh - 7rem))` — limit 640 px pozostał po wersji sprzed geometrii drag/resize. Mimo że JS klamrował rozmiar do `innerHeight - 16px`, CSS przycinał wyrenderowaną wysokość do 640 px, zostawiając nieużywalne miejsce na dole okna. Limit zastąpiono `calc(100dvh - 1rem)`, spójnym z klamrą JS (margines 8 px z każdej strony); reguła mobilna `calc(100dvh - 5.5rem)` bez zmian.
- **Uzasadnienie:** zgłoszenie użytkownika — powiększany ekran nie sięgał dolnej krawędzi okna przeglądarki.
- **Weryfikacja:** `npm run build:css`, `check_generated_css`, `ui_guard`, `regression_scan`.
- **Spodziewany efekt:** overlay da się rozciągnąć do ~całej wysokości viewportu (przy zachowaniu proporcji pojedynczego kafelka szerokość dopasowuje się do wysokości).

## 2026-12-15: Ikona stanu udostępniania i wskaźnik jako przełącznik overlayu

- **Zmienione obszary:** `home/templates/home/base.html` (ikona `[data-screen-share-on]` → `fa-tower-broadcast`, atrybuty `data-label-hide`/`aria-pressed` na wskaźniku), `obywatele/static/obywatele/js/citizens_list.js` (`syncScreenShareIndicatorState`, handler kliknięcia wskaźnika jako toggle), `locale/pl/LC_MESSAGES/django.po`/`.mo`, test `citizens_list.test.js`, `docs/UI_STANDARDS.html`, `docs/UI_DEVELOPMENT_GUIDE.md`, plan i ten log.
- **Co się zmieniło:** przycisk udostępniania w stanie „trwa transmisja" ma nową ikonę `fa-tower-broadcast` zamiast `fa-screen-share` (czytelniejsza w małym rozmiarze, wariant `tw-btn-success` bez zmian). Wskaźnik `[data-citizens-screen-share-indicator]` nie tylko otwiera, ale i zamyka overlay — zamknięcie liczy się jako świadome (tłumienie auto-otwarcia do końca epizodu), a `aria-pressed` oraz `aria-label`/`title` przełączają się między `data-label` („Watch shared screen") a `data-label-hide` („Hide shared screen").
- **Uzasadnienie:** zgłoszenie użytkownika — ikona stanu transmitowania wyglądała nieczytelnie, a wskaźnik nie pozwalał zamknąć okienka bez szukania krzyżyka w nagłówku.
- **Weryfikacja:** 25/25 testów Jest w `citizens_list.test.js` (rozszerzony scenariusz toggle: zamknięcie, ponowne otwarcie, tłumienie auto-otwarcia nowego nadawcy, atrybuty ARIA), `node --check`, `ui_guard` (słownik ikon uzupełniony o `fa-tower-broadcast`), `regression_scan`, `compilemessages`.
- **Spodziewany efekt:** stan „udostępnianie trwa" jest wizualnie odróżnialny od stanu spoczynku; overlay da się schować i przywrócić jednym przyciskiem w topbarze.

## 2026-12-15: Przejęcie udostępniania ekranu — ostatni nadawca wygrywa

- **Zmienione obszary:** `obywatele/static/obywatele/js/citizens_list.js` (stan `remoteScreenShareClaims`/`myScreenShareStartedAt`, `maybeYieldScreenShare`, hooki w `TrackSubscribed`/`TrackUnsubscribed`/`LocalTrackPublished`/`LocalTrackUnpublished`/`resetScreenShareState`), `home/templates/home/base.html` (`data-takeover-note` na overlayu), `locale/pl/LC_MESSAGES/django.po`/`.mo`, testy `citizens_list.test.js`, `docs/UI_DEVELOPMENT_GUIDE.md`, plan i ten log.
- **Co się zmieniło:** udostępnianie ekranu jest jednomiejscowe — gdy zdalny screen share pojawia się w trakcie własnej transmisji, klient kończy swoje udostępnianie, jeśli zdalna transmisja jest wyraźnie nowsza (ponad 1 s po starcie własnej) lub wygrywa rozstrzyganie remisu w oknie ±1 s (deterministyczne porównanie `sid` uczestników — dokładnie jeden ustępuje). Przejęty nadawca dostaje toast z imieniem przejmującego (`window.showToast`). Koordynacja jest w całości kliencka: wnioskowanie z kolejności zdarzeń subskrypcji, bez data-channel — `canPublishData` pozostaje `False`, token i backend bez zmian. Wiele kafelków może wystąpić co najwyżej przejściowo; `seenAt` zdalnej transmisji nadpisywany jest przy każdej subskrypcji, więc restart transmisji też liczy się jako nowe przejęcie.
- **Uzasadnienie:** użytkownik zgłosił, że dwa równoległe okna udostępniania są niepożądane — następny użytkownik powinien zastępować pierwszego. Wybrano prostsze podejście bez zmian uprawnień w tokenie; alternatywa przez LiveKit data channel (`publishData` + `canPublishData: True`) została odrzucona jako cięższa i security-relevant.
- **Weryfikacja:** 25/25 testów Jest w `citizens_list.test.js` (nowe scenariusze: yield przy wyraźnie nowszej transmisji + toast, rozstrzyganie remisu po `sid` w obie strony, ignorowanie starszych transmisji), `node --check`, `ui_guard`, `regression_scan`, `check_generated_css`, `compilemessages`.
- **Spodziewany efekt:** zawsze pozostaje jeden nadawca ekranu; przejęcie jest automatyczne i sygnalizowane; znaną granicą są bardzo nietypowe asymetrie opóźnień przy prawie idealnie jednoczesnym starcie — wtedy obaj mogą zakończyć i ponowienie udostępnienia działa normalnie.

## 2026-12-15: Proporcje okna overlayu wg udostępnianego ekranu

- **Zmienione obszary:** `obywatele/static/obywatele/js/citizens_list.js` (`screenShareVideoAspect`, chrome-aware `clampScreenShareSize`, delta resize, `--tw-video-ar` z metadanych wideo), `home/static/home/css/tailwind.css` + wygenerowany `tailwind.build.css` (`aspect-ratio` wideo z zmiennej), test `citizens_list.test.js`, `docs/UI_STANDARDS.html`, `docs/UI_DEVELOPMENT_GUIDE.md`, plan i ten log.
- **Co się zmieniło:** przy dokładnie jednym kafelku w siatce resize overlayu (uchwyt i strzałki) zachowuje proporcje udostępnianego ekranu — wysokość wyliczana z szerokości i `videoWidth`/`videoHeight`, z uwzględnieniem wysokości nagłówka i paddingów siatki. Przy wielu nadawcach rozmiar pozostaje swobodny. Kafelki wideo przechodzą z wymuszonego 16/9 na proporcje natywne (`--tw-video-ar` ustawiane przy `loadedmetadata`, fallback 16/9), więc ekrany o innym kształcie (np. pionowe) nie są już letterboxowane.
- **Uzasadnienie:** użytkownik zgłosił, że proporcje okienka przy resize są dowolne; naturalnym punktem odniesienia jest proporcja samego udostępnianego ekranu. Decyzja o zakresie (tylko pojedynczy kafelek) potwierdzona z użytkownikiem.
- **Weryfikacja:** 23/23 testy Jest w `citizens_list.test.js` (nowy scenariusz aspect-lock: pointer resize, klawiatura, powrót do swobodnego resize przy drugim nadawcy), `node --check`, `npm run build:css`, `ui_guard`, `regression_scan`.
- **Spodziewany efekt:** przy jednym udostępnionym ekranie okienko zachowuje jego proporcje podczas skalowania; obraz w kafelku wypełnia całą powierzchnię bez pasów dla nie-16:9.

## 2026-12-15: Przesuwany i rozciągalny overlay udostępnianego ekranu

- **Zmienione obszary:** `home/templates/home/base.html` (uchwyt `#citizens-screen-share-resize`), `obywatele/static/obywatele/js/citizens_list.js` (geometria, pointer drag/resize, obsługa klawiatury, reclamp po zmianie rozmiaru okna), `home/static/home/css/tailwind.css` + wygenerowany `tailwind.build.css` (style uchwytów, zmienne `--tw-ss-*`), `locale/pl/LC_MESSAGES/django.po`/`.mo`, `docs/UI_STANDARDS.html`, `docs/UI_DEVELOPMENT_GUIDE.md`, test `citizens_list.test.js` i ten log.
- **Co się zmieniło:** na desktopie (media `(pointer: fine) and (min-width: 700px)`) overlay da się przeciągać za nagłówek i rozciągać uchwytem w prawym dolnym rogu. Pozycja zapisywana jest w inline `left/top` z klamrowaniem do viewportu, a rozmiar w zmiennych CSS `--tw-ss-width`/`--tw-ss-height` — obejście zakazu `ui_guard` na inline `style.width/height`. Uchwyt jest przyciskiem: strzałki zmieniają rozmiar (Shift = większy krok). Na mobile gesty celowo wyłączone, bo panel i tak jest niemal pełnoekranowy.
- **Uzasadnienie:** overlay zasłaniał treść strony i nie dało się go dopasować do preferencji użytkownika; decyzja o zakresie (tylko desktop, własny uchwyt zamiast natywnego `resize: both`) została podjęta w rozmowie z użytkownikiem.
- **Weryfikacja:** 22/22 testy Jest w `citizens_list.test.js` (nowy scenariusz drag/resize/klawiatura), `node --check`, `npm run build:css`, `ui_guard` bez ostrzeżeń, `regression_scan`, `check_generated_css`.
- **Spodziewany efekt:** użytkownik może ustawić overlay tam, gdzie nie przeszkadza, i powiększyć obraz kosztem mniejszej ilości elementów UI.

## 2026-12-15: Ukrycie przycisku udostępniania ekranu domyślnie w HTML

- **Zmienione obszary:** `home/templates/home/base.html`, `obywatele/static/obywatele/js/citizens_list.js`, `obywatele/static/obywatele/js/__tests__/citizens_list.test.js` i ten log.
- **Co się zmieniło:** przycisk udostępniania ekranu w topbarze otrzymał `tw-d-none` już w markupie, a `citizens_list.js` usuwa tę klasę dopiero po stwierdzeniu, że przeglądarka udostępnia `navigator.mediaDevices.getDisplayMedia`.
- **Uzasadnienie:** wcześniej przycisk był renderowany widoczny, a JS dopiero po inicjalizacji ukrywał go na urządzeniach bez `getDisplayMedia` (m.in. cały Android). Przy pierwszym malowaniu strony na wolniejszym urządzeniu ikona mrygała przez chwilę i znikała — objaw zgłoszony jako „ikona pojawia się i znika po sekundzie".
- **Weryfikacja:** 21/21 testów Jest w `citizens_list.test.js` (DOM testowy odzwierciedla teraz markup z `tw-d-none`).
- **Spodziewany efekt:** brak mrygnięcia ikony przy ładowaniu strony na telefonach i starszych przeglądarkach; na urządzeniach z `getDisplayMedia` przycisk pojawia się od razu po inicjalizacji skryptu.

## 2026-12-15: Udostępnianie ekranu w rozmowie głosowej

- **Zmienione obszary:** `obywatele/views.py` (grant `canPublishSources` + claim `name` w tokenie LiveKit), `obywatele/tests/test_views.py`, `home/templates/home/base.html` (przycisk udostępniania, wskaźnik, overlay `hx-preserve`), `obywatele/static/obywatele/js/citizens_list.js` (publikacja, rozgałęziencie torów, overlay, aktywność), `home/static/home/css/tailwind.css` + wygenerowany `tailwind.build.css` (klasy `tw-screen-share-*`), `locale/pl/LC_MESSAGES/django.po`/`.mo`, `docs/UI_STANDARDS.html`, `docs/UI_DEVELOPMENT_GUIDE.md`, `docs/AUDIO.md`, plan `docs/postponed/PLAN_UDOSTEPNIANIA_EKRANU.md` i ten log.
- **Co się zmieniło:** użytkownicy połączeni z pokojiem głosowym mogą udostępniać ekran z dźwiękiem systemowym (`getDisplayMedia` → `setScreenShareEnabled` z `restrictOwnAudio`). Zdalne transmisje pojawiają się jako kafelki w overlayu, który otwiera się automatycznie przy pierwszej transmisji; świadome zamknięcie tłumi auto-otwarcie do końca epizodu, a wskaźnik w topbarze pozwala otworzyć go ręcznie. `screen_share_audio` miksuje się do kanału głosowego, ale jest wykluczony z detekcji „mówienia”. Pokój tworzy się z `adaptiveStream`/`dynacast`.
- **Uzasadnienie:** plan zatwierdzony przez użytkownika; serwer LiveKit nie wymaga zmian, a kontrakty backendu pozostają bez zmian (zero migracji). `restrictOwnAudio` potwierdzone w przypiętym SDK 2.26.2.
- **Weryfikacja:** `scripts/run_tests.py --no-playwright` — pełny pipeline zielony: Ruff, Django check, regression scan, UI guard (bez ostrzeżeń po uzupełnieniu słownika ikon), kontrola świeżości `tailwind.build.css`, compilemessages, collectstatic, **1679 testów pytest** i **390 testów Jest** (w tym 2 nowe scenariusze screen share w `citizens_list.test.js`). Playwright pominięty — wymaga dedykowanego serwera E2E; scenariusze ręczne opisane w planie.
- **Spodziewany efekt:** uczestnicy rozmowy grupowej widzą udostępniany ekran bez ręcznego klikania, a całość działa responsywnie i dostępnie (etykiety, Escape, fullscreen per kafelek).

## 2026-12-14: Zachowanie scrolla po dodaniu podzadania

- **Zmienione obszary:** `tasks/templates/tasks/task_detail.html`, `tasks/tests/test_views.py` i ten log.
- **Co się zmieniło:** formularz modalny dodawania i edycji podzadania oznaczono atrybutem `data-preserve-scroll`, więc istniejący `scroll-restore.js` zapisuje pozycję scrolla przed POST-em i przywraca ją po przeładowaniu szczegółów działania.
- **Uzasadnienie:** dodanie lub edycja podzadania nadal kończy się standardowym POST-em i redirectem na tę samą stronę; bez zapisanego scrolla przeglądarka otwiera ją od góry.
- **Weryfikacja:** ukierunkowany test `TaskSubtaskViewTest::test_subtask_name_editing_uses_a_modal_and_renders_nested_items`, `ruff check tasks/tests/test_views.py`, `scripts/regression_scan.py` i `git diff --check`; pełny zestaw testów nie był uruchamiany.
- **Spodziewany efekt:** po zapisaniu podzadania strona pozostaje w tym samym miejscu, w którym użytkownik otworzył formularz.

## 2026-12-14: Klikalne linki w notatkach działania

- **Zmienione obszary:** wspólne renderowanie tekstu w `core/richtext.py`, filtr szablonów `plain_links`, sekcja notatek w szczegółach działania, testy sanityzacji i widoku, referencje tłumaczeń PL oraz ten log.
- **Co się zmieniło:** adresy URL i zapis `www.` w notatkach są renderowane jako klikalne linki. W notatkach każdy taki link otrzymuje `target="_blank"` i `rel="noopener"`, więc otwiera się w nowym oknie/karcie bez dostępu do `window.opener`. Notatki pozostają zwykłym tekstem: znaki nowej linii są zachowane, a HTML wpisany przez użytkownika jest wyświetlany jako tekst, nie wykonywany ani interpretowany jako znaczniki.
- **Uzasadnienie:** notatki zespołu często wskazują zewnętrzne dokumenty lub powiązane strony; link nie powinien wymagać kopiowania adresu ani zastępować otwartego działania. Odrębna ścieżka dla zwykłego tekstu nie rozszerza notatek o HTML zasługujący na edytor rich text. Dotychczasowa polityka `richtext` w innych treściach pozostaje bez zmian: nadal tylko linki zewnętrzne otwierają nową kartę.
- **Weryfikacja:** 42/42 testów `zzz/tests/test_richtext.py`, ukierunkowany test widoku szczegółów oraz pełny `E2E_BASE_URL=http://localhost:8006 .venv/Scripts/python.exe scripts/run_tests.py` — Ruff, Django check, regression scan, UI guard, kontrola Tailwind, compilemessages, collectstatic, pytest, 388/388 testów Jest i 50/50 uruchomionych testów Playwright (17 skipped zgodnie z konfiguracją).
- **Spodziewany efekt:** członkowie zespołu mogą kliknąć adres zapisany w notatkach i otworzyć go obok aplikacji, bez utraty obecnego kontekstu działania.

## 2026-12-14: Stała sekcja notatek w szczegółach działania

- **Zmienione obszary:** szablon szczegółów działania, testy widoków, referencje tłumaczeń PL i ten log.
- **Co się zmieniło:** karta „Notatki” jest renderowana zawsze, także gdy treść jest pusta; brak treści pokazuje neutralny znak `—`. Osoba z uprawnieniem do edycji notatek widzi w nagłówku sekcji przycisk „Edytuj”, prowadzący bezpośrednio do sekcji notatek formularza. Osoby bez uprawnień nadal nie widzą linku edycji.
- **Uzasadnienie:** pusta sekcja ujawnia miejsce na robocze ustalenia zespołu, a kontekstowy przycisk czyni edycję wykrywalną bez szukania ogólnej ikony w nagłówku strony. Rozwiązanie wykorzystuje istniejący formularz i politykę uprawnień bez nowego endpointu.
- **Weryfikacja:** 3 ukierunkowane testy widoków oraz pełny `E2E_BASE_URL=http://localhost:8006 .venv/Scripts/python.exe scripts/run_tests.py`: 1670 testów pytest, 388 testów Jest, 50 uruchomionych testów Playwright (17 skipped zgodnie z konfiguracją) oraz Ruff, Django check, regression scan, UI guard, kontrola Tailwind, compilemessages i collectstatic.
- **Spodziewany efekt:** członek zespołu od razu widzi sekcję notatek — także pustą — i może rozpocząć ich edycję przyciskiem przy niej.

## 2026-12-14: Edycja notatek działania przez zespół

- **Zmienione obszary:** polityka uprawnień `Task`, formularze i widok edycji działania, akcja edycji w szczegółach, testy widoków, tłumaczenie PL i ten log.
- **Co się zmieniło:** koordynator zachowuje dotychczasowy zakres edycji, a zatwierdzony członek zespołu otrzymuje ten sam formularz w wariancie wyłącznie z notatkami. Osoba spoza zespołu oraz zgłoszony, ale niezatwierdzony pomocnik nadal nie mają dostępu; pola specyfikacji, terminu i kategorii nie są zapisywane z wariantu notatek. Wspólny predykat aktywnego członka zespołu obowiązuje też przy zarządzaniu podzadaniami.
- **Uzasadnienie:** notatki są roboczą informacją zespołu wykonującego działanie, więc ich aktualizacja nie powinna wymagać pośrednictwa koordynatora ani nadawania członkowi zespołu praw do specyfikacji.
- **Weryfikacja:** pełny `.venv/Scripts/python.exe scripts/run_tests.py --no-playwright` przechodzi: 1668 testów pytest, 388 testów Jest oraz Ruff, Django check, regression scan, UI guard, kontrola Tailwind i compilemessages. Dodatkowo cały pakiet `tasks/tests` przeszedł wcześniej w 200 testach.
- **Spodziewany efekt:** członek zespołu może uzupełniać i aktualizować notatki bez przejmowania koordynacji ani zmieniania specyfikacji działania.

## 2026-12-13: Przegląd i uproszczenie integracji AI

- **Zmienione obszary:** `core/services/ai_bot.py`, opis modelu `AIBotState`, testy bota, plan lokalnego AI i ten log.
- **Porządki:** czas feedu jest obliczany raz; treść historii jest sanitizowana raz; szczegóły decyzji wykorzystują już pobrane argumenty zamiast wykonywać osobne sortowane zapytanie oraz count; komentarz kursora nie sugeruje już stałego cyklu godzinowego.
- **Wyszukiwanie:** wyszukiwanie w jednej wskazanej kategorii pobiera do 10 wyników, zgodnie z limitem narzędzia; szerokie wyszukiwanie nadal ogranicza liczbę wyników na provider.
- **Wnioski i ryzyka:** plan opisuje ograniczenia pamięci i wyników, niezawodność receiptów oraz brak wspólnej blokady między cyklem natychmiastowym i APScheduler. Nie zmieniano schedulera ani zasad głosowania; blokada między procesami pozostaje odrębnym punktem do uzgodnienia.
- **Weryfikacja:** 47/47 testów `core/test_ai_bot.py` oraz pełny `.venv/Scripts/python.exe scripts/run_tests.py --no-playwright` przeszły: 1723 testy pytest, 390 testów Jest i pozostałe kontrole.

## 2026-12-13: Bezpośredni odczyt konkretnego głosowania

- **Zmienione obszary:** `core/services/ai_bot.py`, `core/test_ai_bot.py` i ten log.
- **Diagnoza:** feed zawiera jedynie skrót decyzji, a bot nie miał narzędzia do pobrania głosowania po numerze. Odczyt pełnej decyzji pomijał też m.in. konsekwencje, uchylane decyzje i szczegóły zmian parametrów, więc odpowiedź o konkretnym głosowaniu mogła być niepełna.
- **Co się zmieniło:** dodano tylko-do-odczytu narzędzie `read_decision` dla numerowanego głosowania; instrukcje rozróżniają odczyt po ID, wyszukiwanie po tytule i listę trwających referendów. Pełny opis uzupełniono o widoczne członkowi pola decyzji i stare argumenty; wynik oznacza odrębnie status odczytu i status decyzji.
- **Granice:** narzędzie nie zwraca wyborów głosujących, sum głosów ani kodów weryfikacyjnych. Lista argumentów pozostaje ograniczona do 20 wpisów i sygnalizuje, gdy została skrócona.
- **Weryfikacja:** `.venv/Scripts/python.exe scripts/run_tests.py --no-playwright` przechodzi: 1722 testy pytest, 390 testów Jest oraz pozostałe kontrole. Test odczytu po ID sprawdza tekst, konsekwencje, uchylane decyzje, parametry oraz brak danych o głosach.
- **Spodziewany efekt:** na pytanie o numer głosowania bot pobierze jego treść bez polegania na świeżości feedu albo dopasowaniu wyszukiwarki.

## 2026-12-13: Odpowiedź czatu przy zwykłej treści modelu

- **Zmienione obszary:** `core/services/ai_bot.py`, `core/test_ai_bot.py` i ten log.
- **Diagnoza:** log z udanym HTTP 200, `items=1` i `actions=0` wskazywał, że cykl nie zakończył się błędem dostawcy, ale nie wykonał akcji. `_run_agent` ignorował pole `content`, gdy model nie zwrócił `tool_calls`; element dostawał receipt `no_action`, więc bot nie wysyłał odpowiedzi.
- **Naprawa:** jeśli model zwróci tekst bez wywołania narzędzia, a w cyklu jest jednoznacznie jeden adresowany pokój, tekst jest przekazywany przez istniejącą ścieżkę `reply_in_chat`. Zachowuje ona kontrolę dostępu, limit długości i idempotencję. Nieadresowane wiadomości ani cykle z adresowanymi wiadomościami z wielu pokoi nie dostają takiego fallbacku.
- **Diagnostyka:** logujemy wyłącznie obecność tekstu, liczbę/nazwy znanych narzędzi i status akcji; nie logujemy promptu, treści odpowiedzi ani argumentów narzędzi. Natychmiastowy cykl dopisuje teraz liczbę elementów i akcji.
- **Spodziewany efekt:** zwykła tekstowa odpowiedź NVIDIA nie będzie już gubiona przy bezpośrednim DM-ie albo jednoznacznej wzmiance.
- **Weryfikacja:** `.venv/Scripts/python.exe scripts/run_tests.py --no-playwright` przechodzi: 1721 testów pytest, 390 testów Jest oraz pozostałe kontrole.

## 2026-12-13: Pełna historia prywatnej rozmowy bota

- **Zmienione obszary:** `core/services/ai_bot.py`, `core/test_ai_bot.py` i ten log.
- **Co się zmieniło:** do żądania Chat Completions trafiają wcześniejsze wiadomości z prywatnego DM-u jako natywne naprzemienne role `user`/`assistant`, w kolejności chronologicznej. Dla prywatnego pokoju 1:1 nie ograniczamy liczby wiadomości ani długości pojedynczej wiadomości.
- **Uzasadnienie:** poprzednio historia była osadzona wewnątrz JSON bieżącego kontekstu, zamiast być przekazana jako rzeczywiste tury rozmowy. Model mógł więc nie traktować jej jako wcześniejszej rozmowy.
- **Granice:** historia jest ładowana tylko z pokoi, do których bot ma dostęp. Dla jednego adresowanego pokoju trafia do API jako role rozmowy; przy kilku pokojach pozostaje rozdzielona według `room_id` w kontekście JSON, aby nie mieszać rozmów. Dla pokoi innych niż prywatny DM 1:1 nadal obowiązuje limit ostatnich tur. Bardzo długi DM może przekroczyć limit kontekstu dostawcy.
- **Weryfikacja:** `.venv/Scripts/python.exe scripts/run_tests.py --no-playwright` przechodzi: 1719 testów pytest, 390 testów Jest oraz Ruff, Django check i pozostałe kontrole.
- **Spodziewany efekt:** w kolejnym pytaniu w tym samym prywatnym DM-ie bot otrzymuje wcześniejsze pytania i własne odpowiedzi, a nie tylko ostatnie kilka wiadomości ani opis historii w JSON.

## 2026-12-13: Ukrycie prywatnych DM-ów z botem w aktywności

- **Zmienione obszary:** `home/services/dashboard.py`, `home/views.py`, `home/test_activity.py` i ten log.
- **Co się zmieniło:** aktywność na stronie, pulpit, liczniki nieprzeczytanych i widok zakładek pomijają wiadomości z prywatnych rozmów 1:1, których uczestnikiem jest skonfigurowane konto bota.
- **Uzasadnienie:** prywatna historia rozmowy z botem nie powinna pojawiać się w ogólnej aktywności.
- **Granice:** filtr działa wyłącznie na warstwie prezentacji `home`; wiadomości pozostają w czacie i w feedzie wejściowym AI, więc natychmiastowe odpowiedzi oraz pamięć rozmowy nadal działają. Inne prywatne DM-y i pokoje grupowe nie są ukrywane.
- **Weryfikacja:** `.venv/Scripts/python.exe scripts/run_tests.py --no-playwright` przechodzi: 1717 testów pytest, 390 testów Jest oraz Ruff, Django check i pozostałe kontrole.
- **Spodziewany efekt:** prywatna historia DM z botem nie pojawia się w aktywności ani w jej zakładkach, ale bot nadal odbiera i pamięta tę rozmowę.

## 2026-12-13: Wyszukiwarka aplikacji i tworzenie działań z czatu

- **Zmienione obszary:** `core/search_registry.py`, `core/services/ai_bot.py`, `core/test_ai_bot.py`, plan członka AI i ten log.
- **Co się zmieniło:** bot może wywołać istniejące globalne search providery dla zarejestrowanych kategorii, dostać do 10 wyników i otworzyć obsługiwane szczegóły. Nowe działanie może utworzyć przez standardowy `TaskForm` i serwis wyłącznie na bezpośrednie polecenie w DM albo wzmiankę `@bot`; źródło wiadomości zachowuje dotychczasową idempotencję.
- **Uzasadnienie:** feed zawiera tylko nowe aktywności, a zapisane narzędzie tworzenia zadania wymagało źródła i nie było ograniczone do jawnej prośby na czacie.
- **Granice:** wyszukiwarka używa tego samego `user` i providerów co globalna wyszukiwarka strony; otwieranie treści ponownie sprawdza dostęp. Nieadresowane wiadomości nie mogą wywołać tworzenia zadania, a standardowe walidacje i uprawnienia koordynatora pozostają bez zmian.
- **Weryfikacja:** `.venv/Scripts/python.exe scripts/run_tests.py --no-playwright` przechodzi: 1716 testów pytest, 390 testów Jest oraz Ruff, Django check, tłumaczenia, collectstatic i pozostałe kontrole.
- **Spodziewany efekt:** bot może sam znaleźć i przeczytać istniejące treści aplikacji, a po jednoznacznym poleceniu utworzyć działanie jako zwykły członek.

## 2026-12-13: Krótka pamięć rozmowy bota

- **Zmienione obszary:** `core/services/ai_bot.py`, `core/test_ai_bot.py` i ten log.
- **Co się zmieniło:** przy DM-ach z botem i wiadomościach jawnie go wołających prompt zawiera do ośmiu poprzednich wiadomości z tego samego pokoju. Wiadomości są odtwarzane z istniejącego czatu, chronologicznie; bieżąca wiadomość pozostaje tylko w nowych elementach feedu.
- **Uzasadnienie:** NVIDIA Chat Completions jest bezstanowe, a dotychczas każde wywołanie dostawało wyłącznie bieżący kontekst.
- **Granice:** historia jest ograniczona do maksymalnie pięciu adresowanych pokoi na cykl, respektuje dostęp do prywatnych pokoi, nie obejmuje nieadresowanych wiadomości i nie dodaje osobnej tabeli ani długoterminowej pamięci. Anonimowe wiadomości nie ujawniają autora.
- **Weryfikacja:** `.venv/Scripts/python.exe scripts/run_tests.py --no-playwright` przechodzi: 1712 testów pytest, 390 testów Jest oraz Ruff, Django check, tłumaczenia, collectstatic i pozostałe kontrole.
- **Spodziewany efekt:** bot może nawiązywać do ostatnich wypowiedzi w tym samym DM-ie lub pokoju, także po restarcie procesu, o ile wiadomości nadal są zapisane.

## 2026-12-13: Odczyt bieżących referendów przez bota

- **Zmienione obszary:** `core/services/ai_bot.py`, `core/test_ai_bot.py` i ten log.
- **Co się zmieniło:** dodano tylko do odczytu narzędzie `list_open_referenda`, które pobiera aktualne referenda niezależnie od kursora feedu. Wykorzystuje ten sam status i wymóg podpisu autora co lista referendów dla członka.
- **Uzasadnienie:** feed zawiera tylko niedawne zmiany; istniejące `read_content` potrafi otworzyć jedynie element już obecny w kontekście.
- **Granice:** narzędzie nie głosuje i nie ujawnia sum ani wyborów głosujących. Przed odczytem nadal sprawdzane jest `User.is_active`.
- **Weryfikacja:** `.venv/Scripts/python.exe scripts/run_tests.py --no-playwright` przechodzi: 1710 testów pytest, 390 testów Jest oraz Ruff, Django check, tłumaczenia, collectstatic i pozostałe kontrole.
- **Spodziewany efekt:** przy pytaniu o trwające referendum bot może znaleźć i przeczytać je, nawet jeśli referendum powstało przed ostatnim kursem feedu.

## 2026-12-13: Wskaźnik komunikacji bota z NVIDIA

- **Zmienione obszary:** `core/presence.py`, `core/services/ai_bot.py`, wspólne avatary, lista prywatnych pokoi, obsługa kropek w `chat/static/chat/js/presence.js` i ich tłumaczenia.
- **Co się zmieniło:** wynik ostatniej poprawnej odpowiedzi NVIDIA ustawia zieloną kropkę; błąd lub brak wyniku ustawia czerwoną. Status trafia do współdzielonego cache i jest rozgłaszany przez istniejący kanał obecności.
- **Uzasadnienie:** zwykła aktywność członka nie mówi, czy bot ostatnio komunikował się z API.
- **Granice:** nie zmienia się `last_presence_at` ani statystyki aktywności ludzi. Kropka pokazuje ostatni znany wynik API, nie ciągły test zdrowia; nie dodano migracji ani schedulera.
- **Weryfikacja:** `.venv/Scripts/python.exe scripts/run_tests.py --no-playwright` przechodzi: 1709 testów pytest, 390 testów Jest oraz Ruff, Django check, tłumaczenia, collectstatic i pozostałe kontrole.
- **Spodziewany efekt:** status bota jest widoczny jako zielona/czerwona kropka w miejscach korzystających ze wspólnego avatara i aktualizuje się po odpowiedzi lub błędzie NVIDIA.

## 2026-12-13: Natychmiastowa odpowiedź AI w czacie

- **Zmienione obszary:** `chat/services.py`, `chat/tests/test_services.py`, `core/services/ai_bot.py`, `core/test_ai_bot.py` oraz plan członka AI.
- **Co się zmieniło:** zapisana wiadomość w jednoosobowym DM z botem lub wzmianka `@bot` kolejkuje cykl AI w tle. Kolejne wywołania są scalane, a odpowiedź dopuszcza wyłącznie źródło będące DM-em lub zawierające wzmiankę; wiadomości bota same nie uruchamiają kolejnego cyklu.
- **Uzasadnienie:** rozmowa bezpośrednia nie powinna czekać na kolejny przebieg APScheduler.
- **Granice:** używany jest istniejący cykl i uprawnienia konta bota; harmonogram pozostaje mechanizmem obsługi pozostałych zmian i nadrabiania.
- **Weryfikacja:** 46/46 testów `RoomPermissionRegistryTest` i `core/test_ai_bot.py` przeszło; pełny `scripts/run_tests.py --no-playwright` przechodzi: 1706 testów pytest, 388 testów Jest oraz pozostałe kontrole.
- **Spodziewany efekt:** bot odpowiada zaraz po wysłaniu wiadomości w DM albo po wzmiance, bez blokowania wysyłki wiadomości przez wywołanie NVIDIA.

## 2026-12-13: Logi komunikacji z NVIDIA

- **Zmienione obszary:** `core/services/ai_bot.py`, `core/test_ai_bot.py` oraz ten log.
- **Co się zmieniło:** cykl zapisuje w logu rozpoczęcie żądania, model i liczbę wiadomości/narzędzi, kod HTTP, czas odpowiedzi, rozmiar odpowiedzi oraz bezpieczny typ błędu.
- **Prywatność:** treści promptu i odpowiedzi, argumenty narzędzi, klucz API, nagłówki autoryzacji i pełny URL nie są logowane.
- **Weryfikacja:** 29/29 testów `core/test_ai_bot.py`, Ruff check/format i `git diff --check` przechodzą.
- **Spodziewany efekt:** w konsoli można obserwować komunikację z NVIDIA bez ujawniania danych aplikacji ani poświadczeń.

## 2026-12-13: Częstszy cykl AI w środowisku deweloperskim

- **Zmienione obszary:** `zzz/scheduler.py`, `zzz/tests/test_scheduler.py` oraz plan członka AI.
- **Co się zmieniło:** domyślny interwał wynosi 5 minut przy `DEBUG=True` i 60 minut poza debugowaniem; środowisko testowe z `DEBUG=False` może ustawić `AI_BOT_INTERVAL_MINUTES=5`. Scheduler nadal wymaga jawnego `SCHEDULER_ENABLED=true`.
- **Uzasadnienie:** umożliwić szybsze sprawdzanie zachowania bota w środowisku lokalnym bez zwiększania częstotliwości w produkcji.
- **Granice:** przełącznik schedulera pozostaje wyłączony, dopóki operator go nie włączy; jego włączenie uruchamia również pozostałe zadania harmonogramu.
- **Weryfikacja:** 9 testów `SchedulerStartGuardTest` oraz pełny `scripts/run_tests.py --no-playwright` przechodzą: 1698 testów pytest, 388 testów Jest, Ruff, Django check, tłumaczenia, collectstatic i pozostałe kontrole.
- **Spodziewany efekt:** zmiany konta i treści sprawdzane są w lokalnym trybie debugowania w maksymalnie pięć minut.

## 2026-12-13: Własny profil i pełne zarządzanie działaniami przez AI

- **Zmienione obszary:** `core/services/ai_bot.py`, `core/test_ai_bot.py`, `obywatele/services.py`, `obywatele/views.py`, `tasks/views.py`, `zzz/scheduler.py` oraz plan członka AI.
- **Co się zmieniło:** bot może aktualizować własne dane przez standardowy `ProfileForm` po bezpośrednim oznaczeniu; akcja zachowuje walidację i nie obejmuje cudzych profili, e-maila, hasła ani awatara. Pełne zarządzanie działaniami obejmuje ich usuwanie i rezygnację z koordynacji, zarządzanie zatwierdzonym zespołem, podzadania/hierarchię oraz kategorie. Akcje AI i widoki używają wspólnych reguł zadań.
- **Uzasadnienie:** realizacja wymogu, by bot mógł zachowywać się jak zwykły członek, przy zachowaniu tych samych ograniczeń własności, koordynacji i udziału w zespole. Trigger godzinny ustawiono na minutę 00, zgodnie z planem i testem schedulera.
- **Granice:** profile innych osób, ustawienia konta wymagające poczty/poświadczeń, zasoby i skutki księgowe pozostają wyłączone; plan wylicza je jako jawne ograniczenia.
- **Weryfikacja:** `.venv/Scripts/python.exe scripts/run_tests.py --no-playwright` — wszystkie kontrole przechodzą, 1697 testów pytest i 388 testów Jest. Test schedulera potwierdza uruchomienie o pełnej godzinie.
- **Spodziewany efekt:** bot zarządza własnym profilem i zadaniami w granicach zwykłych reguł, bez osobnych uprawnień ani obejścia formularzy.

## 2026-12-13: Pierwszy cykl godzinowego członka AI

- **Zmienione obszary:** `core/services/ai_bot.py`, `core/models.py` i migracja stanu bota, `core/services/feed.py`, `zzz/settings.py`, `zzz/scheduler.py`, provisioning i retencja w `obywatele`, współdzielone ścieżki ankiet, propozycji głosowań i dokumentów oraz testy.
- **Co się zmieniło:** dodano integrację NVIDIA Chat Completions z ograniczonym kontekstem i narzędziami, trwały kursor oraz rejestr wyników akcji, odczyt feedu i Daily Digest, odpowiedź w dostępnym pokoju, ocenianie/zapraszanie kandydatów, propozycje i anonimowe głosy, ankiety oraz tworzenie/edycję dokumentów. Akcje korzystają ze standardowych formularzy/usług; `is_active` jest sprawdzane przed odczytem, wywołaniem modelu i akcją. Scheduler uruchamia jeden niepokrywający się cykl co godzinę.
- **Uzasadnienie:** bot ma działać jako zwykłe konto, podlegać reputacyjnemu blokowaniu i nie używać poczty ani odrębnej macierzy uprawnień. Zapis receiptu przed akcją zapobiega automatycznemu powtórzeniu niepewnego skutku po awarii; głos i kod weryfikacyjny nie trafiają do receiptu.
- **Zakres:** to pierwszy zestaw narzędzi członka, nie komplet wszystkich możliwych operacji w aplikacji. Pozostałe akcje domenowe wymagają analogicznego, współdzielonego podłączenia; plan oznacza tę część jako niedokończoną.
- **Weryfikacja:** `.venv/Scripts/python.exe scripts/run_tests.py --no-playwright` — wszystkie kontrole, 1682 testy pytest i 388 testów Jest przechodzą. `makemigrations --check --dry-run` nie wykrywa rozjazdu migracji.
- **Spodziewany efekt:** po utworzeniu konta i ustawieniu `AI_BOT_ACCOUNT_ID` oraz `NVIDIA_API_KEY` bot reaguje godzinowo na nowe dostępne treści; wyłączenie konta natychmiast zatrzymuje kolejne odczyty i działania.

## 2026-12-13: Rozszerzenie akcji członka AI

- **Zmienione obszary:** `core/services/ai_bot.py`, `core/test_ai_bot.py`, współdzielone ścieżki `events`, `tasks`, `glosowania`, `ankiety` i `board`, plan członka AI.
- **Co się zmieniło:** dodano wydarzenia CRUD; zadania: tworzenie, edycję, głosowanie, przejęcie koordynacji, zamykanie, ponowne otwieranie i ocenę; podpisy propozycji oraz dodawanie/edycję/usuwanie własnych argumentów; edycję/usuwanie ankiet oraz archiwizację/przywracanie dokumentów. Odczyt treści transakcji korzysta z widocznych członkowi danych feedu. Akcje używają standardowych formularzy i polityk, a `is_active` oraz idempotencja receiptu obowiązują bez zmian.
- **Bezpieczeństwo i zakres:** prywatne pokoje pozostają niedostępne bez uprawnień, argumenty można zmieniać tylko zgodnie z regułą autora, a anonimowy głos i kod weryfikacyjny nie trafiają do receiptu. Przegląd nie rozszerzył autonomicznych narzędzi na zasoby, rozliczenia, profil ani zaawansowane zarządzanie zespołem zadań; plan oznacza te obszary jako niepełną zgodność, zamiast sugerować obsługę wszystkich funkcji aplikacji.
- **Weryfikacja:** `.venv/Scripts/python.exe scripts/run_tests.py --no-playwright` — wszystkie kontrole, 1693 testy pytest i 388 testów Jest przechodzą. Nie wykonywano rzeczywistego żądania do NVIDIA.
- **Spodziewany efekt:** bot potrafi wykonać dodatkowe, typowe czynności członka bez osobnej macierzy uprawnień; formularze i reguły istniejących modułów pozostają źródłem prawdy.

## 2026-12-13: Filtrowany prefetch wiadomości feedu czatu

- **Zmienione obszary:** `chat/feed.py`, test regresji w `core/test_feed.py` i ten log.
- **Co się zmieniło:** `get_feed_items` pobiera wiadomości z zakresu `since` przez filtrowany `Prefetch` zapisany do `feed_messages`; nadawca i profil są pobierani przez `select_related`. Dodano test sprawdzający, że starsza wiadomość nie trafia do wyników, a zapytanie SQL zawiera filtr czasu.
- **Uzasadnienie:** cache miss nie powinien materializować pełnej historii wszystkich niezarchiwizowanych pokoi, skoro feed i tak odrzuca wiadomości starsze od daty granicznej.
- **Zakres zachowania:** nie zmieniono sygnałów unieważniania, klucza ani TTL cache. `get_items_by_ids` nadal obsługuje starsze wiadomości zapisane w zakładkach. Zmieniono tylko odczyt używany do bieżącego feedu.
- **Weryfikacja:** 31/31 testów `core/test_feed.py` i `chat/tests/test_notifications.py`; Ruff check/format, Django check oraz `git diff --check` przechodzą.
- **Spodziewany efekt:** podczas budowania feedu Django ładuje z bazy tylko wiadomości należące do jego zakresu; zachowanie feedu i starszych zakładek pozostaje bez zmian.

## 2026-12-12: Usunięcie martwych szablonów i metadanych kart modułów

- **Zmienione obszary:** `home/services/dashboard.py`, usunięte szablony `home/_language_switcher.html`, `home/includes/confirm_delete_buttons.html`, `home/includes/module_card.html`, `obywatele/map_public.html`, `bookkeeping/_nav.html`, `board/_post_detail_back.html`, tłumaczenie PL i ten log.
- **Co się zmieniło:** usunięto sześć szablonów bez żadnych odwołań w kodzie oraz osierocone `DASHBOARD_MODULES` wraz ze wstrzykiwaniem `dashboard_modules` do kontekstu strony publicznej. Renderowanie kart usunął celowo commit `ff393825` (2026-09), zastępując je edytowalnym dokumentem startowym; przełącznik języka dla anonimów działa inline w `base.html` i pozostaje bez zmian.
- **Uzasadnienie:** martwe pliki sugerowały, że edycja partiala zmienia produkt (np. rozbieżna, dwuopcyjna wersja przełącznika języka), a utrzymywane tłumaczenia `DASHBOARD_MODULES` nie trafiały do żadnego szablonu. Commit `ff393825` celowo zastąpił karty modułów edytowalnym dokumentem startowym; martwy partial usunięto bez zmiany działającego przełącznika języka inline w `base.html`.
- **Weryfikacja:** 544/544 testów pytest dla home, obywatele, board i bookkeeping; Ruff check/format, Django check, `regression_scan.py`, `git diff --check` zielone; `makemessages`/`compilemessages` usunęły osierocone stringi.
- **Spodziewany efekt:** brak zmiany zachowania aplikacji; mniej mylących artefaktów przy kolejnych refaktoringach szablonów i odchudzony plik tłumaczeń.

## 2026-12-12: Fallback geokodowania do poziomu ulicy

- **Zmienione obszary:** `obywatele/map_geocoding.py`, `obywatele/tests/test_views.py`, `docs/SECURITY_EXCEPTIONS.md`, `docs/DEPLOYMENT_INSTRUCTIONS.md` i ten log.
- **Co się zmieniło:** gdy geokoder nie potwierdzi ulicy z numerem domu, aplikacja szuka potwierdzonej samej ulicy w tym mieście przed degradacją do centrum miasta. Wynik ulicy ma osobny klucz cache i jest także używany w trybie cache-only. Numer z innej miejscowości nadal nie jest akceptowany. Dokumentacja prywatności opisuje fallback ulicy oraz — zgodnie z istniejącym zachowaniem — własne adresy zasobów na mapie; dokumentacja wdrożenia uwzględnia dodatkowe pierwsze zapytanie ulicy przy szacowaniu liczby zapytań do geokodera.
- **Uzasadnienie:** dla `Wrocław, Gazowa 1` Nominatim nie zwraca dokładnego numeru we Wrocławiu; zwraca co najwyżej numer 1 w Mirkowie oraz odcinki Gazowej we Wrocławiu. Dotychczasowa hierarchia odrzucała te kandydatury i przechodziła od razu do centrum miasta.
- **Weryfikacja:** nowy test regresji dla dokładnego numeru w innej miejscowości i dopasowania ulicy we właściwym mieście; 17/17 ukierunkowanych testów `MapGeocodingTests` i `CommunityMapViewTests`. `scripts/run_tests.py` wykonał zielono kontrole statyczne, Django, collectstatic, 1662/1662 testów pytest i 388/388 testów Jest, ale przerwał przed Playwright, ponieważ serwer na porcie 8006 przestał odpowiadać; po jego ponownym uruchomieniu `npx playwright test` przeszedł: 50/50 uruchomionych testów, 17 skipped zgodnie z konfiguracją. Na żywym endpoincie potwierdzono marker „Test Partner” pod `(51.0772293, 17.06102)` zamiast w centrum Wrocławia.
- **Spodziewany efekt:** adres bez potwierdzonego numeru trafia na najlepszy dostępny punkt ulicy zamiast do centrum miasta; jeżeli dokładny numer pojawi się później w geokoderze, krótki cache niepowodzenia pozwala zacząć preferować dokładny punkt. `Gazowa 1` nie ma obecnie dokładnego punktu ani w Nominatim, ani w krajowym rejestrze UUG, więc marker znajduje się na ulicy Gazowej, ale nie pozoruje nieistniejącej dokładności numeru.

## 2026-12-12: Edycja zasobu jako osobna strona i odświeżanie mapy po cofnięciu

- **Zmienione obszary:** `bookkeeping/views.py`, nowe szablony `bookkeeping/resource_form.html` i `_resource_form_fields.html`, `resource_list.html`, `_resource_owner_actions.html`, `_resource_manage_card.html`, `obywatele/static/obywatele/js/community-map.js`, testy Django/Jest/Playwright, tłumaczenie PL i ten log.
- **Co się zmieniło:** edycja zasobu nie renderuje już listy z otwartym modalem; canonical i legacy URL-e edycji pokazują zwykłą stronę formularza z przyciskiem „Anuluj” prowadzącym z powrotem do listy. Pola formularza są współdzielone z modalem dodawania zasobu, a linki edycji nie używają już fragmentu `#resource-form`. Mapa społeczności trzyma stan inicjalizacji w pamięci dla konkretnego elementu DOM; przywróconą przez historię HTMX, serializowaną kopię Leaflet czyści i rysuje ponownie, więc ponownie pobiera `/obywatele/mapa/data/`. Dodano też test potwierdzający geokodowanie zasobu z samym miastem.
- **Uzasadnienie:** „Anuluj” w modalu jedynie ukrywało go, więc URL nadal wskazywał edycję i odświeżenie otwierało formularz ponownie. Ponadto cofnięcie przeglądarki przywracało starą kopię mapy z cache HTMX zamiast pobrać świeże dane, przez co nowo zapisany albo zmieniony zasób mógł nie być widoczny mimo poprawnego backendu.
- **Weryfikacja:** pełny `scripts/run_tests.py` z `E2E_BASE_URL=http://localhost:8006` przechodzi: 1661/1661 testów pytest, 388/388 testów Jest oraz 50/50 uruchomionych testów Playwright (17 skipped zgodnie z konfiguracją); dodatkowo 49/49 ukierunkowanych testów `ResourceListingViewTests`, `CommunityMapViewTests` i `MapGeocodingTests`. Ruff check/format, Django check, `makemigrations --check --dry-run`, `makemessages`/`compilemessages`, `npm run build:css`, `check_generated_css.py`, `regression_scan.py`, `ui_guard.py` i `git diff --check` zielone.
- **Spodziewany efekt:** edycja zasobu zachowuje się jak pozostałe strony edycji w bookkeeping, a anulowanie trwale opuszcza formularz. Po powrocie przeglądarki mapa jest ponownie interaktywna i odświeża dane, więc zasób z samym miastem pojawia się jako marker po rozwiązaniu geokodowania.

## 2026-12-12: Priorytet adresu zasobu nad lokalizacją członka

- **Zmienione obszary:** `resources/models.py`, `resources/services.py`, `bookkeeping/templates/bookkeeping/resource_list.html`, nowe partiale `_resource_location.html` i zmiana `_resource_manage_card.html`, testy `resources/tests.py` i `bookkeeping/tests/test_views.py`, `locale/pl/LC_MESSAGES/django.po`, `docs/SECURITY_EXCEPTIONS.md` i ten log.
- **Co się zmieniło:** `Entity.has_address`, `Entity.address_display` i `Entity.own_address_q` traktują adres zasobu (miasto, ulica, numer domu i mieszkania) jako pierwszeństwo przed lokalizacją przypisanego członka. Karty ofert i potrzeb pokazują pełny adres zasobu albo fallback do miasta i województwa członka; ta sama reguła obowiązuje filtry miasta, kraju i województwa. Reguła prywatności w `SECURITY_EXCEPTIONS.md` dopuszcza teraz pełny adres zasobu w katalogu, a mapa pozostaje na poziomie miasta.
- **Uzasadnienie:** użytkownik potwierdził, że pełny adres zasobu ma być widoczny mimo przypisania do członka, a lokalizacja członka pozostaje tylko fallbackiem.
- **Weryfikacja:** 92 testy `bookkeeping/tests/test_views.py` i `resources/tests.py`, po refaktorze 57 testów `resources/tests.py` oraz `ResourceListingViewTests`; Ruff check/format, `manage.py check`, `makemessages`/`compilemessages`, `npm run build:css`, `regression_scan.py`, `ui_guard.py` i `git diff --check`.
- **Spodziewany efekt:** zasób z własnym adresem wyświetla ulicę, numer domu/mieszkania, miasto i kraj; bez adresu zachowuje dotychczasową lokalizację przypisanego członka.

## 2026-12-12: Modal edycji zasobu po nawigacji HTMX

- **Zmienione obszary:** `bookkeeping/static/bookkeeping/js/resource-search.js`, test Jest `resource_search.test.js` i ten log.
- **Co się zmieniło:** inicjalizacja strony zasobów jest idempotentna i uruchamiana także po `wk:page-content-loaded`; podczas trwającej podmiany HTMX (`htmx-swapping`/`htmx-settling`) odkłada otwarcie modala do zakończenia settle. Powtórzona ewaluacja skryptu nie zakłada duplikatów listenerów.
- **Uzasadnienie:** przy nawigacji hx-boost skrypt otwierał modal przed settle; HTMX przywracał atrybut `class` elementu o tym samym `id` i usuwał `tw-show`, więc modal edycji był niewidoczny do ręcznego odświeżenia strony.
- **Weryfikacja:** nowy test regresji Jest, 387/387 testów Jest, `npm run build:css`, `regression_scan.py`, `ui_guard.py` oraz automatyczna weryfikacja Playwright ścieżki hx-boost i pełnego odświeżenia.
- **Spodziewany efekt:** okienko edycji zasobu pojawia się od razu po kliknięciu „Edytuj”, bez konieczności odświeżania strony.

## 2026-12-12: Nagłówek pulpitu — przycisk kafelków zawsze w linii nagłówka

- **Zmienione obszary:** `home/templates/home/home.html`, `tailwind.build.css` (przez `build:css`) i ten log.
- **Co się zmieniło:** przebudowano nagłówek pulpitu — „Pulpit” i przycisk „Dostosuj kafelki” są w jednym flex-rowie (`justify-between`, bez zawijania), tekst powitania jest pod spodem; przycisk ma `tw-shrink-0`, więc nie kurczy się ani nie spada pod tekst na małych ekranach.
- **Uzasadnienie:** na mobile przycisk zawijał się pod powitanie i wyrównywał do lewej, a panel — szerszy niż przycisk i kotwiczony do jego prawej krawędzi — wystawał poza lewą krawędź ekranu, ucinając ikony oczu w wierszach. Po przypięciu przyciska do prawej strony panel rozwijany w dół mieści się w viewport.
- **Weryfikacja:** 14/14 pytest `home/test_dashboard.py`, `build:css`, `check_generated_css.py`, `regression_scan.py` zielone.
- **Spodziewany efekt:** na każdej szerokości ekranu przycisk jest po prawej na wysokości nagłówka „Pulpit”, a panel nie ucina ikon ani nie wystaje poza ekran.

## 2026-12-12: Przycisk „Dostosuj kafelki” przeniesiony do nagłówka pulpitu

- **Zmienione obszary:** `home/templates/home/home.html`, `home/static/home/css/tailwind.css` (+ `tailwind.build.css`), `home/static/home/js/dashboard-tiles.js`, `docs/UI_STANDARDS.html`, testy Jest i ten log.
- **Co się zmieniło:** pasek z przyciskiem „Dostosuj kafelki” przeniesiony znad siatki do nagłówka pulpitu (po prawej, w jednej linii z nagłówkiem „Pulpit”); panel rozwija się zawsze w dół spod przycisku (usunięty wariant `--down` i logika auto-flip), z `max-height` dopasowanym do wolnego miejsca pod przyciskiem.
- **Uzasadnienie:** decyzja produktowa — przycisk ma być na górze przy nagłówku, a menu rozwijane w dół.
- **Weryfikacja:** 14/14 pytest `home/test_dashboard.py`, 7/7 Jest `dashboard-tiles.test.js`, `build:css`, `check_generated_css.py`, `regression_scan.py` zielone.
- **Spodziewany efekt:** przycisk widoczny od razu na górze pulpitu; panel z listą kafelków rozwija się w dół i nie wystaje poza ekran.

## 2026-12-12: Tłumienie clicka po zakończeniu dragu kafelka

- **Zmienione obszary:** `home/static/home/js/sortable-list.js`, nowy test Jest `sortable-list.test.js` i ten log.
- **Co się zmieniło:** `initSortableGrid` po zakończeniu dragu (`onEnd`) tłumi przez ~150 ms pierwsze zdarzenie click w siatce (capture + `preventDefault`/`stopPropagation`).
- **Uzasadnienie:** po przeciągnięciu i upuszczeniu kafelka będącego w całości linkiem (`active-users`, `skills-resources`) przeglądarka wysyłała click trafiający w `<a>` i następowała niechciana nawigacja do strony obywateli/zasobów.
- **Weryfikacja:** 387/387 testów Jest (34 suity; 4 nowe przypadki tłumienia), `regression_scan.py` i `ui_guard.py` zielone.
- **Spodziewany efekt:** upuszczenie przeciąganego kafelka nie nawiguje; zwykłe kliknięcia w kafelki działają jak dotychczas.

## 2026-12-12: Panel kafelków z auto-flip i dopasowaną wysokością

- **Zmienione obszary:** `home/static/home/js/dashboard-tiles.js`, `home/static/home/css/tailwind.css` (+ `tailwind.build.css`), `docs/UI_STANDARDS.html`, testy Jest i ten log.
- **Co się zmieniło:** przy otwieraniu panel wybiera stronę z większą ilością miejsca w viewport (w górę lub w dół — wariant `.tw-dashboard-tiles-panel--down`, zgodnie z filozofią auto-flip dropdownów) i ustawia `max-height` na dostępną przestrzeń w tę stronę (minimum 140 px); nadmiarowa lista przewija się wewnątrz panelu.
- **Uzasadnienie:** przy krótkim pulpicie (dużo ukrytych kafelków) panel otwierany do góry wystawał poza górną krawędź ekranu i górne wiersze były niedostępne.
- **Weryfikacja:** 8/8 testów Jest `dashboard-tiles.test.js` (3 nowe przypadki: dopasowanie do góry, flip w dół, minimum na małym viewport), `build:css`, `check_generated_css.py`, `regression_scan.py`.
- **Spodziewany efekt:** panel nigdy nie wystaje poza ekran — przy mało miejsca nad paskiem otwiera się w dół, a lista przewija się w ramce.

## 2026-12-12: Ukrywanie kafelków pulpitu

- **Zmienione obszary:** `obywatele/models.py` (+ migracja `0064`), `obywatele/management/commands/count_citizens.py`, `home/services/dashboard.py`, `home/views.py` + `home/urls.py`, `home/templates/home/home.html`, `home/static/home/js/dashboard-tiles.js` (nowy), `home/static/home/css/tailwind.css` (+ `tailwind.build.css`), `home/test_dashboard.py`, testy Jest i Playwright (`e2e/dashboard-tiles.spec.js`), `docs/UI_STANDARDS.html`, `docs/UI_DEVELOPMENT_GUIDE.md`, tłumaczenia PL i ten log.
- **Co się zmieniło:** pulpit ma na dole przycisk „Dostosuj kafelki" otwierający panel z listą wszystkich kafelków; kliknięcie w wiersz ukrywa/odkrywa kafelek. Stan zapisywany jest w bazie (`Uzytkownik.dashboard_hidden_tiles` JSON, `null` = nigdy nie dostosowywano) przez JSON POST `/dashboard-tiles/` z whitelistą `DASHBOARD_TILE_IDS`. Ukrycie działa już przy renderze serwera (`tw-d-none` bez migotania), nazwy wierszy są czytane z `.tw-tile-heading` w DOM, a interfejs jest optymistyczny z rollbackiem przy błędzie. Nowi użytkownicy dostają w komendzie `count_citizens` (przy aktywacji `is_active`/`data_przyjecia`) domyślnie ukryte `skills-resources` i `calendar` (`DEFAULT_HIDDEN_DASHBOARD_TILES`); konta sprzed zmiany mają `null` i nic im się nie ukrywa.
- **Uzasadnienie:** nowi członkowie powinni zaczynać od prostszego pulpitu, a ukrywanie ma być per konto (nie per urządzenie jak sortowanie w localStorage).
- **Weryfikacja:** 14 testów pytest `home/test_dashboard.py` (w tym endpoint, kontekst i render z `tw-d-none`), 5 testów Jest `dashboard-tiles.test.js`, spec Playwright ukrywania/odkrywania z przeładowaniem, Ruff, Django check, `makemessages`/`compilemessages`, `build:css`, `regression_scan.py`, `ui_guard.py`, pełny `scripts/run_tests.py`.
- **Spodziewany efekt:** kafelki można ukrywać i przywracać z poziomu pulpitu, preferencja podąża za kontem; nowo aktywowany obywatel nie widzi na starcie kafelków „Umiejętności i zasoby" oraz „Kalendarz", ale może je włączyć.

## 2026-12-12: Wyłączenie akcji DM do samego siebie na profilu obywatela

- **Zmienione obszary:** `obywatele/templates/obywatele/szczegoly.html`, `home/static/home/css/tailwind.css` (+ `tailwind.build.css`) i ten log.
- **Co się zmieniło:** na stronie szczegółów obywatela link „Send a private message" jest renderowany jako nieaktywny `<span>` z `aria-disabled` i podpowiedzią „This is you" (ten sam komunikat co na listach), gdy profil należy do zalogowanego użytkownika. Widok już pomijał wtedy wyszukiwanie pokoju DM (`candidate_user != request.user`), więc `dm_unread_count` pozostaje 0. Dodano stan `.tw-chat-link[aria-disabled="true"]` — szary tekst i obramowanie (`--text-muted`/`--border`, przezroczyste tło) bez podświetlenia hover, żeby nie sugerować kliknięcia; podpowiedź tooltip nadal działa.
- **Uzasadnienie:** użytkownik nie powinien mieć możliwości wysyłania wiadomości do samego siebie; backend (`open_dm`) i tak odrzuca self-DM, ale UI nie powinien oferować tej akcji.
- **Weryfikacja:** `npm run build:css`, `regression_scan.py`, `check_generated_css.py`, `ui_guard.py` — OK; etykiety `Send a private message` i `This is you` już istnieją w tłumaczeniach.
- **Spodziewany efekt:** na własnym profilu zamiast linku do DM widoczny jest nieaktywny element z wyjaśnieniem.

## 2026-12-12: Naprawa linku „Wyślij prywatną wiadomość" gubiącego pokój DM

- **Zmienione obszary:** `obywatele/templates/obywatele/szczegoly.html`, `obywatele/templates/obywatele/_citizens_list_content.html` i ten log.
- **Co się zmieniło:** linkom `chat:open_dm` dodano `hx-boost="false"` (szczegóły obywatela oraz oba warianty listy obywateli).
- **Uzasadnienie:** `<body>` ma `hx-boost="true"`, więc kliknięcie wysyłało AJAX GET na `/chat/dm/<pk>/`. Odpowiedź 302 na `/chat/#room_id=N` była podążana przez XHR, który nie przenosi fragmentu — htmx zapisywał w historii `xhr.responseURL` (`/chat/` bez hasha). SPA czatu startowało z widokiem `default` i auto-joinowało `localStorage.lastUsedRoomID`, czyli ostatni pokój. Pełne przeładowanie strony zachowuje fragment i otwiera właściwy pokój DM.
- **Weryfikacja:** zmiana wyłącznie w szablonach; `hx-boost="false"` na elemencie wyłącza boost (htmx rozwiązuje `hx-boost` przez `closest()`).
- **Spodziewany efekt:** „Wyślij prywatną wiadomość" otwiera pokój z wybraną osobą także po nawigacji hx-boost.

## 2026-12-12: Naprawa osadzonego czatu przy nawigacji hx-boost

- **Zmienione obszary:** `chat/static/chat/js/chat-embedded.js` i ten log.
- **Co się zmieniło:** `chat-embedded.js` rejestrował inicjalizację tylko raz przy ewaluacji modułu. Ponieważ `<body>` podmieniany jest przez `hx-boost` (innerHTML), tag `<script type="module">` wstawiany w nowej treści nie uruchamia ponownie modułu ES (jest w module map), więc osadzony czat na kolejnych stronach zostawał przy „Łączenie…" do F5. Dodano `MutationObserver` na `document.body`: nowe węzły `.tw-embedded-chat` inicjalizowane są od razu (guard `WeakSet` zapobiega podwójnemu init), a usuwane — cleanupem (odpięcie subskrypcji WebSocket i `leave`, gdy `joined`). Cleanup jest idempotentny i wołany też z `beforeunload`; wcześniej przy boost-nawigacji subskrypcje i członkostwo w pokoju wyciekały.
- **Uzasadnienie:** zgłoszony bug — osadzony czat w ankietach/głosowaniach/dokumentach nie łączył się automatycznie po nawigacji wewnątrz aplikacji.
- **Weryfikacja:** `node --check`; 10/10 testów Jest `chat_embedded_lifecycle.test.js` przechodzi.
- **Spodziewany efekt:** osadzony czat łączy się od razu także po przejściu między stronami bez przeładowania; powrót na stronę bez czatu poprawnie opuszcza pokój.

## 2026-12-12: Uproszczenie wskaźnika mówcy do migającej ikonki mikrofonu

- **Zmienione obszary:** `obywatele/static/obywatele/js/citizens_list.js`, `obywatele/templates/obywatele/_citizens_list_content.html`, `home/static/home/css/tailwind.css` (+ `tailwind.build.css`), test Jest VAD, `docs/UI_STANDARDS.html` i ten log.
- **Co się zmieniło:** usunięto eksperymentalny mini-equalizer — markup `.tw-voice-eq` z obu wariantów listy, style `.tw-voice-eq*` i całą analizę widma (`getByteFrequencyData`, `bandEdges`, `vadBandsByPresenceKey`, `--tw-eq-level`). Pozostaje prosty model: ikona mikrofonu pulsuje klasą `.tw-voice-speaking` (przezroczystość 1→0,35 co 0,7 s), gdy uczestnik mówi. Detekcja to nadal sumowanie (OR) szybkiego VAD (RMS z `getByteTimeDomainData` co 100 ms, próg 0,015, zanikanie 300 ms, `fftSize` wróciło do 512) i `ActiveSpeakersChanged` z LiveKit. Usunięto też skalowanie ikony przez `--tw-voice-level` — rozmiar ikony jest stały.
- **Uzasadnienie:** użytkownik uznał equalizer i skalowanie za przerost — chce jedynie mikrofon migający responsywnie do mówienia, z możliwością zmiany koloru, bez zmiany rozmiaru.
- **Weryfikacja:** `node --check`; `npm run build:css`; 19/19 testów Jest `citizens_list.test.js` przechodzi; `regression_scan.py`, `check_generated_css.py`, `ui_guard.py` OK.
- **Spodziewany efekt:** ikona mikrofonu mówcy pulsuje ~100–200 ms po rozpoczęciu mówienia (przez VAD) lub po aktualizacji LiveKit; po cichnięciu gaśnie po ~300 ms. Mniej kodu i niższy koszt CPU niż wersja z equalizerem.

## 2026-12-12: Zakres equalizera mówcy ustawiony na 115–220 Hz

- **Zmienione obszary:** `obywatele/static/obywatele/js/citizens_list.js`, test Jest VAD i ten log.
- **Co się zmieniło:** zamiast stałych krawędzi pasm w binach FFT ([[2,10],[10,24],[24,48],[48,96]] przy fftSize 1024) equalizer mierzy wyłącznie pasmo 115–220 Hz (`voiceActivityBandRangeHz`), podzielone na 4 równe pasma. Krawędzie binów są obliczane z `context.sampleRate` i `analyser.fftSize`, więc działają przy dowolnej częstotliwości próbkowania. `fftSize` analysers zwiększono do 8192 — przy 48 kHz bin ma ~5,9 Hz, więc zakres 115–220 Hz daje ~18 binów (wcześniej ~2 biny, co uniemożliwiałoby sensowny podział na 4 słupki).
- **Uzasadnienie:** użytkownik poprosił o wyskalowanie equalizera do pasma 115–220 Hz.
- **Weryfikacja:** `node --check`; 19/19 testów Jest `citizens_list.test.js` przechodzi (mock AudioContext dostał `sampleRate = 48000`).
- **Spodziewany efekt:** mini-equalizer wizualizuje wyłącznie niski zakres głosu (ok. 115–220 Hz); wyższe składowe nie wpływają już na wysokość słupków. Koszt FFT 8192 co 100 ms na tor pozostaje pomijalny.

## 2026-12-12: Zwiększona czułość licznika utraconych pakietów audio

- **Zmienione obszary:** `obywatele/static/obywatele/js/citizens_list.js` i ten log.
- **Co się zmieniło:** próbkowanie `getRTCStatsReport` dla strat pakietów przyspieszono z 2000 ms do 1000 ms (`audioStatsIntervalMs`), a okno agregacji procentu strat skrócono z 10000 ms do 5000 ms (`audioStatsWindowMs`). Sama matematyka (delta `packetsLost`/`packetsReceived` → `lost/(lost+received)`) pozostaje ta sama — liczba strat jest dokładna, ale strata z ostatnich sekund mocniej wpływa na wynik i szybciej z niego zanika.
- **Uzasadnienie:** użytkownik poprosił o zwiększenie czułości licznika utraconych pakietów — krótsze okno i częstsze próbki sprawiają, że wskaźnik reaguje na zdarzenia strat wyraźnie szybciej.
- **Weryfikacja:** `node --check`; 19/19 testów Jest `citizens_list.test.js` przechodzi (w tym test jakości downlinku i wyświetlania `5.0%` strat).
- **Spodziewany efekt:** procent strat pakietów przy torze audio odświeża się co sekundę i „zapamiętuje" tylko 5 s — krótkie epizody strat dają wyższy, szybciej widoczny wynik, a po ustąpieniu problemu wskaźnik wraca do normy w ~5 s. Koszt to 2× więcej wywołań `getRTCStatsReport` na tor audio — przy kilku rozmówcach pomijalny.
- **Uwaga:** krótsze okno trochę zwiększa wariancję procentu przy bardzo małym ruchu pakietów; jeśli wskaźnik będzie zbyt nerwowy, `audioStatsWindowMs` można podnieść np. do 7000.

## 2026-12-12: Korekty wizualne wskaźników głosowych

- **Zmienione obszary:** `home/static/home/css/tailwind.css` (+ `tailwind.build.css`), `obywatele/static/obywatele/js/citizens_list.js`, `obywatele/templates/obywatele/_citizens_list_content.html`, test Jest VAD i ten log.
- **Co się zmieniło:** belki eq startują od zera — `--tw-eq-level` jest resetowane do `0` gdy equalizer jest nieaktywny i przez pierwszy cykl po aktywacji (potem wartości z widma wchodzą z `transition`), a wysokość to `level × 18px` (wcześniej `2px + level × 12px`). Equalizer powiększony do 18 px wysokości i 4 px szerokości słupka. Belki zasięgu `.tw-voice-bar` i liczby strat pakietów (`.tw-voice-loss`, nowa klasa na `<span data-voice-quality-loss>` w obu wariantach listy) mają kolor `var(--badge-info-color)` — niebieski we obu motywach, niezależnie od dynamicznej klasy koloru markera.
- **Uzasadnienie:** użytkownik zgłosił, że belki eq na starcie wyglądały na „schodzące" zamiast wyrastać od zera, że eq jest mniejszy od belek zasięgu, i że belki zasięgu oraz liczby strat mają być niebieskie.
- **Weryfikacja:** `node --check`; `npm run build:css`; 19/19 testów Jest (test VAD asertuje start od `0` i potem `0.89`); `regression_scan.py`, `check_generated_css.py`, `ui_guard.py` OK.
- **Spodziewany efekt:** eq wyrasta od zera razem z głosem mówcy, jest wyraźniejszy od belek zasięgu, a wskaźnik jakości połączenia ma spójny niebieski kolor.

## 2026-12-12: Mini-equalizer mówcy w rozmowie audio

- **Zmienione obszary:** `obywatele/static/obywatele/js/citizens_list.js`, `obywatele/templates/obywatele/_citizens_list_content.html`, `home/static/home/css/tailwind.css` (+ `tailwind.build.css`), test Jest VAD, `docs/UI_STANDARDS.html` i ten log.
- **Co się zmieniło:** `AnalyserNode` ma teraz `fftSize = 1024` i przy każdym cyklu 100 ms pobiera też `getByteFrequencyData` (512 binów). Cztery pasma (bin 2–10, 10–24, 24–48, 48–96, czyli ok. 90 Hz–4,5 kHz przy 48 kHz) są uśredniane i pierwiastkowane do 0–1, a wynik trafia do `vadBandsByPresenceKey`. Znacznik mikrofonu dostał w obu wariantach listy (wiersz i siatka) element `.tw-voice-eq` z czterema `.tw-voice-eq-bar`; klasa `.tw-voice-eq-on` (ustawiana, gdy mówca ma dane widma i jest aktywny) ukrywa ikonki mikrofonu i pokazuje equalizer, którego wysokości steruje `--tw-eq-level` (2–14 px, `transition: height 0.12s`). Detekcja mówienia, `--tw-voice-level` i fallback LiveKit bez widma pozostają bez zmian.
- **Uzasadnienie:** użytkownik poprosił o wizualizację „jak equalizer" odzwierciedlającą faktyczny dźwięk nadawcy bez obciążania CPU.
- **Weryfikacja:** `node --check`; `npm run build:css`; 19/19 testów Jest (test VAD asertuje `tw-voice-eq-on` i `--tw-eq-level = 0.89`); `regression_scan.py`, `check_generated_css.py`, `ui_guard.py` OK (po przejściu z inline `height` na CSS variables).
- **Spodziewany efekt:** podczas mówienia ikona mikrofonu zamienia się w mini-equalizer tańczący z widmem głosu uczestnika; po zakończeniu mówienia wraca ikonka. Koszt to jedno dodatkowe `getByteFrequencyData` na tor co 100 ms — pomijalne przy kilku rozmówcach.

## 2026-12-12: Intensywność migania mikrofonu zależna od głośności mówcy

- **Zmienione obszary:** `obywatele/static/obywatele/js/citizens_list.js`, `home/static/home/css/tailwind.css` (+ `tailwind.build.css`), test Jest VAD, `docs/UI_STANDARDS.html` i ten log.
- **Co się zmieniło:** przy każdym cyklu VAD (100 ms) liczony poziom RMS jest normalizowany do 0–1 (`voiceActivityLevelFullScale = 0.12`) i wygładzany (atak natychmiastowy, zanikanie ×0,6 na cykl). Wartość trafia do CSS custom property `--tw-voice-level` na znaczniku `[data-voice-microphone-key]`; klasa `.tw-voice-speaking` skaluje ikonę `scale(0.85 + 0.35 × level)` z `transition: transform 0.12s`. Pulsowanie opacity (0,7 s) pozostaje jako baza — dla mówców wykrytych tylko przez LiveKit (bez danych VAD) skala stoi na domyślnym 0,5.
- **Uzasadnienie:** użytkownik poprosił, by miganie mikrofonu odzwierciedlało faktyczny dźwięk nadawcy, a nie tylko binarny stan mówienia.
- **Weryfikacja:** `node --check`; `npm run build:css`; 19/19 testów Jest (test VAD asertuje `--tw-voice-level = 1.00` przy pełnym sygnale); `regression_scan.py`, `check_generated_css.py`, `ui_guard.py` OK.
- **Spodziewany efekt:** ikona mikrofonu mówcy „oddycha" proporcjonalnie do głośności — cichsze fragmenty mowy dają mniejsze drganie, głośniejsze większe.

## 2026-12-12: API LiveKit po nazwie serwisu w docker-compose

- **Zmienione obszary:** `docker-compose.yml` i ten log.
- **Co się zmieniło:** serwis `web` dostaje `environment: LIVEKIT_API_URL=http://livekit:7880`, które nadpisuje wartość z `.env` wyłącznie w sieci compose. `LIVEKIT_URL` pozostaje `ws://localhost:7880`, bo z tego adresu korzysta przeglądarka na hoście, nie kontener.
- **Uzasadnienie:** przy uruchomieniu aplikacji przez `docker compose up web` wywołania API na `localhost:7880` trafiałyby do samego kontenera `web` zamiast do serwisu `livekit`; LiveKit Cloud nie jest już używany, więc twardy override nie psuje żadnego fallbacku.
- **Weryfikacja:** `docker compose config` poprawny.
- **Spodziewany efekt:** rozmowa audio działa zarówno przy Django uruchamianym na hoście (`.venv`, `localhost:7880`), jak i w pełni w docker-compose.

## 2026-12-12: Szybsza i czulsza detekcja mówienia w rozmowie audio

- **Zmienione obszary:** `obywatele/static/obywatele/js/citizens_list.js`, `home/static/home/css/tailwind.css` (+ przebudowany `tailwind.build.css`), testy Jest kontrolera audio, `docs/UI_STANDARDS.html` i ten log.
- **Co się zmieniło:** oprócz `ActiveSpeakersChanged` z LiveKit (aktualizacje co ~1 s, po stronie serwera) klient mierzy poziom audio zdalnych i lokalnego toru przez Web Audio API: `AudioContext` + `AnalyserNode` (fftSize 512) na `track.mediaStream`, próbkowanie RMS co 100 ms z progiem 0,015 i zanikiem 300 ms. Wynik VAD jest sumowany (OR) z kluczami mówców LiveKit w `activeSpeakerPresenceKeys`. Pulsowanie ikony mikrofonu dostało dedykowaną klasę `.tw-voice-speaking` (cykl 0,7 s zamiast domyślnego `tw-animate-pulse` ~2 s). Pełne sprzątanie (disconnect źródeł, zamknięcie `AudioContext`, wyczyszczenie timerów) odbywa się w `resetVoiceActivity` przy leave/disconnect/blędzie połączenia. Gdy `AudioContext`/`MediaStream` są niedostępne (np. jsdom), VAD po prostu nie działa, a ścieżka LiveKit pozostaje bez zmian.
- **Uzasadnienie:** użytkownik poprosił o zwiększenie czułości, szybsze pulsowanie i mniejsze opóźnienie, o ile nie obciąża to CPU — analyser per tor audio i odczyt 512 sampli co 100 ms to koszt rzędu ułamka procenta rdzenia przy kilku uczestnikach.
- **Weryfikacja:** `node --check`; `npm run build:css`; `npx jest obywatele/...citizens_list.test.js` — 19 testów przechodzi, w tym nowy test VAD (symulowany głośny/cichy sygnał analysta) i test pulsowania przez `ActiveSpeakersChanged`; `regression_scan.py`, `check_generated_css.py` i `ui_guard.py` OK.
- **Spodziewany efekt:** ikona mikrofonu reaguje na początek mówienia w ~100–200 ms zamiast czekać na aktualizację serwera LiveKit; cichsza mowa (próg RMS 0,015) też zapala wskaźnik; pulsowanie jest ok. 3× szybsze. Timer bezczynności sesji jest podtrzymywany także przez wykrytą lokalnie aktywność głosową.

## 2026-12-12: Przełączniki przechwytywania audio konfigurowalne przez `.env`

- **Zmienione obszary:** `zzz/settings.py`, `obywatele/views.py`, `obywatele/static/obywatele/js/citizens_list.js`, testy Jest, `.env`, `.env.example`, `docs/AUDIO.md` i ten log.
- **Co się zmieniło:** opcje mikrofonu (`echoCancellation`, `noiseSuppression`, `voiceIsolation`, `autoGainControl` oraz flagi Chrome `goog*`) nie są już zaszyte na sztywno w kliencie. `settings.CITIZENS_AUDIO_CAPTURE_OPTIONS` buduje słownik ze zmiennych `CITIZENS_AUDIO_*` (każda domyślnie `True`), endpoint tokena dokłada go do odpowiedzi jako `capture_options`, a `citizens_list.js` scala go z lokalnymi wartościami domyślnymi przy tworzeniu `sdk.Room` (wpisy niebędące booleanami są ignorowane). Do zestawu dodano `autoGainControl` (domyślnie włączone, zgodnie z domyślnym zachowaniem przeglądarek) — podgłaśnia cichy głos, co powinno pomóc na zgłoszoną cichą rozmowę.
- **Uzasadnienie:** użytkownik chciał móc ręcznie eksperymentować z ustawieniami przechwytywania dźwięku (zbyt cichy dźwięk) bez zmian w kodzie.
- **Weryfikacja:** `node --check` obu plików; `npx jest obywatele/...` — 18 testów przechodzi (test asertuje scalanie `capture_options` z tokena); `pytest obywatele/tests/test_views.py::CitizenAudioTokenViewTest` — 27 testów przechodzi; Django ładuje `CITIZENS_AUDIO_CAPTURE_OPTIONS` z wartościami z `.env`.
- **Spodziewany efekt:** zmiana flagi w `.env` + restart serwera zmienia opcje capture dla nowych połączeń z pokojem audio.

## 2026-12-12: Migający mikrofon mówcy w rozmowie audio

- **Zmienione obszary:** `obywatele/static/obywatele/js/citizens_list.js`, testy Jest kontrolera audio i ten log.
- **Co się zmieniło:** zdarzenie LiveKit `ActiveSpeakersChanged` zapisuje teraz klucze obecności aktywnych mówców w `activeSpeakerPresenceKeys` (wcześniej brano z niego tylko boolowski `voiceActivity` do licznika bezczynności). Znacznik `[data-voice-microphone-key]` danej osoby dostaje klasę `tw-animate-pulse` (miganie), gdy jej `identity` w pokoju wskazuje na ten klucz obecności; `updatePresence` utrzymuje klasę spójnie przy odświeżaniu znaczników, a zestaw kluczy jest czyszczony przy wyjściu/rozłączeniu pokoju.
- **Uzasadnienie:** użytkownik poprosił o mikrofon migający jak podczas mówienia — ikona mikrofonu przy obywatelu wizualnie sygnalizuje, kto właśnie mówi.
- **Weryfikacja:** `npx jest obywatele/static/obywatele/js/__tests__/citizens_list.test.js` — 18 testów przechodzi, w tym nowy test pulsowania ikony mówcy.
- **Spodziewany efekt:** ikona mikrofonu osoby aktywnie mówiącej w pokoju audio pulsuje; po zakończeniu mówienia lub rozłączeniu pulsowanie ustaje.

## 2026-12-12: Lokalny serwer LiveKit w Dockerze dla środowiska dev

- **Zmienione obszary:** `docker-compose.yml`, nowy `livekit.yaml`, `.env.example`, `docs/AUDIO.md` i ten log.
- **Co się zmieniło:** dodano serwis `livekit` (`livekit/livekit-server:v1.13.11`, pin na stabilną wersję — `v1.14.0` dopiero co wyszło i deklaruje zmiany mogące łamać tokeny) z konfiguracją `livekit.yaml`: porty 7880 (HTTP/WS), 7881 (TCP), 7882 (UDP mux), klucze dev `devkey` / `wikikracja-local-dev-secret-not-for-production`. `rtc.node_ip: 127.0.0.1` sprawia, że przeglądarka na hoście Docker Desktop osiąga opublikowane porty (IP kontenera nie jest routowalne z Windows/macOS).
- **Uzasadnienie:** LiveKit Cloud odrzucał połączenia (HTTP 429 na `/validate`, `NS_ERROR_WEBSOCKET_CONNECTION_REFUSED` na WS); lokalny serwer usuwa zależność od chmury i ułatwia testy audio na dwóch kontach.
- **Weryfikacja:** `docker compose config` poprawny; `docker compose up -d livekit` — serwer startuje czysto (HTTP 200 na :7880, brak błędów konfiguracji po wydłużeniu sekreta do ≥32 znaków).
- **Spodziewany efekt:** po ustawieniu w `.env` `LIVEKIT_URL=ws://localhost:7880`, `LIVEKIT_API_URL=http://localhost:7880`, `LIVEKIT_API_KEY=devkey`, `LIVEKIT_API_SECRET=wikikracja-local-dev-secret-not-for-production` (wymaga `DEBUG=True`) rozmowa audio działa przez lokalny server. Instrukcja opisana w `docs/AUDIO.md`.

## 2026-12-12: Naprawa odblokowania mikrofonu po dołączeniu do pokoju

- **Zmienione obszary:** `obywatele/static/obywatele/js/citizens_list.js`, test Jest kontrolera audio i ten log.
- **Co się zmieniło:** w `applyMutedPreference` błąd `setMicrophoneEnabled` jest logowany przez `console.warn` zamiast być połykany po cichu, a przywracany jest `requestedMuted` do poprzedniego, realnego stanu mikrofonu. Wcześniej nieudana próba włączenia mikrofonu zostawiała `requestedMuted = false` mimo wyciszonego toru, przez co kolejne kliknięcie liczyło `nextMuted = true` i mikrofonu nie dało się włączyć. Podobne logowanie dodano przy początkowym `setMicrophoneEnabled` w `connect()` i w ścieżce mikrofonu bez dołączonego pokoju.
- **Odporność na zawieszone operacje audio:** dodano `withTimeout` (30 s) owijający wszystkie długotrwałe `await` w ścieżkach audio — `getUserMedia` przez `setMicrophoneEnabled`, `room.connect`, pobieranie tokena, `loadLiveKitSdk` oraz żądania preferencji i readiness. Firefox potrafi sprawić, że `getUserMedia` nie rozstrzyga się wcale (np. przy zignorowanym prompcie o zgodę), co wcześniej zostawiało przyciski trwale zablokowane, także po odświeżeniu strony. Do `setMicrophoneEnabled` dołączono też „watcher": jeśli operacja rozstrzygnie się po timeout, stan toru jest wyrównywany do aktualnej preferencji, żeby mikrofon nie pozostał cicho włączony przy wyświetlanym wyciszeniu.
- **Uzasadnienie:** po rozdzieleniu głośnika i mikrofonu użytkownik nie mógł włączyć mikrofonu w dołączonym pokoju; cichy `catch` maskował przyczynę i desynchronizował stan przełącznika, a wisząca obietnica blokowała przyciski na stałe.
- **Weryfikacja:** `node --check` i 17 testów Jest `citizens_list.test.js` przechodzi (zwiększono flush mikroprocesów w teście przełączania mikrofonu z powodu dodatkowej warstwy `withTimeout`).
- **Spodziewany efekt:** każdy klik mikrofonu ponawia próbę włączenia po niepowodzeniu; faktyczny błąd (np. odmowa dostępu do mikrofonu, brak urządzenia, timeout) jest widoczny w konsoli przeglądarki, a przyciski odzyskują aktywność po maksymalnie 30 s.

## 2026-12-12: Rozdzielenie włączania głośnika i mikrofonu w rozmowie audio

- **Zmienione obszary:** `obywatele/static/obywatele/js/citizens_list.js`, testy Jest kontrolera audio, `docs/AUDIO.md` i ten log.
- **Co się zmieniło:** świeże dołączenie do pokoju (przycisk głośnika) przestało wymuszać `muted: false` — sesja startuje z wyciszonym mikrofonem i preferencja `muted: true` jest zapisywana razem z `joined: true`. Kliknięcie przycisku mikrofonu bez dołączonego pokoju dołącza do rozmowy, a następnie od razu odcisza mikrofon (dwa żądania: `joined` potem `muted: false`). „Opuść rozmowę na wszystkich urządzeniach” dodatkowo resetuje preferencję mikrofonu na wyciszoną przed żądaniem leave, więc wyłączenie głośnika wyłącza też mikrofon globalnie. Odtworzenie zapisanej sesji po przeładowaniu nadal zachowuje bieżący stan mikrofonu.
- **Uzasadnienie:** użytkownik poprosił o niezależne sterowanie głośnikiem (nasłuch) i mikrofonem — dołączenie nie może samo włączać mikrofonu, a wyłączenie ma go wyłączać.
- **Weryfikacja:** `node --check` dla kontrolera i testu; 17 testów Jest `citizens_list.test.js` przechodzi. Zaktualizowano mocki tokena LiveKit (`muted: true`), bo `connect()` odczytuje preferencję mikrofonu z odpowiedzi tokena — po nowym `muted: true` z joinu serwer zwraca wyciszony stan.
- **Spodziewany efekt:** „Dołącz do rozmowy" daje tylko nasłuchiwanie; mikrofon włącza się wyłącznie świadomym kliknięciem jego przycisku, a opuszczenie rozmowy wyłącza mikrofon na wszystkich urządzeniach.

## 2026-12-12: Wymuszenie flag audio LiveKit (echo cancellation, izolacja głosu)

- **Zmienione obszary:** `obywatele/static/obywatele/js/citizens_list.js`, test Jest kontrolera audio, `docs/AUDIO.md` i ten log.
- **Co się zmieniło:** przy tworzeniu `sdk.Room` ustawiono `audioCaptureDefaults` z jawnymi flagami przechwytywania: `echoCancellation`, `noiseSuppression`, `voiceIsolation` oraz flagi Chrome `googEchoCancellation`, `googNoiseSuppression`, `googHighpassFilter`, `googNoiseSuppression2` i `googDAEchoCancellation` — wszystkie `true`. Domyślne opcje LiveKit stosują się do każdego `setMicrophoneEnabled` w bieżącej sesji, w tym po reconnect.
- **Uzasadnienie:** użytkownik poprosił o jawne włączenie echo cancellation i powiązanych przełączników; wcześniej flags nie były ustawiane w kodzie (działały tylko przeglądarkowe defaulty).
- **Weryfikacja:** `node --check` dla kontrolera i testu; 17 testów Jest `citizens_list.test.js` przechodzi, w tym nowy asert na dokładną zawartość `audioCaptureDefaults`.
- **Spodziewany efekt:** mikrofon jest proszony o pełne przetwarzanie audio (usuwanie echa, tłumienie szumów, izolacja głosu, high-pass) na wszystkich obsługujących je przeglądarkach; nieznane klucze są ignorowane.
- **Ograniczenie:** flagi to prośby do przeglądarki — realny efekt zależy od OS/hardware; EC działa po stronie nadawcy i nie eliminuje echa przy bardzo głośnych głośnikach.

## 2026-12-12: Usunięcie osadzonego czatu ze szczegółów obywatela

- **Zmienione obszary:** szablon `obywatele/szczegoly.html`, widok szczegółów w `obywatele/views.py`, testy `CitizenListViewTest` i ten log.
- **Co się zmieniło:** z profilu obywatela usunięto osadzony czat DM. Samo wyświetlenie profilu nie tworzy już ani nie reaktywuje pokoju prywatnego; jeżeli pokój istnieje, służy wyłącznie do policzenia nieprzeczytanych wiadomości przy linku „Send a private message”. Ten link został nieznacznie powiększony istniejącymi klasami utility (`tw-text-sm`, `tw-px-2`, `tw-py-1`) bez zmiany wspólnego komponentu `.tw-chat-link` używanego w innych modułach.
- **Uzasadnienie:** profil ma prezentować informacje o osobie, a rozmowa prywatna ma rozpoczynać się dopiero po świadomym kliknięciu akcji. Powiększenie linku poprawia widoczność tej akcji bez powielania styli czatu.
- **Weryfikacja:** 159 testów `obywatele/tests/test_views.py` przechodzi, w tym nowy test braku osadzonego czatu, powiększonego linku, zachowania licznika i braku tworzenia pokoju przy samym podglądzie. Przechodzą też `npm run build:css`, `regression_scan.py`, `ui_guard.py`, `check_generated_css.py`, Django check, Ruff check/format oraz `git diff --check`.
- **Spodziewany efekt:** `/obywatele/<pk>/` nie renderuje osadzonego czatu, a przycisk prywatnej wiadomości jest czytelniejszy. Kliknięcie nadal otwiera lub reaktywuje właściwy pokój przez istniejący endpoint `chat:open_dm`.

## 2026-12-12: Kolejność znaczników reputacji i poparcia na liście obywateli

- **Zmienione obszary:** widok listy w `obywatele/templates/obywatele/_citizens_list_content.html` oraz ten log.
- **Co się zmieniło:** wykrzyknik ostrzegający o niskich punktach reputacji jest renderowany przed znacznikiem osobistego poparcia danej osoby.
- **Uzasadnienie:** ostrzeżenie o reputacji ma być pierwszym, bardziej widocznym sygnałem w poziomym zestawieniu znaczników.
- **Weryfikacja:** zmiana wyłącznie szablonowa w istniejących blokach warunkowych; uruchomiono ukierunkowany test listy obywateli.
- **Spodziewany efekt:** na liście `/obywatele/` wykrzyknik niskiej reputacji pojawia się z lewej strony znacznika poparcia, zamiast za nim.

## 2026-12-12: Dokumentacja przełączników audio LiveKit

- **Zmienione obszary:** nowy dokument `docs/AUDIO.md`, lista dokumentów w `README.md` i ten log.
- **Co się zmieniło:** dodano referencyjny opis przełączników przechwytywania dźwięku WebRTC (`echoCancellation`, `noiseSuppression`, `autoGainControl`, flagi `goog*`, `voiceIsolation`, `sampleRate`, `channelCount`, `deviceId`, `groupId`), ich działania i praktycznych ograniczeń (domyślne wartości, zależność od OS/hardware, echo cancellation tylko po stronie nadawcy, brak serwerowego EC w self-hosted LiveKit).
- **Uzasadnienie:** pytanie użytkownika o echo cancellation pokazało, że wiedza o opcjach audio nie była nigdzie udokumentowana.
- **Weryfikacja:** zmiana wyłącznie dokumentacyjna; brak weryfikacji kodu.
- **Spodziewany efekt:** deweloperzy mają jedno miejsce z opisem flag audio i sposobem ich ustawiania przez `livekit-client`.

## 2026-12-12: Usunięcie kafelka i funkcji zakładek aktywności ze szczegółów obywatela

- **Zmienione obszary:** szablon `obywatele/szczegoly.html`, trasy i widoki `obywatele`, szablony zakładek, agregacje aktywności w `obywatele/services.py`, `tasks/activity.py`, `chat/services.py` i usuniętym `glosowania/activity.py`, wspólny `home/static/home/js/app.js`, style Tailwind oraz ich wygenerowany build, polskie tłumaczenia, test `CitizenListViewTest` i ten log.
- **Co się zmieniło:** ze szczegółów obywatela (`/obywatele/<pk>/`) usunięto kartę „Activity” z zakładkami „Activities”, „Chats”, „Activity” i „Founded”; osadzony czat pozostaje bez zmian. Usunięto również same endpointy `<pk>/(zadania|czaty|aktywnosc|zalozono)/`, ich widoki, szablony oraz nieużywane już funkcje zbierające działania, czaty i założone elementy użytkownika. Z kodu frontendu zniknął martwy mechanizm leniwego ładowania zakładek oraz powiązane wyłącznie z nim klasy CSS.
- **Uzasadnienie:** użytkownik najpierw poprosił o usunięcie kafelka, a następnie potwierdził usunięcie osieroconych endpointów i pozostałości, aby nie utrzymywać martwej, dostępnej bezpośrednio funkcji.
- **Weryfikacja:** 158 testów `obywatele/tests/test_views.py` przechodzi, w tym test braku kafelka i odpowiedzi 404 dla dawnych adresów; 373 testy Jest przechodzą. `scripts/run_tests.py --no-pytest --no-jest --no-playwright` zalicza Ruff, formatowanie, regression scan, UI guard, kontrolę świeżości Tailwind, Django check, kompilację tłumaczeń i collectstatic; `makemessages` oraz `npm run build:css` również przechodzą.
- **Spodziewany efekt:** szczegóły obywatela nie renderują kafelka aktywności, a dawne adresy zakładek nie są już obsługiwane.

## 2026-12-12 — Wyostrzenie i kotwica wzorca „nieoceniona osoba"

- Na prośbę użytkownika animacja `tw-vote-hint` zwolniona dwukrotnie (5,2 s) i złagodzona o połowę (przezroczystość do 0,87, ramka w 50% akcentu, poświata 7px/2px).
- Sekcja „Jaki jest twój stosunek do tej osoby?" w `szczegoly.html` dostała kotwicę `id="section-stosunek"`; linki znaku zapytania na listach obywateli i poczekalni prowadzą teraz do niej (`#section-stosunek`), więc na małych ekranach strona płynnie przewija się do formularza oceny. Sekcja ma klasę `tw-scroll-anchor` (scroll-margin-top = wysokość topbaru + 0,75rem), żeby sticky topbar nie zasłaniał nagłówka po przewinięciu.

## 2026-12-12: Guziki oceny bez fałszywego podświetlenia neutralności

- **Zmienione obszary:** widok `obywatele_szczegoly` w `obywatele/views.py`, szablon `obywatele/szczegoly.html`, komponent `.tw-vote-hint` w `home/static/home/css/tailwind.css`, testy `CandidateDetailVoteHighlightTest` w `obywatele/tests/test_poczekalnia.py`, sekcja 19 w `docs/UI_STANDARDS.html` oraz ten log.
- **Co się zmieniło:** kontekst `rate` rozróżnia teraz stan `'unrated'` (brak rekordu `Rate`) od `'neutral'` (jawne `rate=0`). Gdy użytkownik nic nie kliknął, żaden z trzech guzików oceny nie jest podświetlony jako `tw-btn-primary`, a wszystkie mają `tw-vote-hint` — subtelną, powolną animację przezroczystości (do 0,75), ramki w kolorze akcentu i poświaty wokół guzika (2,6 s, wyłączaną przy `prefers-reduced-motion`) sugerującą konieczność głosu. Po kliknięciu animacja znika i podświetlony zostaje wybrany guzik, w tym „Indifferent” dla jawnego neutralnego.
- **Uzasadnienie:** dotychczas brak głosu wyglądał jak świadome „Indifferent”, co myliło użytkownika i nie zachęcało do oceny.
- **Weryfikacja:** 10 testów pytest `test_poczekalnia.py` przechodzi (3 nowe testy zachowania podświetlenia/animacji); `npm run build:css`, `regression_scan.py`, `ui_guard.py`, `check_generated_css.py` i Ruff przechodzą.
- **Spodziewany efekt:** w szczegółach nieocenionej osoby widać trzy delikatnie pulsujące guziki bez podświetlenia; po oddaniu głosu podświetlenie pokazuje faktyczny wybór.

## 2026-12-12: Przywrócenie automatycznego nadawania reputacji przez nowego obywatela

- **Zmienione obszary:** te same pliki co we wcześniejszym wpisie o usunięciu (`count_citizens.py`, docstringi w `obywatele/views.py`, testy `test_reputation.py`, dokumenty onboardingowe) oraz ten log.
- **Co się zmieniło:** wycofano usunięcie `grant_automatic_reputation` — mechanizm działa jak wcześniej: przy akceptacji nowego obywatela, dopóki populacja nie przekracza 2 × `acceptance`, nowa osoba automatycznie nadaje `Rate(rate=1)` wszystkim istniejącym aktywnym członkom (poza sobą). Negatywny test zastąpiono dwoma pozytywnymi: `test_activation_grants_automatic_ratings_to_existing_citizens_in_small_groups` oraz `test_automatic_reputation_is_disabled_above_twice_acceptance`.
- **Uzasadnienie:** mechanizm jest potrzebny do bootstrapu małych grup — przy rosnącym progu `required_reputation` pierwsi członkowie bez głosów spadliby poniżej progu i zostaliby zablokowani.
- **Weryfikacja:** 12 testów pytest `test_reputation.py` przechodzi; Ruff przechodzi.
- **Spodziewany efekt:** jak przed zmianą — nowi obywatele w małych grupach automatycznie wzmacniają reputację istniejących członków.

## 2026-12-12: Usunięcie automatycznego nadawania reputacji przez nowego obywatela

- **Zmienione obszary:** `obywatele/management/commands/count_citizens.py` (aktywacja obywateli), docstringi `required_reputation` i `obywatele_szczegoly` w `obywatele/views.py`, testy `obywatele/tests/test_reputation.py`, dokumenty `docs/ONBOARDING_PROCESS.md` i `docs/ongoing/ZMIENNA_AKTYWNOŚCI_OBYWATELI.md` oraz ten log.
- **Co się zmieniło:** usunięto metodę `grant_automatic_reputation` wraz z wywołaniem w `activate_eligible_users`. Nowy obywatel nie tworzy już automatycznie rekordów `Rate(rate=1)` wobec wszystkich aktywnych członków przy akceptacji; reputacja istniejących osób pochodzi wyłącznie z ich jawnych głosów. Usunięto też nieużywany import `population`.
- **Uzasadnienie:** nowa osoba nie powinna automatycznie oznaczać starych członków jako „Akceptuję” — takie oznaczenie musi być świadomą decyzją członka.
- **Weryfikacja:** 11 testów pytest `test_reputation.py` przechodzi; dodany test `test_activation_does_not_grant_ratings_to_existing_citizens` zabezpiecza przed powrotem mechanizmu; Ruff i `regression_scan.py` przechodzą.
- **Spodziewany efekt:** przy akceptacji nowego członka nie powstają żadne automatyczne oceny; w małych grupach pierwsi członkowie muszą ręcznie akceptować siebie nawzajem, aby utrzymać reputację powyżej rosnącego progu `required_reputation`.

## 2026-12-12: Pulsujący znacznik „?” dla nieocenionych osób

- **Zmienione obszary:** widok listy obywateli i poczekalni w `obywatele/views.py`, szablony `_citizens_list_content.html` i `poczekalnia.html` (widok listy i siatki), test `test_list_and_grid_show_current_users_acceptance_of_each_citizen`, słownik ikon w `docs/UI_STANDARDS.html` oraz ten log.
- **Co się zmieniło:** dotychczas brak rekordu `Rate` wyświetlał się jako neutralna kropka — tak samo jak jawne „Indifferent”. Teraz widoki ustalają flagi `personal_rated` (lista obywateli) i `rated` (poczekalnia): gdy użytkownik nie ma żadnego rekordu `Rate` wobec danej osoby, zamiast kropki renderowany jest pulsujący (`tw-animate-pulse`) link z ikoną `fa-question` i tooltipem „What is your attitude towards this person?” (istniejący klucz tłumaczenia). Kliknięcie prowadzi do `obywatele_szczegoly` / `poczekalnia_szczegoly` — strony z przyciskami oceny — z zachowaniem `data-tw-stop-propagation` i parametru `sort` na liście obywateli.
- **Uzasadnienie:** sam brak klikalnego wskaźnika nie zachęcał do uzupełnienia oceny, a neutralna kropka fałszowała wrażenie, że użytkownik świadomie zajął neutralne stanowisko. Jawny `rate=0` nadal pokazuje zwykłą neutralną ikonę.
- **Weryfikacja:** ukierunkowane testy pytest (`acceptance_of_each_citizen`, `test_poczekalnia.py` — 8 testów) przechodzą; test listy rozszerzono o nieocenionego obywatela i asercje `fa-question`/`personal_rated`; `npm run build:css`, `regression_scan.py` i `ui_guard.py` przechodzą (ikonę `fa-question` dopisano do słownika UI).
- **Spodziewany efekt:** na listach `/obywatele/` i `/obywatele/poczekalnia/` osoby bez Twojej oceny mają migoczący „?” zamiast neutralnej kropki; kliknięcie przenosi do strony, gdzie można ją wystawić.

## 2026-12-12: Mniej restrykcyjne dopasowanie miast w geokoderze mapy

- **Zmienione obszary:** `obywatele/map_geocoding.py` (zapytanie do Nominatim i `_select_result`), testy `MapGeocodingTests` w `obywatele/tests/test_views.py` oraz ten log.
- **Co się zmieniło:** zapytanie o samo miasto pobiera teraz 5 wyników zamiast 1; `_result_matches_city` zastąpiono `_city_match_level`, który klasyfikuje dopasowanie na `exact` (te same tokeny nazwy) i `partial` (wynik zawiera wszystkie tokeny miasta, np. „Greater London” dla „London”). Kolejność wyboru: centrum miasta (`place=city|town|…`) → dokładne dopasowania → częściowe dopasowania; wiele kandydatów nie unieważnia już wyniku, tylko wybierany jest pierwszy od Nominatima. Dopasowanie adresu z ulicą i numerem pozostało bez zmian.
- **Uzasadnienie:** wpisanie „London” + „United Kingdom” nie trafiało na mapę, bo Nominatim zwraca „Greater London” (`boundary/administrative`), a ścisły filtr nazwy odrzucał wynik. Miasto jest i tak tylko orientacyjnym punktem na mapie, więc przyjęto przybliżone dopasowanie.
- **Weryfikacja:** 19 ukierunkowanych testów pytest mapy/geokodera przechodzi; test niejednoznacznych wyników zmieniono na oczekiwanie pierwszego trafienia, dodano test dla „Greater London”; ręczne wywołanie `geocode_location({'country_code':'GB','city':'London'})` zwraca `(51.5074456, -0.1277653)`.
- **Spodziewany efekt:** miasta, których nazwa w OSM jest rozszerzona (np. Greater London, City of X), dostają znacznik na mapie zamiast trafiać do listy `unmapped`; stary negatywny wynik w cache wygasa w ciągu 15 minut (`GEOCODE_FAILURE_TTL`).

## 2026-12-12: Brak znacznika akceptacji przy własnym wierszu na liście obywateli

- **Zmienione obszary:** szablon `obywatele/templates/obywatele/_citizens_list_content.html` (widok listy i siatki) oraz ten log.
- **Co się zmieniło:** znacznik osobistej akceptacji (akceptuję / nie akceptuję / neutralny) nie jest już renderowany przy wierszu/kartce zalogowanego użytkownika — warunek `i.pk != request.user.pk` otacza całe `if/elif/else`, analogicznie do istniejącego wzorca dla przycisku czatu.
- **Uzasadnienie:** ocenianie samego siebie nie ma sensu i myliło użytkownika wyświetlaniem zawsze „neutralnego” znacznika.
- **Weryfikacja:** zmiana wyłącznie szablonowa; brak zmian w widokach, logice `Rate` ani tłumaczeniach (istniejące klucze `trans` bez zmian).
- **Spodziewany efekt:** na liście `/obywatele/` i `/obywatele/poczekalnia/` wiersz „to ty” nie pokazuje już kropki neutralności ani żadnego znacznika akceptacji.

## 2026-12-12: Czytelniejszy opis prywatnej notatki

- **Zmienione obszary:** oryginalny napis angielski w `obywatele/models.py` i `obywatele/templates/obywatele/szczegoly.html`, tłumaczenie PL `locale/pl/LC_MESSAGES/django.po`, skompilowany `django.mo`, migracja `obywatele/migrations/0063_alter_privatenote_options_alter_privatenote_content.py` oraz ten log.
- **Co się zmieniło:** etykieta „Private note” (pole notatki prywatnej na profilu obywatela, używana w nagłówku sekcji i `aria-label` pola) ma teraz tekst „Note visible only to you” zamiast „Private note”, a forma liczby mnogiej to „Notes visible only to you”. Polski `msgstr` dla liczby pojedynczej to „Notatka widoczna tylko dla Ciebie”, dla mnogiej „Prywatne notatki”. Migracja 0063 aktualizuje wyłącznie `verbose_name`/`verbose_name_plural` modelu `PrivateNote` (bez zmian schematu).
- **Uzasadnienie:** nowy opis jednoznacznie informuje, kto notatkę widzi; nazwa modelu, URL i powiązania `private_note` pozostały bez zmian.
- **Weryfikacja:** `makemigrations` wygenerowało migrację 0063, `makemigrations --check` nie wykrywa dalszych zmian, `compilemessages` przetworzył `django.po`, `gettext` zwraca nowe teksty, a testy `PrivateNoteViewTest` (2 testy) przechodzą.
- **Spodziewany efekt:** w interfejsie pl użytkownik widzi dłuższą, bardziej opisową etykietę notatki prywatnej.

## 2026-12-12: Ukrywanie danych osobowych obywateli na potrzeby prezentacji

- **Zmienione obszary:** szablony list `/obywatele/` i `/obywatele/poczekalnia/`, szablon szczegółów osoby, wspólny `detail_header.html` (parametr `title_class`), wspólny include wyszukiwarki, kontroler `citizens_list.js`, skrypt anti-FOUC w `base.html`, arkusz Tailwind, tłumaczenia PL, testy Django i Jest, dokumentacja UI oraz ten log.
- **Co się zmieniło:** obie listy obywateli mają w toolbarze przełącznik z ikoną oka, który wizualnie ukrywa imiona i nazwiska przez `filter: blur(5px)`; wizualnie stoi on na prawo od filtra aktywności (reguła `order` we flexboxie, bo filtr i wyszukiwarka to osobne include). Imiona objęto klasą znacznikową `tw-citizen-name` w obu widokach (lista i siatka). Stan trzyma atrybut `data-citizen-names-hidden` na `<html>` utrwalany w `localStorage` (`wikikracja:citizens:hide-names`), więc przetrwa nawigację HTMX bez synchronizacji z JS, a przy pełnym przeładowaniu odtwarza go przed malowaniem skrypt anti-FOUC. Ikony przycisku i jego podświetlenie steruje wyłącznie CSS; JS obsługuje kliknięcie, zapis preferencji i `aria-pressed`. Ta sama klasa `tw-citizen-name` objęła też widok szczegółów osoby: tytuł strony (przez nowy parametr `title_class` wspólnego `detail_header.html`), nagłówek z imieniem przy awatarze, nazwa użytkownika (pod awatarem i w alercie „To ty”), e-mail oraz pole Komunikator / Telefon; szczegóły nie mają własnego przełącznika, bo stan jest globalny na `<html>`.
- **Uzasadnienie:** ukrywanie potrzebne jest sporadycznie, na potrzeby prezentacji i udostępniania ekranu, więc wystarczy proste rozwiązanie czysto frontendowe — bez endpointów, preferencji w bazie i zmian kontraktów. Rozwiązanie jest wyłącznie wizualne: dane pozostają w HTML strony, nie jest to anonimizacja serwerowa.
- **Weryfikacja:** pełny runner `scripts/run_tests.py` przeszedł z dedykowanym serwerem E2E na odizolowanej kopii lokalnej bazy: Ruff, kontrole UI/Tailwind, Django check, kompilacja tłumaczeń, collectstatic, 1660 testów pytest, 373 testy Jest oraz 46 testów Playwright (17 pominięto zgodnie z warunkami projektów). Nowe testy: Django (`test_name_hiding_toggle_and_marks_render_on_both_lists`, `test_name_hiding_marks_render_on_detail_view`) i Jest (przełączanie, trwałość w localStorage, odtwarzanie stanu).
- **Spodziewany efekt:** jedno kliknięcie ikony oka ukrywa imiona i nazwiska na obu listach w obu widokach, drugie je przywraca; ustawienie jest zapamiętywane między stronami i sesjami przeglądarki. Awatary i inicjały pozostają widoczne — ewentualne rozszerzenie ukrywania na nie wymaga osobnej decyzji.

## 2026-12-10: Gotowość rozmowy niezależna od mikrofonu

- **Zmienione obszary:** quorum sesji audio, własne wskaźniki na liście obywateli, odnowienie gotowości po wznowieniu karty, testy i dokumentacja semantyki ikony głośnika.
- **Co się zmieniło:** pokój LiveKit jest aktywny, gdy gotowe są co najmniej dwa konta; stan mikrofonu pozostaje niezależny i nie rozłącza pokoju, gdy wszyscy się wyciszą. Własny wiersz pokazuje głośnik, mikrofon i jakość na podstawie lokalnego stanu. Powrót do widocznej karty natychmiast odnawia krótkotrwałą gotowość.
- **Uzasadnienie:** gotowość oznacza włączony nasłuch/głośnik, a nie nadawanie. Wdrożenie używa własnego serwera LiveKit i nie ma aktywnego naliczania minut, więc wcześniejsze oszczędzanie minut przez rozłączanie wyciszonego pokoju jest nieaktualne.
- **Weryfikacja:** `npm run build:css`, `node --check` dla kontrolera i testu oraz pełny runner `scripts/run_tests.py --no-playwright` przechodzą: Ruff, kontrole UI/Tailwind, Django check, kompilacja tłumaczeń, collectstatic, 1659 testów pytest i 371 testów Jest. Playwright nie był uruchomiony, bo nie ustawiono `E2E_BASE_URL`.
- **Spodziewany efekt:** dwie osoby z włączonym nasłuchem pozostają w pokoju niezależnie od wyciszenia mikrofonów; ich stan jest widoczny również we własnym wierszu.

## 2026-12-10: Przypomnienia o wydarzeniach dzień wcześniej

- **Zmienione obszary:** okno nadchodzących wydarzeń w e-mailowym digeście, testy digestu, makieta maila oraz ten log.
- **Co się zmieniło:** nadchodzące wystąpienia wydarzeń trafiają do digestu do końca następnego lokalnego dnia (z wyłączną granicą o północy kolejnego dnia); świeże zmiany wydarzeń nadal są widoczne niezależnie od terminu, a push/WebSocket wysyłane w chwili rozpoczęcia pozostają bez zmian. Makieta pokazuje jutrzejsze późne spotkanie, klikalne całe kafelki oraz klikalne wiersze wyróżnionych pozycji.
- **Uzasadnienie:** ruchome 24 godziny pomijały część jutrzejszych wydarzeń, a czas lokalny następnego dnia może trwać 23 lub 25 godzin podczas zmiany czasu.
- **Weryfikacja:** 49 testów `home/test_email_digest.py` (w tym przejście na czas letni i zimowy), Ruff dla zmienionych plików i Django check przechodzą.
- **Spodziewany efekt:** każde jutrzejsze wystąpienie pojawia się w dzisiejszym digeście niezależnie od godziny i zmiany czasu; dalszy termin może nadal pojawić się jako świeża zmiana wydarzenia.

## 2026-12-10: Klikalne pozycje digestu e-mail

- **Zmienione obszary:** renderowanie HTML i tekstu digestu, testy maila, dokumentacja powiadomień oraz ten log.
- **Co się zmieniło:** w HTML cały kafel wpisu aktywności prowadzi do docelowej treści zamiast ograniczać link do tytułu. Tak samo klikalne są pełne wiersze przypomnień o płatności oraz wyróżnione wpisy o restarcie i końcu głosowania. W wersji tekstowej pozostają bezpośrednie adresy URL; link wiadomości czatu wskazuje konkretną wiadomość przez `message_id`.
- **Uzasadnienie:** kliknięcie fragmentu lub metadanych wpisu powinno działać tak samo jak kliknięcie tytułu, niezależnie od rodzaju treści.
- **Weryfikacja:** wszystkie 48 testów `home/test_email_digest.py` przechodzi; zaliczone są też Ruff, Django check, build i kontrola wygenerowanego CSS, `scripts/regression_scan.py`, `scripts/ui_guard.py` oraz `git diff --check`. Testy sprawdzają pełny klikalny wpis HTML, linki wyróżnionych przypomnień, konkretny adres wiadomości czatu i adres w wersji tekstowej.
- **Spodziewany efekt:** każda treść z digestu otwiera właściwą stronę lub konkretną wiadomość z dowolnego miejsca jej kafla.

## 2026-12-10: Ponawianie odtworzenia rozmowy głosowej po restarcie

- **Zmienione obszary:** odtwarzanie zapisanego stanu rozmowy, test kontrolera audio oraz ten log.
- **Co się zmieniło:** jeśli strona została załadowana z włączonym nasłuchem zapisanym w bazie, a odczyt preferencji lub odtworzenie gotowości chwilowo zawiedzie, klient ponawia próbę z rosnącym odstępem do 30 sekund. Ponawianie kończy się po potwierdzeniu w bazie, że nasłuch został wyłączony; nie zmienia osobnej preferencji mikrofonu.
- **Uzasadnienie:** restart lub chwilowa niedostępność instancji nie może trwale pozostawić kontrolki w stanie wyłączonym, gdy zapis konta nadal mówi, że nasłuch ma być włączony.
- **Weryfikacja:** pełny runner przeszedł: Ruff, kontrole UI/Tailwind, Django check, kompilacja tłumaczeń, collectstatic, 1659 testów pytest, 371 testów Jest oraz 46 testów Playwright (17 pominięto zgodnie z warunkami projektów). Build CSS, regression scan, UI guard i kontrola wygenerowanego CSS również przeszły.
- **Spodziewany efekt:** zapisany stan głośniczka sam wraca po odzyskaniu dostępności serwera, a jawne opuszczenie rozmowy nadal wygrywa z ponawianiem.

## 2026-12-10: Zakładki wiadomości w czacie

- **Zmienione obszary:** akcje wiadomości w czacie (również embedded), wspólny stan bookmarków aktywności, pobieranie wiadomości i testy.
- **Co się zmieniło:** dodano gwiazdkę obok odpowiedzi i kopiowania linku; stan bookmarka jest per użytkownik i widoczny również dla własnych wiadomości. Wykorzystano istniejący `FeedBookmark` bez zmiany schematu. Starsze zapisane wiadomości pozostają widoczne w filtrze zakładek, a przygotowanie ich wpisów nadal filtruje prywatne pokoje według dostępu.
- **Uzasadnienie:** bookmark wiadomości powinien współdziałać z istniejącymi zakładkami, zamiast tworzyć osobny model lub równoległy ekran.
- **Weryfikacja:** pełny runner bez Playwright przeszedł Ruff, kontrolę UI/Tailwind, Django check, kompilację tłumaczeń, collectstatic, 1657 testów pytest i 370 testów Jest. Runner Playwright przeszedł 46 testów (17 pominięto zgodnie z warunkami projektów); osobny build CSS, regression scan, UI guard i kontrola wygenerowanego CSS również przeszły.
- **Spodziewany efekt:** można zapisać i odwołać gwiazdkę przy dowolnej wiadomości, w tym własnej, a później odnaleźć ją na stronie aktywności bez ujawniania wiadomości z niedostępnych pokoi.

## 2026-12-10: Zapamiętywanie stanu nasłuchu LiveKit w profilu

- **Zmienione obszary:** profil użytkownika i migracja, endpointy preferencji oraz opuszczania rozmowy, globalny przycisk rozmowy, kontroler LiveKit, testy Django i Jest oraz ten log.
- **Co się zmieniło:** stan włączonego nasłuchu/głośnika jest zapisywany w polu `citizens_audio_joined` w bazie. Jawne dołączenie zapisuje go razem z włączeniem mikrofonu i sprawdza aktualną generację rozłączenia, a „opuść rozmowę na wszystkich urządzeniach” czyści go i nadal zwiększa generację. Po otwarciu strony klient weryfikuje aktualny stan w bazie i odtwarza gotowość; rzeczywiste przeładowanie nadal preferuje krótkie odtworzenie tej samej sesji z `sessionStorage`. Przywrócenie zachowuje osobną preferencję mikrofonu. Już otwarte karty i urządzenia nie są włączane do rozmowy samym zapisem preferencji, ponieważ uczestnictwo nadal jest osobne dla karty/urządzenia.
- **Uzasadnienie:** preferencja należy do konta użytkownika, nie do jednej przeglądarki, więc `localStorage` nie był właściwym miejscem jej przechowywania. Jednocześnie świadome opuszczenie rozmowy musi wygrywać wyścigi z równoległym dołączaniem, a bezczynnościowe rozłączenie karty nie jest jawnym zamiarem wyłączenia nasłuchu na przyszłość.
- **Weryfikacja:** pełny runner przechodzi: Ruff, kontrole UI/Tailwind, Django check, kompilacja tłumaczeń, collectstatic, 1655 testów pytest i 368 testów Jest. Playwright na odizolowanej kopii lokalnej bazy zaliczył 45 testów, a 16 pominięto zgodnie z warunkami projektów. Ukierunkowane testy backendu preferencji i opuszczania rozmowy (27) oraz kontrolera `citizens_list` (14), `makemigrations --check`, `node --check` i `git diff --check` również przechodzą.
- **Spodziewany efekt:** włączony nasłuch wraca po ponownym otwarciu Wikikracji niezależnie od przeglądarki, a wyłączony pozostaje wyłączony; rozmowa nie reaktywuje się po świadomym opuszczeniu jej na wszystkich urządzeniach.

## 2026-12-09: Etap głosowania w digeście e-mail

- **Zmienione obszary:** feed głosowań, budowanie digestu e-mail, tłumaczenia PL, dokumentacja powiadomień, testy digestu oraz ten log.
- **Co się zmieniło:** pozycje głosowań w mailu zaczynają się od `Status: …` z aktualnym etapem decyzji. Jeśli data rozpoczęcia dyskusji mieści się w objętym digestem okresie i decyzja nadal jest w dyskusji, mail dodaje informację, że można już dodawać argumenty Za i Przeciw. Feed przenosi neutralny językowo numer statusu oraz datę rozpoczęcia dyskusji, dzięki czemu etykieta etapu jest tłumaczona zgodnie z językiem odbiorcy.
- **Uzasadnienie:** zmiany etapu zapisywane przez `vote` trafiały już do digestu jako zwykła aktywność, ale bez kontekstu stanu; informacja o możliwości dodawania argumentów ma trafić do uczestników w regularnym mailu, bez osobnej wysyłki.
- **Weryfikacja:** przeszły 47 testów `home/test_email_digest.py`, Ruff check/format dla zmienionych plików, Django check, `makemessages`/`compilemessages` oraz `scripts/regression_scan.py`.
- **Spodziewany efekt:** codzienny digest pokazuje aktualny etap każdej aktywnej decyzji, a rozpoczęcie dyskusji jasno informuje o możliwości dodawania argumentów za i przeciw.

## 2026-12-09: Natychmiastowy stan mikrofonu i poprawione wywołanie wkOnReady

- **Zmienione obszary:** wspólny `dom-utils.js`, frontend LiveKit (`citizens_list.js`), testy Jest oraz ten log.
- **Co się zmieniło:** `wkOnReady` nie przekazuje już zdarzenia `DOMContentLoaded` do callbacku, więc funkcje inicjalizujące zawsze uruchamiają się bezargumentowo. Kliknięcie gotowości do rozmowy od razu pokazuje żądany stan mikrofonu, zanim kworum uruchomi połączenie LiveKit.
- **Uzasadnienie:** zdarzenie przekazywane jako `root` do `initExclusiveInputs` powodowało `TypeError`, bo obiekt zdarzenia nie ma `querySelectorAll`. Ikona mikrofonu odzwierciedla preferencję uczestnika; opóźnienie jej zmiany do chwili połączenia wyglądało jak brak reakcji.
- **Weryfikacja:** dodano regresyjne testy argumentu callbacku `wkOnReady` oraz stanu mikrofonu przed osiągnięciem kworum. Cały zestaw Jest (364 testy) oraz `scripts/regression_scan.py` przechodzą.
- **Spodziewany efekt:** konsola pozostaje czysta przy starcie strony, a włączenie rozmowy natychmiast zapala zieloną ikonę mikrofonu bez konieczności odświeżania.

## 2026-12-09: Wyciszeni uczestnicy raportują jakość z pomiaru downlinku

- **Zmienione obszary:** frontend LiveKit (`citizens_list.js`), testy Jest oraz ten log.
- **Co się zmieniło:** gdy `localParticipant.connectionQuality` jest `unknown` (typowe dla uczestnika bez publikowanego audio), klient wylicza własną jakość z łącznej utraty pakietów `inbound-rtp` zbieranych już co 2 s w oknie 10 s (`>=5%` → `poor`, `>=1%` → `good`, poniżej → `excellent`) i przesyła ją w heartbeatzie jak dotychczas. Dodatkowo pomiar `unknown` nie przesłania już jakości zgłoszonej przez rozmówcę ani własnej — wcześniej belki podłączonych obserwatorów zawsze pokazywały „nieznany” dla wyciszonego uczestnika, bo nikt nie subskrybuje jego ścieżek. Marker własny używa tej samej wartości, którą klient wysyła na serwer.
- **Uzasadnienie:** serwer LiveKit raportuje jakość własną uczestnikowi zależnie od wersji i opublikowanych ścieżek; wyciszony klient i tak odbiera audio (pokój wymaga ≥1 aktywnego mikrofonu), więc pomiar downlinku jest wiarygodnym sygnałem jego połączenia niezależnie od wersji serwera.
- **Ograniczenie:** pomiar downlinku nie rozróżnia utraty na naszym odbiorze od utraty na uplinku nadawcy; gdy żadne zdalne audio nie płynie, jakość pozostaje „nieznana”. Zgłoszona jakość propaguje się w rytmie heartbeatu (≤30 s + ~1 s obecności), nie w czasie rzeczywistym.
- **Weryfikacja:** nowy test Jest obejmuje raportowanie jakości z downlinku przy wyciszonym mikrofonie, przechodzenie `good`/`poor` wraz z próbkami oraz pierwszeństwo self-reportu nad serwerowym `unknown`; naprawiono też wyciek `window.wkCitizensAudioQualities` między testami. Cały zestaw Jest (363 testy) przechodzi.
- **Spodziewany efekt:** uczestnicy z wyłączonym mikrofonem mają widoczną realną jakość połączenia na belkach u wszystkich obserwatorów, a nie stan „nieznany”.

## 2026-12-09: Jakość połączenia zgłaszana przez uczestników

- **Zmienione obszary:** kontrakt sesji gotowości audio (`citizens_audio_session`, `citizens_audio_presence`), agregacja stanu pokoju, polling obecności, frontend LiveKit, testy Django i Jest oraz ten log.
- **Co się zmieniło:** klient dołącza własną jakość połączenia z LiveKit (`localParticipant.connectionQuality`) do okresowego heartbeat gotowości; publikuje ją także od razu po zmianie jakości. Serwer waliduje pole `connection_quality`, agreguje najgorszą wartość między sesjami użytkownika i zwraca ją jako `qualities` w odpowiedzi presence. Belki jakości używają pomiaru LiveKit, a gdy go brak — jakości zgłoszonej przez rozmówcę.
- **Uzasadnienie:** serwer LiveKit wysyła jakość uczestnika tylko do klientów subskrybujących jego ścieżkę; uczestnik z wyciszonym mikrofonem niczego nie publikuje, więc jego belki pokazywały „nieznane”. Zgłaszanie własnej jakości przez kanał obecności dostarcza realny pomiar dla wszystkich uczestników pokoju, a także obserwatorom listy.
- **Ograniczenie:** jakość zgłoszona przez rozmówcę odświeża się w rytmie heartbeatu (ok. 30–35 s) i nie zawiera procentu utraty pakietów, który nadal pochodzi wyłącznie z lokalnego odbioru ścieżek.
- **Weryfikacja:** testy Django sprawdzają walidację pola i agregację najgorszej jakości; testy Jest sprawdzają belki z zgłoszonej jakości bez dołączania oraz publikację własnej jakości przy zmianie.
- **Spodziewany efekt:** każdy uczestnik pokoju ma widoczną realną jakość połączenia, również z wyłączonym mikrofonem.

## 2026-12-09: Jakość połączenia zgłaszana przez klientów dla wyciszonych uczestników

- **Zmienione obszary:** sesja gotowości audio (serwer), endpoint obecności, polling obecności w `presence.js`, frontend LiveKit, testy oraz ten log.
- **Co się zmieniło:** heartbeat gotowości przesyła dodatkowo własną jakość połączenia raportowaną przez LiveKit (`connection_quality`, opcjonalnie). Serwer agreguje ją worst-case między sesjami użytkownika i zwraca jako `qualities` w `citizens_audio_presence`. Belki jakości używają pomiaru LiveKit, a gdy go brak — jakości zgłoszonej przez rozmówcę.
- **Uzasadnienie:** serwer LiveKit wysyła jakość uczestnika tylko do subskrybentów jego ścieżek, więc uczestnik z wyłączonym mikrofonem (nic nie publikujący) pokazywał „nieznany". Własna jakość jest klientowi znana zawsze, więc self-reporting domyka lukę dla wyciszonych i obserwujących bez dodatkowego kanału.
- **Ograniczenie:** dla uczestników bez publikowanego audio belki aktualizują się w rytmie heartbeatu (~30 s) zamiast w czasie rzeczywistym; procent utraty pakietów nadal wymaga odebranego strumienia audio.
- **Weryfikacja:** testy `CitizenAudioTokenViewTest` (walidacja pola, zwracane `qualities`, worst-case między sesjami) oraz Jest (belki z raportu obecności bez dołączania, publikacja jakości przy zmianie) przechodzą.

## 2026-12-09: Belki siły sygnału dla jakości połączenia głosowego

- **Zmienione obszary:** lista i siatka obywateli, frontend LiveKit, wspólne style, testy Jest, dokumentacja UI oraz ten log.
- **Co się zmieniło:** ikona jakości połączenia została zastąpiona czterema belkami w stylu wskaźnika zasięgu GSM (`.tw-voice-bars`/`.tw-voice-bar`). Liczba wypełnionych belek (`.tw-voice-bar-on`) odzwierciedla poziom jakości: 0 dla utraconego lub nieznanego połączenia, 1 dla słabego, 2 dla pogorszonego, 3 dla dobrego i 4 dla bardzo dobrego; kolor całości nadal pokazuje stan, a procent utraty pakietów pozostaje obok.
- **Uzasadnienie:** belki o rosnącej wysokości czyta się szybciej niż sam kolor ikony; cztery belki mapują się wprost na cztery rozróżniane poziomy jakości.
- **Weryfikacja:** testy Jest sprawdzają liczbę wypełnionych belek dla stanów nieznanego, bardzo dobrego i słabego połączenia; `npm run build:css`, `check_generated_css.py` i `regression_scan.py` przechodzą.
- **Spodziewany efekt:** przy nazwie rozmówcy widać siłę połączenia jak zasięg GSM, ze słownym opisem w tooltipie i dla czytników ekranu.

## 2026-12-09: Inicjalizacja mapy po nawigacji HTMX

- **Zmienione obszary:** inicjalizacja mapy społeczności oraz testy Jest i Playwright.
- **Co się zmieniło:** mapa pomija przedwczesne zdarzenie gotowości strony podczas podmiany HTMX i inicjalizuje się, gdy podmiana się zakończy.
- **Uzasadnienie:** skrypt listy obywateli może wysłać zdarzenie gotowości przed zakończeniem podmiany. HTMX nadpisywał potem klasy dodane przez Leaflet, gdy kafelek pulpitu i pełna mapa miały ten sam identyfikator.
- **Spodziewany efekt:** po kliknięciu kafelka pełna mapa zachowuje klasy Leaflet. Playwright sprawdza je po zakończeniu podmiany, nie na podstawie klas odziedziczonych z kafelka.

## 2026-12-09: Mapa pozostaje widoczna przy błędzie danych

- **Zmienione obszary:** inicjalizacja mapy społeczności i testy JavaScript.
- **Co się zmieniło:** Leaflet i warstwa kafelków są inicjalizowane przed pobraniem danych lokalizacji; błąd API nadal pokazuje komunikat, ale nie blokuje wyświetlenia bazowej mapy.
- **Uzasadnienie:** awaria lub chwilowa niedostępność endpointu danych nie powinna uniemożliwiać nawigacji po mapie, w szczególności z podglądu pulpitu do pełnego widoku.
- **Weryfikacja:** test Jest sprawdza bazową mapę i komunikat błędu przy odrzuconym żądaniu danych.
- **Spodziewany efekt:** mapa pozostaje użyteczna przy chwilowym błędzie API, bez zmiany zakresu ani widoczności danych lokalizacji.

## 2026-12-09: Usunięcie kafelka rozmowy grupowej

- **Zmienione obszary:** widok listy obywateli i test renderowania.
- **Co się zmieniło:** usunięto kartę „Rozmowa grupowa” oraz jej lokalne przyciski dołączania i wyciszania. Globalne sterowanie audio w górnym pasku pozostaje dostępne.
- **Uzasadnienie:** ograniczenie powielonych kontrolek; sterowanie rozmową jest już dostępne globalnie.
- **Spodziewany efekt:** na stronie obywateli nie ma dodatkowej karty ani jej przycisków, a globalna obsługa audio nie zmienia się.

## 2026-12-09: Wskaźnik jakości i utraty pakietów LiveKit

- **Zmienione obszary:** lista i siatka obywateli, frontend LiveKit, testy, polskie tłumaczenia oraz ten log.
- **Co się zmieniło:** każdy uczestnik rozmowy ma własną ikonę jakości przy nazwie. Kolor ikony pokazuje jakość LiveKit także dla połączeń bardzo dobrych; dla aktywnej obecności głosowej bez pomiaru ikona oznacza stan „nieznany” (z opisem dostępnym po najechaniu i dla czytników ekranu), a przy dostępnych statystykach obok pojawia się procent utraty pakietów odbieranego audio. Statystyki są próbkowane co 2 sekundy i agregowane w 10-sekundowym oknie.
- **Uzasadnienie:** użytkownik chce porównać jakość połączenia poszczególnych rozmówców na liście.
- **Ograniczenie:** procent utraty dotyczy odbioru wskazanego rozmówcy na bieżącym urządzeniu; nie lokalizuje źródła problemu ani nie mierzy jego uplinku z perspektywy innych odbiorców.
- **Spodziewany efekt:** aktywna obecność głosowa jest oznaczona ikoną przy użytkowniku już przed pierwszym pomiarem; po otrzymaniu jakości LiveKit kolor ikony odzwierciedla zmierzony stan.

## 2026-12-09: Odświeżenie stanu po odrzuconym tokenie audio

- **Zmienione obszary:** obsługa połączenia LiveKit i test klienta audio.
- **Co się zmieniło:** po odpowiedzi HTTP 409 przy pobieraniu tokenu klient ponownie publikuje swoją gotowość i synchronizuje stan pokoju z serwerem, zamiast bezwarunkowo ponawiać połączenie na podstawie nieaktualnego stanu.
- **Uzasadnienie:** zapobiega rozjazdowi między zielonym stanem „dołączono” w UI a pokojem, który serwer uznaje za nieaktywny.
- **Spodziewany efekt:** klient czeka na aktualny stan quorum i podejmuje ponowne połączenie dopiero wtedy, gdy serwer potwierdzi gotowość pokoju.

## 2026-12-09: Wspólna walidacja numeru instancji audio

- **Zmienione obszary:** współdzielone usługi audio, nazwa pokoju LiveKit i test widoku.
- **Co się zmieniło:** wydzielono jedną funkcję walidującą `LIVEKIT_INSTANCE_NUMBER`, używaną przez nazwy pokoju i kanału stanu.
- **Uzasadnienie:** uniknięcie rozjazdu walidacji i formatowania nazw między widokami a usługami.
- **Spodziewany efekt:** obie nazwy zawsze używają tego samego poprawnego numeru instancji.

## 2026-12-08: Oddzielny wewnętrzny endpoint API LiveKit

- **Zmienione obszary:** konfiguracja integracji LiveKit w Django i testy widoku audio.
- **Co się zmieniło:** dodano opcjonalne `LIVEKIT_API_URL` dla serwerowych wywołań RoomService. Gdy ustawienie jest puste, aplikacja zachowuje dotychczasowe wyliczanie API z publicznego `LIVEKIT_URL`.
- **Uzasadnienie:** w self-hosted wdrożeniu przeglądarka łączy się przez publiczny WSS, natomiast pody Django powinny wywoływać LiveKit przez wewnętrzny Service Kubernetes, bez zależności od NAT loopback.
- **Spodziewany efekt:** można używać publicznego `wss://livekit.wikikracja.pl` dla klientów i wewnętrznego `http://livekit.livekit.svc.cluster.local:7880` dla API, bez zmiany sposobu wydawania tokenów.

## 2026-12-08: Uruchamianie LiveKit dopiero po spełnieniu warunków rozmowy

- **Zmienione obszary:** gotowość i obecność rozmowy audio, sterowanie połączeniem LiveKit, wskaźniki użytkowników i testy.
- **Co się zmieniło:** kliknięcie „Dołącz do rozmowy” rejestruje gotowość aktywnej karty, bez łączenia z LiveKit. Kanał uruchamia się dopiero przy co najmniej dwóch różnych gotowych kontach i włączonym mikrofonie przynajmniej jednej osoby; zamyka się natychmiast, gdy którykolwiek warunek przestaje być spełniony.
- **Stan i propagacja:** gotowość jest krótkotrwała i współdzielona przez cache; zmiany stanu kanału trafiają do klientów przez istniejący WebSocket, a token LiveKit wymaga aktywnego quorum. Bez zmian schematu bazy.
- **Uzasadnienie:** LiveKit nalicza minuty połączeń uczestników, także gdy mikrofony są wyciszone.
- **Spodziewany efekt:** gotowość sama nie zużywa minut uczestnika; połączenia działają tylko, gdy spełniony jest próg rozmowy. Gotowość wygasa po 30 minutach bezczynności i jest odtwarzana po przeładowaniu strony.
- **Aktualizacja 2026-12-10:** powyższe założenie kosztowe zostało zastąpione. Serwer LiveKit jest własny; obecnie pokój działa przy co najmniej dwóch gotowych kontach niezależnie od stanu mikrofonów. Szczegóły: „Gotowość rozmowy niezależna od mikrofonu”.

## 2026-12-08: Link do formularza kontaktowego po wysłaniu e-maila resetującego

- **Zmienione obszary:** komunikat potwierdzenia resetu hasła i jego polskie tłumaczenie.
- **Co się zmieniło:** tekst „Skontaktuj się z nami” prowadzi do formularza kontaktowego.
- **Uzasadnienie:** użytkownik poprosił o dodanie linku do formularza w komunikacie o niewysłanym lub nieotrzymanym e-mailu.
- **Spodziewany efekt:** odbiorca może przejść bezpośrednio do formularza kontaktowego, jeśli e-mail nie dotrze.

## 2026-12-08: Spójny wygląd wyciszonych ikon audio

- **Zmienione obszary:** przyciski mikrofonu w pasku globalnym i na stronie obywateli oraz ich testy.
- **Co się zmieniło:** stan wyciszenia używa tego samego niebieskiego przycisku co sterowanie pokojem, z czerwoną ikoną; stan aktywnego mikrofonu pozostaje zielony.
- **Uzasadnienie:** użytkownik poprosił o ujednolicenie wyglądu wyłączonych ikon mikrofonu i głośnika.
- **Spodziewany efekt:** wyciszony mikrofon wizualnie pasuje do nieaktywnej ikony głośnika, bez zmiany zachowania sterowania audio.

## 2026-12-07: Rozłożenie zadań schedulera co 10 minut

- **Zmienione obszary:** harmonogram APScheduler i konfiguracja Deploymentów schedulerów aktywnych instancji.
- **Co się zmieniło:** `count_citizens` oraz `chat_rooms` uruchamiają się co 10 minut. Ich fazy są deterministycznie przesuwane według etykiety instancji; sprawdzanie wydarzeń co minutę pozostaje bez zmian.
- **Uzasadnienie:** ograniczenie jednoczesnych szczytów CPU przy zachowaniu osobnego schedulera dla każdej bazy/instancji.
- **Weryfikacja:** test harmonogramu i offsetów dla instancji 6, pozostałe testy schedulera, kontrola stylu oraz parsowanie 13 manifestów YAML.
- **Spodziewany efekt:** ciężkie zadania rozkładają się między minuty zamiast startować jednocześnie dla wszystkich instancji.

## 2026-12-08: Szybsze odświeżanie obecności w pokoju

- **Zmienione obszary:** polling wskaźnika obecności i krótki cache stanu uczestników LiveKit.
- **Co się zmieniło:** widoczna karta odświeża obecność co sekundę, a współdzielony cache LiveKit ma 2 sekundy zamiast 8; ukryte karty nadal odświeżają stan po powrocie na stronę.
- **Spodziewany efekt:** wskaźnik w bocznym menu powinien reagować zwykle w ciągu kilku sekund zamiast kilkunastu, bez dołączania widzów do LiveKit.

## 2026-12-08: Stan mikrofonu na liście użytkowników

- **Zmienione obszary:** endpoint obecności LiveKit, odświeżanie stanu i wskaźniki na liście obywateli.
- **Co się zmieniło:** lista pokazuje zielony mikrofon przy publikującym uczestniku i czerwony przekreślony mikrofon przy wyciszonym; dla wielu sesji jednego użytkownika stan jest włączony, jeśli choć jedna sesja nadaje.
- **Spodziewany efekt:** osoby na liście widzą, kto jest w pokoju oraz czy aktualnie nadaje mikrofon, także bez własnego dołączenia.

## 2026-12-08: Przywracanie pokoju po odświeżeniu

- **Zmienione obszary:** cykl życia sesji LiveKit w przeglądarce.
- **Co się zmieniło:** przy opuszczeniu dokumentu zapisywany jest identyfikator generacji i czas ostatniej aktywności; po rzeczywistym odświeżeniu karta odtwarza sesję, jeśli nadal jest aktualna. Zachowuje bieżącą preferencję mikrofonu.
- **Spodziewany efekt:** odświeżenie powoduje krótkie ponowne łączenie zamiast trwałego opuszczenia pokoju; stare sesje nie wracają po globalnym rozłączeniu ani po upływie limitu bezczynności.

## 2026-12-08: Automatyczne rozłączanie po bezczynności

- **Zmienione obszary:** kontroler sesji LiveKit i testy klienta.
- **Co się zmieniło:** sesja rozłącza się po 30 minutach bez interakcji w danej karcie; aktywność mowy wykryta w pokoju przedłuża timer. Automatyczne rozłączenie dotyczy tylko tej sesji.
- **Spodziewany efekt:** bezczynne karty zwalniają połączenie LiveKit, a aktywna rozmowa i inne urządzenia pozostają podłączone.

## 2026-12-08: Ikona głośnika dla stanu pokoju

- **Zmienione obszary:** przycisk pokoju głosowego w górnej belce i słownik ikon.
- **Co się zmieniło:** przy rozłączonym lub łączącym się stanie pokazuje przekreślony, czerwony głośnik; zwykły głośnik pojawia się dopiero po zestawieniu połączenia.
- **Spodziewany efekt:** ikona odzwierciedla faktyczne połączenie, a nie tylko zamiar dołączenia.

## 2026-12-08: Wzajemne powiązanie dołączania i mikrofonu

- **Zmienione obszary:** globalna kontrolka mikrofonu i kontroler sesji LiveKit.
- **Co się zmieniło:** dołączenie do pokoju automatycznie zapisuje i włącza mikrofon; kliknięcie wyciszonego mikrofonu poza pokojem najpierw dołącza, a stan mikrofonu można niezależnie przełączać podczas rozmowy.
- **Spodziewany efekt:** oba sposoby rozpoczęcia rozmowy uruchamiają audio, a połączenie i nadawanie pozostają oddzielnymi stanami po dołączeniu.

## 2026-12-08: Wskaźniki obecności rozmowy dla widzów

- **Zmienione obszary:** endpoint obecności LiveKit, cykliczny odczyt obecności oraz ikony na liście obywateli.
- **Co się zmieniło:** endpoint zwraca pseudonimowe klucze uczestników (bez klucza bieżącego użytkownika); istniejący polling przekazuje je do listy.
- **Spodziewany efekt:** ikony głośnika pokazują połączonych użytkowników także wtedy, gdy oglądający nie dołączył do pokoju i nie zużywa minut LiveKit.

## 2026-12-08: Mniejszy przycisk mikrofonu w belce

- **Zmienione obszary:** globalny przycisk wyciszenia oraz test jego wymiarów.
- **Co się zmieniło:** przycisk ma teraz stały rozmiar 32×32 px również na większych ekranach, zamiast rosnąć do 40×40 px.
- **Spodziewany efekt:** przycisk jest zbliżony wysokością do sąsiedniego pola wyszukiwania i nie rozciąga belki.

## 2026-12-08: Mniejszy przycisk rozmowy

- **Zmienione obszary:** globalny przycisk dołączania/opuszczania pokoju głosowego.
- **Co się zmieniło:** przycisk ma rozmiar 32×32 px i ikonę głośnika zamiast ikon wejścia/wyjścia.
- **Spodziewany efekt:** element jest tak samo kompaktowy jak mikrofon i czytelnie oznacza rozmowę głosową.

## 2026-12-08: Jawne dołączanie do rozmowy LiveKit

- **Zmienione obszary:** globalne i obywatelskie kontrolki rozmowy, kontroler LiveKit, Django Channels oraz obsługa uczestników LiveKit.
- **Co się zmieniło:** pokój nie łączy już użytkowników automatycznie. Dołączenie jest osobne dla karty/urządzenia, bez limitu liczby sesji. „Opuść rozmowę” zwiększa wersję rozłączenia użytkownika, rozsyła zdarzenie do jego kart i usuwa wszystkie jego uczestnictwa z LiveKit; klient nie łączy ich ponownie samoczynnie.
- **Weryfikacja:** testy tokenu i rozłączenia wszystkich sesji, testy kontrolera JS, test zachowania HTMX oraz pełny runner projektu.
- **Spodziewany efekt:** samo przeglądanie strony ani pozostawienie mikrofonu wyciszonego nie zużywa minut LiveKit; połączenie działa tylko po świadomym dołączeniu.

## 2026-12-07: Globalna preferencja wyciszenia mikrofonu

- **Zmienione obszary:** profil obywatela, endpointy LiveKit, wspólny WebSocket użytkownika oraz kontroler audio.
- **Co się zmieniło:** nowa preferencja w bazie domyślnie oznacza wyciszenie; jawny wcześniejszy wybór z `localStorage` jest przenoszony przy pierwszej synchronizacji. Zmiana zapisana przez jedno urządzenie jest rozsyłana do pozostałych sesji tego użytkownika.
- **Weryfikacja:** testy stanu domyślnego, migracji wcześniejszego wyboru, zapisu/broadcastu i obsługi zdarzenia WebSocket; pełny runner projektu.
- **Spodziewany efekt:** mikrofon nie nadaje domyślnie, a wyciszenie lub włączenie mikrofonu synchronizuje wszystkie otwarte karty i urządzenia.

## 2026-12-06: Naprawa błędu HTMX przy otwieraniu części głosowań

- **Przyczyna:** szczegóły głosowania przekazują obiekt decyzji w kontekście pod nazwą `id`; współdzielony partial awatara przypadkowo traktował odziedziczoną wartość jako identyfikator elementu. Przy awatarze tworzył `IMG` z długim tekstem decyzji w `id`, co powodowało nieprawidłowy selektor CSS w HTMX podczas zamiany treści.
- **Co się zmieniło:** partial używa teraz jawnego parametru `avatar_id`; wywołanie profilu użytkownika z własnym ID zostało zaktualizowane. Dodano test szczegółów głosowania z awatarem.
- **Weryfikacja:** ukierunkowany test widoku oraz `git diff --check`.
- **Spodziewany efekt:** nawigacja HTMX otwiera szczegóły także tych głosowań, których treść wcześniej powodowała `htmx:swapError`.

## 2026-12-06: Trwałe zapamiętywanie stanu mikrofonu

- **Zmienione obszary:** odczyt i zapis preferencji wyciszenia w globalnym kontrolerze LiveKit oraz testy Jest.
- **Co się zmieniło:** stan mikrofonu jest zapisywany i odczytywany z `localStorage`, pod dotychczasowym kluczem przypisanym do użytkownika.
- **Weryfikacja:** 4 testy kontrolera rozmowy przechodzą; `node --check` i `git diff --check` przechodzą.
- **Spodziewany efekt:** wybór „Mikrofon włączony/wyłączony” pozostaje zapamiętany po zamknięciu lub odświeżeniu karty.

## 2026-12-06: Odfiltrowanie własnych sesji audio

- **Zmienione obszary:** obsługa subskrybowanych ścieżek LiveKit i test kontrolera rozmowy.
- **Przyczyna:** kolejne karty lub urządzenia tego samego użytkownika mają osobne tożsamości LiveKit. Wskaźnik obecności ukrywał je jako własne sesje, ale kod nadal odtwarzał ich ścieżki audio.
- **Co się zmieniło:** kontroler porównuje klucz obecności uczestnika z kluczem bieżącego użytkownika i nie dołącza/odtwarza audio z jego innych sesji.
- **Weryfikacja:** ukierunkowany test Jest, kontrola składni JS i `git diff --check` przechodzą.
- **Spodziewany efekt:** użytkownik nie słyszy siebie przez drugą kartę lub urządzenie zalogowane na to samo konto; głos innych użytkowników nadal jest odtwarzany automatycznie.

## 2026-12-06: Pokoje głosowe rozdzielone numerem instancji

- **Zmienione obszary:** konfiguracja LiveKit, token uczestnika, odczyt obecności i klucz cache obecności.
- **Co się zmieniło:** nazwa pokoju jest tworzona jako `citizens-audio-<LIVEKIT_INSTANCE_NUMBER>`. Ten sam numer jest używany w tokenie i zapytaniu ListParticipants; klucz cache zawiera nazwę pokoju. Pusty lub nienumeryczny numer wyłącza wydawanie tokenów, zamiast po cichu łączyć instancje.
- **Konfiguracja wdrożenia:** placeholder `LIVEKIT_INSTANCE_NUMBER=1` dodano do `.env.example`. Każda logiczna instalacja w Kubernetes powinna dostać unikalny numer; wszystkie pody/replicas tej samej instalacji muszą dostać identyczną wartość.
- **Weryfikacja:** 8 testów `CitizenAudioTokenViewTest`, Ruff check/format i `git diff --check` przechodzą.
- **Spodziewany efekt:** różne instalacje Wikikracji mogą współdzielić projekt LiveKit, pozostając w osobnych pokojach, bez osobnych kluczy API.

## 2026-12-06: Zbiorcze porządki duplikacji helperów

- **Zmienione obszary:** widok zamykania zadań, serializacja kategorii zadań, unieważnianie cache feedu czatu i helper testów migracyjnych zasobów.
- **Co się zmieniło:** usunięto puste nadpisanie `TaskCloseView.form_valid`; współdzielono identyczną serializację `slug` dla obu API kategorii oraz jeden handler unieważniania cache dla tych samych sygnałów; trzy testy migracji używają wspólnego helpera `MigrationExecutor`.
- **Zachowane kontrakty:** serializacja nadal zwraca `slug`, te same sygnały nadal unieważniają cache, a testy migracji zachowują swoje stany `from/to`. Nie zmieniano reguł autoryzacji ani logiki domenowej.
- **Weryfikacja:** 44 testy dotkniętych obszarów; pełny runner `--no-playwright`: 1625 testów pytest i 355 Jest. Ruff, Django check, kompilacja tłumaczeń, `collectstatic` i kontrole UI/CSS przeszły.
- **Spodziewany efekt:** mniej powielonego kodu i mniejsze ryzyko rozjazdu implementacji bez zmiany zachowania.

## 2026-12-06: Przegląd tras aktywów finansowych

- **Wynik przeglądu:** stare trasy `asset/<pk>/...` już korzystają ze wspólnych widoków bazowych z trasami `asset/entity/<pk>/...`; klasy `AssetEntity*View` nadpisują wyłącznie sposób pobrania encji. Nie było potrzeby dodawać kolejnej warstwy ani zmieniać widoków lub URL-i.
- **Zachowany kontrakt:** legacy `source_pk` nadal mapuje przez `LegacyEntityReference`, canonical używa `Entity.pk`; wspólne formularze, komunikaty, przekierowania i ochrona przed usunięciem encji używanej przez transakcje pozostają bez zmian.
- **Testy:** dodano pokrycie dla canonical `Entity.pk` różnego od legacy `source_pk` oraz potwierdzenie, że ochrona przed usunięciem działa na obu trasach.
- **Weryfikacja:** pełny runner z `--no-playwright`: 1623 testy pytest i 355 Jest; Ruff, Django check, kompilacja tłumaczeń, `collectstatic` i kontrole UI/CSS przechodzą. Playwright pominięty, ponieważ nie zmieniano UI.
- **Spodziewany efekt:** potwierdzono, że istniejący układ już ma postać cienkich adapterów; brak zmian logiki aktywów finansowych ogranicza ryzyko dla rozliczeń.

## 2026-12-06: Wspólna obsługa tras zasobów

- **Zmienione obszary:** operacje edycji, usuwania i zamykania ofert/potrzeb w `bookkeeping`; trasy kanoniczne `Entity` oraz zachowane trasy legacy.
- **Co się zmieniło:** obie rodziny tras korzystają ze wspólnego resolvera encji i tej samej obsługi operacji. Resolver zachowuje osobne mapowanie legacy `source_pk` i kanoniczne `Entity.pk`; legacy endpointy nadal działają jako adaptery.
- **Zachowany kontrakt:** sprawdzanie właściciela, formularz kierujący POST do właściwej trasy, metody POST dla usuwania i zamykania, kody błędów oraz przekierowanie na listę. Endpointów aktywów finansowych nie zmieniałem.
- **Weryfikacja:** 66 testów `bookkeeping/tests/test_views.py`; pełny runner z `--no-playwright`: 1622 testy pytest i 355 Jest, wszystkie kontrole zakończone powodzeniem. Playwright pominięty, bo zmiana dotyczy wyłącznie widoków backendu.
- **Spodziewany efekt:** mniej zduplikowanej obsługi bez usuwania starych adresów ani zmiany zachowania operacji.

## 2026-12-06: Migracja starych filtrów PagePrefs

- **Zmienione obszary:** migracja danych `localStorage` w `PagePrefs`, wczesne odtworzenie URL-u Aktywności, link do zadań na pulpicie i testy Jest.
- **Co się zmieniło:** stare `filters` są jednorazowo konwertowane do `lastUrl`, a `filtersByTab` do `tabUrls`; po migracji stare pola są usuwane. Sidebar używa już wyłącznie `lastUrl`, dashboard nie odczytuje `filters`, a wartość zapisana poza oczekiwanym obiektem jest ignorowana.
- **Uzasadnienie:** utrzymanie aktywnych filtrów w URL-u i pełnych zapamiętanych adresów usuwa równoległe źródła stanu; migracja zachowuje poprawne stare preferencje bez stałych fallbacków.
- **Weryfikacja:** pełny runner: 1620 testów pytest, 355 Jest i 44 Playwright; 17 testów E2E pominięto zgodnie z warunkami. Ruff, Django check, kompilacja tłumaczeń, `collectstatic`, build CSS, skany UI i kontrola wygenerowanego CSS przechodzą.
- **Spodziewany efekt:** po jednorazowym przepisaniu istniejących preferencji bieżący kod korzysta tylko z `lastUrl`/`tabUrls`; aktywny URL pozostaje źródłem prawdy dla filtrów.

## 2026-12-06: Wspólna tabela zadań w profilu obywatela

- **Zmienione obszary:** pełny widok zadań obywatela, fragment AJAX, wspólny fragment tabeli i testy widoków.
- **Co się zmieniło:** statusy, role, nagłówki i wiersze tabeli są renderowane przez jeden partial. Zachowano formaty dat `Y-m-d` i `d.m.Y`, a także hover i klikalne wiersze wyłącznie w AJAX-ie; pełny widok i AJAX nadal mają własne puste stany.
- **Uzasadnienie:** wspólna prezentacja ogranicza ryzyko rozjazdu statusów i ról bez zmian w zapytaniach, uprawnieniach ani zachowaniu endpointu.
- **Weryfikacja:** pełny runner: 1620 testów pytest, 353 Jest i 44 Playwright; 17 testów E2E pominięto zgodnie z warunkami. Ruff, Django check, kompilacja tłumaczeń, `collectstatic`, skany UI i kontrola wygenerowanego CSS przechodzą.
- **Spodziewany efekt:** zmiana etykiet lub wyglądu tabeli zadań profilu wymaga edycji jednego szablonu, przy zachowaniu różnic prezentacyjnych pełnej strony i AJAX-u.

## 2026-12-06: Uproszczenie PagePrefs i stanu filtrów

- **Zmienione obszary:** `PagePrefs`, zapis URL-i po zmianie filtrów kategorii, odtwarzanie URL-i w menu i zakładkach, testy Jest i Playwright.
- **Co się zmieniło:** usunięto globalne opakowanie `history.pushState` i listener `popstate`. Aktywne filtry pozostają w URL-u; `PagePrefs` zapisuje pełne `lastUrl`/`tabUrls` oraz preferencje widoku. Modułowe zmiany historii zapisują URL jawnie, a nawigacja HTMX zapisuje go po podmianie strony. Filtry zapisane przez starszą wersję są nadal odczytywane jako zgodnościowy fallback.
- **Uzasadnienie:** globalny hook dublował zapis z modułów i mógł zapisać docelowy adres HTMX pod zakresem poprzedniej strony.
- **Weryfikacja:** pełny runner: 1620 testów pytest, 353 Jest i 44 Playwright; 17 testów E2E pominięto zgodnie z warunkami. Ruff, Django check, kompilacja tłumaczeń, `collectstatic`, skany UI i kontrola wygenerowanego CSS przechodzą.
- **Spodziewany efekt:** brak globalnej ingerencji w historię przeglądarki, brak nowego równoległego zapisu filtrów do `localStorage`, zachowane URL-e zakładek, menu oraz nawigacja Wstecz/Dalej.

## 2026-12-06: Naprawa linków głównego menu

- **Zmienione obszary:** główna nawigacja, zapamiętywanie ostatniego URL-a przez `PagePrefs` oraz testy Django, Jest i Playwright.
- **Przyczyna:** HTMX zmienia URL przed podmianą treści, a globalny hook `history.pushState` zapisywał adres docelowego modułu pod zakresem poprzedniej strony. Sidebar mógł przez to kierować do innego modułu. Pozycja „Zasoby” wskazywała ponadto listę transakcji zamiast listy zasobów.
- **Co się zmieniło:** `PagePrefs` zapisuje `lastUrl` tylko wtedy, gdy bieżący adres należy do zakresu strony, i ignoruje zapisane adresy z innego modułu. Link „Zasoby” prowadzi bezpośrednio do listy zasobów, bez nadpisywania adresu przez zapamiętany krok rozliczeń.
- **Weryfikacja:** pełny runner: 1620 testów pytest, 349 Jest i 42 Playwright; 17 testów E2E pominięto zgodnie z warunkami. Ruff, Django check, skan regresji, UI guard i kontrola CSS przechodzą.
- **Spodziewany efekt:** „Dokumenty”, „Głosowania” i „Zasoby” pozostają w swoich modułach także po nawigacji HTMX i przy wcześniejszych błędnych wpisach w `localStorage`.

## 2026-12-06: Kanoniczne adresy zarządzania zasobami

- **Zmienione obszary:** generowanie linków edycji, usuwania i zamykania zasobów oraz testy rozliczeń.
- **Co się zmieniło:** lista zasobów zawsze generuje akcje dla identyfikatora `Entity`, także dla rekordów z mapowaniem legacy. Stare endpointy pozostają dostępne i nadal mapują identyfikatory źródłowe.
- **Uzasadnienie:** UI ma jeden zestaw kanonicznych adresów, bez rozgałęziania po obecności `LegacyEntityReference`.
- **Weryfikacja:** testy `ResourceListingViewTests` (30) i pełny runner przechodzą: 1620 testów pytest, 346 testów Jest i 40 testów Playwright; 17 testów E2E pominięto zgodnie z warunkami testów. Ruff, Django check, skan regresji, UI guard i kontrola wygenerowanego CSS również przechodzą.
- **Spodziewany efekt:** nowe linki nie zależą od dawnego klucza źródłowego, a zapisane stare adresy pozostają kompatybilne; reguły właściciela i metody HTTP nie ulegają zmianie.

## 2026-12-06: Rozmowa głosowa podczas nawigacji

- **Zmienione obszary:** wspólny layout, nawigacja HTMX, cykl życia wspólnych skryptów oraz kontroler LiveKit.
- **Co się zmieniło:** dodano lokalnie serwowane HTMX 2.0.8. Wewnętrzne linki, jawne formularze GET i programowe odświeżenia podmieniają treść bez przeładowania dokumentu; przycisk mikrofonu, kontroler i odtwarzane ścieżki audio pozostają zachowane. Po podmianie inicjalizowane są ponownie kontrolki bieżącego widoku. Formularze POST pozostają natywne.
- **Uzasadnienie:** pełne przeładowanie dokumentu zamykało strumień mikrofonu i połączenie LiveKit. Samo usunięcie obsługi `pagehide` nie zapewniałoby ciągłości.
- **Weryfikacja:** pełny runner bez Playwright i kompilacji tłumaczeń: 1618 testów pytest, 346 Jest, Ruff, skan regresji, UI guard, kontrola CSS, Django check i collectstatic. `npm audit --omit=dev`: 0 podatności. Test Playwright dodano, ale nie uruchomiono bez `E2E_BASE_URL`.
- **Ograniczenia:** przejście pełnym ładowaniem, w tym formularze POST i wychodząca nawigacja z modułu czatu, nadal może na chwilę rozłączyć rozmowę. Testów z prawdziwym LiveKit nie wykonano.
- **Spodziewany efekt:** rozmowa i mikrofon pozostają aktywne podczas zwykłego przechodzenia linkami i formularzami GET między zalogowanymi podstronami; odświeżenie strony nadal powoduje ponowne połączenie.

## 2026-12-06: Stabilne porównanie wygenerowanego CSS w CI

- **Zmienione obszary:** kontrola świeżości wygenerowanego CSS Tailwind.
- **Co się zmieniło:** kontrola normalizuje CRLF do LF przed porównaniem pliku z repozytorium z wynikiem buildu.
- **Uzasadnienie:** importowany CSS Leaflet zachowuje końcówki CRLF; Git normalizuje zapisany plik do LF, przez co porównanie bajtowe zawodziło w CI mimo identycznej treści styli.
- **Weryfikacja:** kontrola świeżości CSS, skan regresji i UI guard.
- **Spodziewany efekt:** build nie zgłasza fałszywej nieaktualności wynikającej wyłącznie z końcówek linii; rzeczywiste różnice w CSS nadal zawodzą kontrolę.

## 2026-12-06: Inicjalizacja mapy po nawigacji HTMX

- **Zmienione obszary:** cykl życia mapy społeczności na stronie obywateli i test nawigacji pulpitu.
- **Co się zmieniło:** mapa inicjalizuje się także po zdarzeniu `wk:page-content-loaded`, a znacznik na elemencie zapobiega wielokrotnej inicjalizacji tej samej instancji.
- **Uzasadnienie:** po nawigacji HTMX DOM mapy jest nowy, ale `DOMContentLoaded` nie uruchamia się ponownie.
- **Weryfikacja:** pełny runner zaliczony: 1618 testów pytest, 347 Jest i 40 Playwright (17 pominięto zgodnie z warunkami testów); przeszły też Ruff, Django check, kontrole UI i CSS. Test E2E pulpit → pełna mapa potwierdza render Leaflet bez przeładowania strony.
- **Spodziewany efekt:** mapa działa od razu po wejściu z kafelka pulpitu, bez ręcznego odświeżania.

## 2026-12-06: Naprawa push URL dla nawigacji HTMX

- **Zmienione obszary:** wspólna funkcja nawigacji `wkNavigate`.
- **Co się zmieniło:** opcja `htmx.ajax` została zmieniona z nieobsługiwanego `pushURL` na właściwe `push`.
- **Uzasadnienie:** HTMX ignorowało błędną nazwę opcji, więc treść mogła zostać podmieniona bez aktualizacji adresu; powodowało to błąd E2E przy przejściu z kafelka mapy do pełnej mapy.
- **Weryfikacja:** Ruff check/format, pełne 1618 testów pytest, 346 testów Jest oraz 40 testów Playwright przechodzą; 17 testów E2E pominięto zgodnie z warunkami testów. Pozostałe kroki pełnego runnera również przeszły.
- **Spodziewany efekt:** nawigacja HTMX podmienia treść i poprawnie zapisuje docelowy adres w historii przeglądarki.

## 2026-12-06: Wspólny kontekst kalendarza miesięcznego

- **Zmienione obszary:** helpery kalendarza, pulpit wydarzeń, pełna strona kalendarza, fragment AJAX i testy.
- **Co się zmieniło:** dodano wspólne budowanie siatki, daty pierwszego dnia, nawigacji miesiąca i opcjonalnego selektora lat. Widok wydarzeń używa teraz tych samych kluczy kontekstu co pulpit i fragment kalendarza.
- **Uzasadnienie:** usuwa powtórzone składanie prezentacyjnych danych bez przenoszenia zapytań, filtrów widoczności ani reguł agendy.
- **Weryfikacja:** 27 testów widoków i kalendarza oraz pełny runner przechodzą: 1618 testów pytest, 346 testów Jest i 38 testów Playwright; 17 testów E2E pominięto zgodnie z warunkami testów. Ruff, Django check, skan regresji, UI guard i kontrola wygenerowanego CSS również przechodzą.
- **Spodziewany efekt:** zmiana logiki siatki i nawigacji miesiąca jest obsługiwana w jednym miejscu, a zakres wydarzeń i ich widoczność pozostają bez zmian.

## 2026-12-06: Idempotentna inicjalizacja tooltipów

- **Zmienione obszary:** wspólny komponent tooltipów, inicjalizacja wspólnego layoutu i odświeżanie kart zadań.
- **Co się zmieniło:** komponent udostępnia idempotentne `TwTooltip.initAll(root)`. Automatyczna inicjalizacja i dynamiczne karty używają wspólnego mechanizmu zamiast niszczyć i odtwarzać istniejące instancje.
- **Uzasadnienie:** wielokrotne skanowanie strony nie powoduje ponownego podpinania listenerów, a dynamicznie wstawione elementy są nadal obsługiwane.
- **Weryfikacja:** pełny runner przeszedł: 1617 testów pytest, 346 testów Jest i 38 testów Playwright; 17 testów E2E pominięto zgodnie z warunkami testów. Ruff, Django check, skan regresji, UI guard i kontrola wygenerowanego CSS również przeszły.
- **Spodziewany efekt:** tooltip zachowuje pojedynczą instancję; `data-tw-trigger="focus"` nadal działa z klawiatury, a domyślne tooltipy pozostają wyzwalane hoverem.

## 2026-12-06: Wspólna tabela zakładek profilu

- **Zmienione obszary:** fragmenty zakładek Aktywność i Założono w profilu obywatela oraz test widoków.
- **Co się zmieniło:** zakładka Założono używa istniejącego fragmentu tabeli Aktywność zamiast utrzymywać jej kopię. Fragment zachowuje osobne komunikaty pustego stanu dla obu zakładek; zewnętrzne nazwy szablonów i pełne widoki pozostają bez zmian.
- **Uzasadnienie:** identyczne wiersze, nagłówki i format daty utrzymujemy tylko w jednym miejscu, bez dodawania nowego pliku.
- **Spodziewany efekt:** zmiana wyglądu wspólnej tabeli obejmuje obie zakładki, a odpowiedzi AJAX zachowują własny stan pusty.

## 2026-12-06: Kanoniczny URL repozytorium GitHub

- **Zmienione obszary:** odnośniki do repozytorium GitHub w README i dokumentacji kontrybucji oraz wdrożenia.
- **Co się zmieniło:** ujednolicono ścieżki repozytorium do kanonicznej pisowni `soma115/Wikikracja`, którą GitHub wskazał po przeniesieniu repozytorium.
- **Uzasadnienie:** używanie kanonicznego URL-a eliminuje komunikat o przekierowaniu przy klonowaniu i otwieraniu odnośników.
- **Spodziewany efekt:** nowe klony i linki dokumentacji odwołują się bezpośrednio do aktualnego adresu repozytorium.

## 2026-12-06: Zakres asercji ARIA linku sortowania

- **Zmienione obszary:** test aria-state linków sortowania na liście dokumentów.
- **Co się zmieniło:** test ogranicza sprawdzanie `aria-current` i braku `aria-pressed` do dwóch linków oznaczonych `data-sort-state`, zamiast całego HTML strony.
- **Uzasadnienie:** wspólny układ strony zawiera niezależny przycisk mikrofonu z poprawnym `aria-pressed`, który nie powinien wpływać na test sortowania.
- **Weryfikacja:** ukierunkowany test `BoardDetailNavigationTests.test_active_sort_link_uses_link_appropriate_aria_state`.
- **Spodziewany efekt:** test weryfikuje semantykę linków sortowania bez błędnego odrzucania dostępnych przełączników w innych częściach strony.

## 2026-12-05: Wspólne kontrole weryfikacji i link Pulsu aktywności

- **Zmienione obszary:** pulpit, runner testów, CI i dokumentacja weryfikacji.
- **Co się zmieniło:** kafelek Puls aktywności prowadzi do katalogu obywateli bez usuniętego filtra `30d`; statystyka 30-dniowa pozostaje. Lokalny runner i CI używają tego samego pełnego skanera regresji i tego samego sprawdzenia wygenerowanego CSS.
- **Uzasadnienie:** link nie przekazuje ignorowanego parametru, a zmiana zasad skanowania lub kompilacji CSS obowiązuje w obu środowiskach bez powielania implementacji.
- **Spodziewany efekt:** wynik tych kontroli nie zależy od miejsca uruchomienia; dokumentacja opisuje izolację runnera i oddzielne wymagania Playwright.

## 2026-12-05: Automatyczny pokój głosowy obywateli

- **Zmienione obszary:** lista `/obywatele/`, autoryzacja tokenu LiveKit, ustawienia środowiskowe, testy i tłumaczenie.
- **Co się zmieniło:** wspólny pokój głosowy dołącza automatycznie na każdej zalogowanej podstronie. Panel obywateli i globalny przycisk mikrofonu w górnej belce współdzielą stan, który pozostaje wyciszony podczas przejścia między stronami; przycisk pokazuje wyłącznie ikonę. Dolne przyciski nawigacyjne menu mają kompaktowe, równe pola równomiernie rozłożone w istniejącej szerokości, bez zmiany lewego wyrównania głównej nawigacji i bez poszerzania sidebaru. Wskaźnik głośnika jest bezpośrednio za imieniem i nazwiskiem. Ikony głośnika przy obywatelu i w lewym menu wskazują połączenie z pokojem głosowym, nie potwierdzają fizycznej słyszalności. Token jest krótkotrwały, ogranicza publikację do mikrofonu i nie zezwala na wysyłanie danych.
- **Uzasadnienie:** audio wieloosobowe korzysta z SFU zamiast przesyłać media przez Django Channels; obecność uczestników rozmowy nie jest mylona z 15-minutowym statusem aktywności aplikacji.
- **Konfiguracja:** `LIVEKIT_URL`, `LIVEKIT_API_KEY` i `LIVEKIT_API_SECRET` w środowisku serwera; sekret nie trafia do przeglądarki. Dźwięk korzysta z serwera LiveKit wskazanego przez konfigurację wdrożenia.
- **Weryfikacja:** pełny runner bez Playwright: Ruff, formatowanie, regression scan, UI guard, Tailwind, Django check, tłumaczenia, collectstatic, 1614 testów pytest i 344 testy Jest przechodzą. Playwright pominięty, ponieważ `.env.local` nie ma `E2E_BASE_URL`.
- **Spodziewany efekt:** po wejściu do działu obywateli użytkownik słyszy uczestników bez ręcznego dołączania, widzi czy jego mikrofon jest włączony i może go wyciszyć; brak połączenia nie wymaga ręcznego ponawiania.

## 2026-12-03: Separator argumentów po zatwierdzeniu przepisu

- **Zmienione obszary:** grupowanie argumentów w szczegółach głosowania, styl separatora i dokumentacja UI.
- **Co się zmieniło:** W zatwierdzonych przepisach argumenty nadal wyświetlają się chronologicznie; przed pierwszym dodanym po zatwierdzeniu w każdej kolumnie Za/Przeciw pojawia się dyskretna linia. Granicę wyznacza istniejący timestamp zatwierdzenia (`data_ostatniej_modyfikacji`).
- **Uzasadnienie:** Ułatwia odróżnienie argumentów historycznych od dodanych już po zatwierdzeniu, bez zmiany reguł głosowania ani schematu danych.
- **Weryfikacja:** `npm run build:css`, regression scan, UI guard oraz pełny runner: 1611 testów pytest, 343 testy Jest, Ruff, Django check, tłumaczenia i collectstatic przechodzą. Playwright nie uruchomił się, bo `.env.local` nie zawiera `E2E_BASE_URL`.
- **Spodziewany efekt:** Podział jest widoczny, ale nie dominuje nad argumentami; statusy inne niż zatwierdzony i argumenty sprzed zatwierdzenia pozostają bez separatora.

## 2026-12-03: Poprawne etapy testów widoków argumentów

- **Zmienione obszary:** konfiguracja dwóch testów widoku argumentów.
- **Co się zmieniło:** Testy edycji i kolejności argumentów tworzą decyzję w etapie Dyskusji, w którym sekcja argumentów jest widoczna; nie zmieniono reguł ani kodu produkcyjnego.
- **Uzasadnienie:** Oba testy korzystały z etapu Propozycji, w którym sekcja jest celowo ukryta, więc weryfikowały nieosiągalny stan UI.
- **Weryfikacja:** Pełny runner przechodzi: Ruff, formatowanie, regression scan, UI guard, Tailwind, Django check, kompilacja tłumaczeń, collectstatic, 1610 testów pytest i 343 testy Jest. Playwright pominięty, bo `.env.local` nie zawiera `E2E_BASE_URL`.
- **Spodziewany efekt:** Testy weryfikują renderowanie edycji i kolejności argumentów w prawidłowym stanie aplikacji.

## 2026-12-03: Argumenty dostępne po etapie propozycji

- **Zmienione obszary:** reguła dodawania argumentów, widok szczegółów, komunikat walidacyjny i testy.
- **Co się zmieniło:** argumenty można dodawać przy każdym statusie poza Propozycją, także po zatwierdzeniu lub odrzuceniu/zniesieniu. Sekcja argumentów jest widoczna we wszystkich tych statusach; dotychczasowe ograniczenia edycji i usuwania pozostają bez zmian.
- **Uzasadnienie:** argumenty powinny pozostać otwarte również dla zakończonych i zniesionych przepisów.
- **Spodziewany efekt:** propozycja nie przyjmuje argumentów, a każdy późniejszy status pozwala je dodawać i wyświetla całą sekcję Za/Przeciw.

## 2026-12-03: Ukrycie sekcji argumentów przed dyskusją

- **Zmienione obszary:** renderowanie argumentów w szczegółach głosowania oraz test widoku.
- **Co się zmieniło:** przed etapem dyskusji ukryta jest cała sekcja Za/Przeciw, w tym nagłówki i puste stany, a nie tylko formularze dodawania. Po przejściu do dyskusji sekcja pozostaje widoczna również po zakończeniu głosowania.
- **Uzasadnienie:** pusta sekcja sugerowała, że argumenty można dodawać jeszcze przed rozpoczęciem dyskusji.
- **Spodziewany efekt:** sekcja argumentów pojawia się po rozpoczęciu dyskusji, bez utraty widoczności historycznych argumentów po zakończeniu.

## 2026-12-03: Argumenty dostępne od etapu dyskusji

- **Zmienione obszary:** możliwość dodawania argumentów, maile o rozpoczęciu dyskusji i nowej propozycji, tłumaczenia oraz testy.
- **Co się zmieniło:** dodawanie argumentów jest dostępne od etapu Dyskusji i pozostaje dostępne podczas Referendum; przed tym etapem formularze są ukryte, a bezpośrednie żądania odrzucane. Edycja i usuwanie nie zmieniają zasad.
- **Uzasadnienie:** argumenty powinny być zgłaszane dopiero wtedy, gdy propozycja przejdzie z fazy zbierania podpisów do dyskusji.
- **Spodziewany efekt:** mail o przejściu do Dyskusji informuje o możliwości dodawania argumentów Za i Przeciw, a mail o nowej propozycji wskazuje czat dołączony do propozycji.

## 2026-12-03: Białe tło przezroczystych obrazów czatu

- **Zmienione obszary:** style miniaturek załączników czatu oraz powiększonego podglądu.
- **Co się zmieniło:** Dodano białe tło pod załączonymi obrazami, również w lightboxie.
- **Uzasadnienie:** Upload czatu konwertuje obrazy do WebP z zachowaniem przezroczystości, więc po wysłaniu nie można wiarygodnie rozpoznać oryginalnych PNG na podstawie rozszerzenia.
- **Weryfikacja:** `npm run build:css`, regression scan, UI guard, 343 testy Jest i `git diff --check` przechodzą. Playwright pominięty z powodu braku skonfigurowanego dedykowanego konta i serwera E2E; pełny runner zatrzymał się na Ruff format w równoległych zmianach w `glosowania/tests/test_vote_command.py` i `glosowania/views.py`.
- **Spodziewany efekt:** Przezroczyste grafiki są czytelne na białym tle w wiadomości i po powiększeniu; nieprzezroczyste obrazy zachowują dotychczasowy wygląd.

## 2026-12-03: Zastępowanie głosowań z propozycji parametrów

- **Zmienione obszary:** formularz i widok propozycji parametrów systemu, szablon oraz testy.
- **Co się zmieniło:** Dodano standardowe pole „Znosi” z walidacją numerów istniejących głosowań, umieszczone przed uzasadnieniem. Można je ustawiać przy tworzeniu i edycji; sama zmiana tego pola wystarcza do zapisania edycji, a poprzednia wartość pozostaje w wersji.
- **Uzasadnienie:** Głosowanie parametrów powinno móc zastępować wcześniejsze głosowania tak samo jak zwykłe propozycje.
- **Weryfikacja:** 69 testów widoków głosowań, Ruff, Django check, collectstatic, `build:css`, `regression_scan.py` i `ui_guard.py` przechodzą. Playwright nie był uruchamiany, ponieważ pełny runner może zmienić lokalny `.env` i czyścić `STATIC_ROOT`.
- **Spodziewany efekt:** Głosowanie parametrów może wskazywać głosowania do zastąpienia, w tym inne głosowania parametrów.

## 2026-11-30: Osobne gwiazdki wpisów kalendarza

- **Zmienione obszary:** wpisy „zmieniono” i „nadchodzące” dla wydarzeń, identyfikatory zakładek, rejestr feedu i testy.
- **Co się zmieniło:** wpis zmiany wydarzenia ma własny klucz zakładki; wpis „nadchodzące” zachowuje zakładkę wydarzenia. Starsze zakładki zmian można pobrać poza oknem feedu.
- **Uzasadnienie:** te dwa wpisy odnoszą się do tego samego wydarzenia, ale opisują inne zdarzenia i powinny mieć niezależny stan gwiazdki.
- **Weryfikacja:** testy niezależnego dodawania i usuwania gwiazdek oraz dostępności starszej zakładki zmiany.
- **Spodziewany efekt:** odznaczenie zmiany wydarzenia nie odznacza jego wpisu „nadchodzące” i odwrotnie.

## 2026-11-30: Osobne gwiazdki zgłoszeń chęci pomocy

- **Zmienione obszary:** zdarzenia głosów w aktywności, identyfikatory zakładek, prezentacja osoby pomagającej i testy.
- **Co się zmieniło:** gwiazdki wpisów „chcę pomóc” są przypisane do pojedynczego głosu zamiast całego działania; imię i nazwisko osoby pojawia się w treści zdarzenia.
- **Uzasadnienie:** odznaczenie gwiazdki jednego zgłoszenia nie powinno zmieniać zakładki działania ani innych zgłoszeń. Starsze zakładki zgłoszeń nadal można odtworzyć.
- **Weryfikacja:** testy feedu aktywności, niezależnego dodawania i usuwania gwiazdek oraz widoczności starszych zakładek; tekst używa istniejących tłumaczeń.
- **Spodziewany efekt:** każde zgłoszenie pomocy można oznaczyć oddzielnie, a osoba zgłaszająca jest wskazana w aktywności.

## 2026-11-27: Inicjały w powiadomieniu o chęci pomocy

- **Zmienione obszary:** treść powiadomienia push o zgłoszeniu pomocy przy działaniu oraz test handlera.
- **Co się zmieniło:** zamiast pełnego imienia i nazwiska helpera powiadomienie zawiera inicjały wyliczane wspólną funkcją `user_initials`.
- **Uzasadnienie:** powiadomienie push nie powinno ujawniać pełnych danych osoby zgłaszającej chęć pomocy.
- **Weryfikacja:** 97 testów powiadomień i Ruff przechodzą; test regresyjny sprawdza inicjały i brak pełnego imienia i nazwiska.
- **Spodziewany efekt:** koordynator otrzymuje powiadomienie o chętnym bez ujawnienia pełnego imienia i nazwiska na ekranie blokady.

## 2026-11-27: Skrócony czas w wąskim feedzie aktywności

- **Zmienione obszary:** timestamp w wierszach strony aktywności i test renderowania.
- **Co się zmieniło:** Na ekranach poniżej breakpointu `sm` znika cały timestamp; pełny zapis `d.m H:i` pokazuje się na większych ekranach. Gwiazdka i oko tworzą niekurczącą się grupę, która może przejść do kolejnego wiersza bez przycięcia.
- **Uzasadnienie:** Wąski wiersz feedu zawiera też tytuł, autora, status i akcje, które nie mieściły się obok pełnego timestampu.
- **Weryfikacja:** Build CSS, skan regresji, UI guard, Ruff, Django check, collectstatic, 1594 testy pytest i 343 testy Jest przeszły. Playwright pominięto, ponieważ nie ustawiono `E2E_BASE_URL`.
- **Spodziewany efekt:** Etykiety rekordów i akcje mają więcej miejsca na mobile bez utraty informacji o czasie.

## 2026-11-27: Wartość terminu wykonania w edycji działania

- **Zmienione obszary:** widżet pola terminu wykonania, test widoku edycji działania.
- **Co się zmieniło:** Pole `input type="date"` renderuje zapisaną datę w wymaganym formacie ISO `YYYY-MM-DD`.
- **Uzasadnienie:** Polski format lokalny (`DD.MM.YYYY`) jest nieprawidłową wartością dla HTML-owego pola daty, więc przeglądarka pokazywała je jako puste mimo poprawnej wartości w bazie.
- **Weryfikacja:** Test regresyjny potwierdza, że widok edycji zwraca datę w formacie wymaganym przez przeglądarkę.
- **Spodziewany efekt:** Zapisany termin wykonania jest widoczny w polu podczas edycji działania.

## 2026-11-26: Rezygnacja koordynatora zadania

- **Zmienione obszary:** rezygnacja z koordynacji, testy modułu `tasks` i dokumentacja przepływu.
- **Co się zmieniło:** po rezygnacji koordynator jest usuwany z przypisania bez automatycznego awansowania osoby głosującej „Pomogę”. Zadanie wraca do fazy propozycji; chętni mogą przejąć je samodzielnie.
- **Uzasadnienie:** koordynatora powinien wyznaczać jawny wybór osoby przejmującej działanie, nie kolejność głosów.
- **Weryfikacja:** 13 ukierunkowanych testów `TakeResignTaskTest` przeszło.
- **Spodziewany efekt:** po rezygnacji zadanie pozostaje bez koordynatora do chwili dobrowolnego przejęcia.

## 2026-11-26: Ramka podpowiedzi wzmianki na czacie

- **Zmienione obszary:** klasy wspólnego UI przycisku podpowiedzi @wzmianki.
- **Co się zmieniło:** podpowiedź użytkownika otrzymała obramowanie w kolorze tokenu `border-subtle` i zaokrąglone rogi; jawny styl ciągły nadpisuje reset `border: none` wspólnego przycisku.
- **Uzasadnienie:** podpowiedź lepiej wyróżnia się podczas wpisywania wzmianki na czacie.
- **Weryfikacja:** kompilacja CSS, skany regresji i UI oraz ukierunkowane testy Jest czatu.
- **Spodziewany efekt:** wynik podpowiedzi użytkownika ma widoczną ramkę w aktualnym motywie.

## 2026-11-25: Stała retencja dokumentów w Koszu

- **Zmienione obszary:** rejestr parametrów głosowanych, logika usuwania dokumentów, informacja w Koszu i testy.
- **Co się zmieniło:** usunięto okres usuwania dokumentów z formularzy i zmian przez referendum. Okres 180 dni jest jedną stałą używaną przez zadanie usuwające i widok Kosza; usunięto link do parametrów.
- **Uzasadnienie:** okres retencji ma być stałą zasadą systemu, a nie parametrem zmienianym w głosowaniu.
- **Dane istniejące:** pole pozostaje w modelu i migracji bez użycia, aby nie zmieniać schematu bazy bez osobnej zgody.
- **Weryfikacja:** 172 ukierunkowane testy pytest przeszły. Full runner bez pytest/Jest/Playwright zaliczył Ruff, kontrolę Django, kompilację tłumaczeń, collectstatic, regression scan i UI guard; build CSS również przeszedł. Playwright pominięto, ponieważ w `.env.local` nie ustawiono `E2E_BASE_URL`.
- **Spodziewany efekt:** wszystkie dokumenty w Koszu są usuwane po 180 dniach od ostatniej aktualizacji, a okresu nie można już zmienić przez referendum.

## 2026-11-25: Kosz na dokumenty

- **Zmienione obszary:** zakładka dokumentów, etykiety statusu, informacja o retencji, tłumaczenia i słownik ikon UI.
- **Co się zmieniło:** nazwę Archiwum zastąpiono Koszem. W Koszu wyświetlany jest czas do usunięcia liczony od ostatniej aktualizacji oraz link do parametrów systemowych, gdzie można zaproponować zmianę tej wartości.
- **Uzasadnienie:** ułatwić rozpoznanie dokumentów przeznaczonych do usunięcia i pokazać użytkownikom zasady retencji w kontekście.
- **Weryfikacja:** `npm run build:css` oraz full runner bez Playwright; Ruff, kontrola Django, kompilacja tłumaczeń, collectstatic, 1593 testy pytest, 343 testy Jest, regression scan i UI guard przeszły. Playwright pominięto, ponieważ w `.env.local` nie ustawiono `E2E_BASE_URL`.
- **Spodziewany efekt:** członkowie widzą w Koszu okres retencji i mogą przejść do parametrów, aby zaproponować jego zmianę.

## 2026-11-22: Ogólna zasada układu długich treści na mobile

- **Zmienione obszary:** zasady frontendowe w `AGENTS.md`.
- **Co się zmieniło:** dodano wskazówki, by sprawdzać kurczenie flex/grid i overflow na wąskich ekranach, układać niepasujące elementy w kolejnych wierszach, świadomie skracać lub zawijać długie treści oraz nie łamać krótkich etykiet po pojedynczych znakach.
- **Uzasadnienie:** ten sam problem z nieczytelnym układem długich treści może powtarzać się w różnych widokach.
- **Weryfikacja:** przegląd diffu i `git diff --check`.
- **Spodziewany efekt:** przyszłe zmiany UI będą od początku uwzględniać czytelny układ długiego tekstu na małych ekranach.

## 2026-11-22: Czytelny układ szybkich linków na mobile

- **Zmienione obszary:** lista szybkich linków w ustawieniach grupy i wspólny arkusz Tailwind.
- **Co się zmieniło:** tytuł, adres i akcje Edytuj/Usuń są wyświetlane w osobnych wierszach; tytuł i adres są skracane wielokropkiem zamiast zawijać pojedyncze znaki. Pełne wartości tytułu i adresu pozostają dostępne po najechaniu.
- **Uzasadnienie:** długie tytuły i adresy zwężały elementy flex do szerokości pojedynczych znaków na małym ekranie.
- **Weryfikacja:** build CSS, regression scan, UI guard, Ruff, Django check, kompilacja tłumaczeń, collectstatic, 1592 testy pytest i 343 testy Jest przeszły. Pełny runner zakończył się przed Playwright, ponieważ nie ustawiono `E2E_BASE_URL`.
- **Spodziewany efekt:** każdy szybki link pozostaje czytelny na wąskim ekranie, a długie elementy nie deformują układu.

## 2026-11-22: Kategorie reakcji w czacie

- **Zmienione obszary:** menu reakcji w pełnym i osadzonym czacie, identyfikatory reakcji i ich liczniki, słownik ikon.
- **Co się zmieniło:** zastąpiono „Ciekawe” i „Mam pytanie” siedmioma kategoriami argumentacji w rozwijanym menu; napis „Reakcje” pozostaje widoczny, gdy mieści się obok ikon, i znika, jeśli ikony lub przycisk musiałyby się zawinąć do kolejnego wiersza. Nazwę akcji zawsze zapewnia `aria-label`. W górnym wierszu Plus/Minus są po lewej, a licznik przeczytanych po prawej. Ikony wybranych reakcji i menu są w osobnym wierszu niżej i dosunięte do prawej. Autor nie może reagować na własną wiadomość, ale nadal widzi liczniki cudzych reakcji. Otwarte menu jest przenoszone poza przewijany kontener i dopasowuje położenie oraz wysokość do widoku.
- **Uzasadnienie:** umożliwić bardziej precyzyjną ocenę cudzych argumentów bez samodzielnego oceniania własnych wypowiedzi.
- **Przegląd i uproszczenia:** współdzielone dopasowanie napisu reaguje na rzeczywiste zawijanie i zmianę szerokości w obu wariantach czatu; osadzony czat ponownie wykorzystuje wyszukany element wiadomości. Dropdown przywraca pierwotne wyrównanie także bez auto-flip. Usunięto nieużywaną metodę `get_user_reactions`; payload historii wyznacza wybory użytkownika zbiorczo.
- **Dane historyczne:** istniejące reakcje `bulb` i `question` pozostają w bazie bez migracji, ale nie są już liczone ani wyświetlane.
- **Federacja:** nowe typy działają lokalnie; federacyjny kontrakt reakcji pozostaje bez zmian zgodnie z uzgodnionym zakresem.
- **Weryfikacja:** full runner (`--no-playwright --no-jest`) zaliczył Ruff, skany i guardy UI, kontrolę Django, kompilację tłumaczeń, collectstatic oraz 1590 testów pytest. Dla reguły reakcji własnych: 18 testów pytest i pełny Jest (341 testów); dla korekty położenia dropdownu: 30 testów w dwóch zestawach Jest; dla układu licznika przeczytanych: 13 testów; dla adaptacyjnego napisu: 14 testów szablonu. W końcowym przeglądzie: 36 testów pytest i 32 testy Jest. Build CSS, regression scan i UI guard przechodzą. Playwright pominięto, bo nie skonfigurowano `E2E_BASE_URL`.
- **Spodziewany efekt:** oba interfejsy czatu pokazują nowe kategorie i aktualne liczniki na żywo.

## 2026-11-22: Najnowsze zmiany przepisów na początku historii

- **Zmienione obszary:** podgląd historii przepisów i test widoku.
- **Co się zmieniło:** historia pokazuje bieżące niezapisane zmiany, a potem zapisane wersje od najnowszej do najstarszej; porównania nadal liczone są chronologicznie.
- **Uzasadnienie:** najnowsze zmiany powinny być widoczne jako pierwsze bez zmiany treści porównań między wersjami.
- **Weryfikacja:** test widoku historii przepisów.
- **Spodziewany efekt:** najświeższa zmiana znajduje się na górze podglądu, a wcześniejsze wersje są poniżej w odwrotnej kolejności.

## 2026-11-15: Skarbnik w szczegółach transakcji cyklicznej

- **Zmienione obszary:** szczegóły transakcji, zapytanie widoku, test i dokumentacja płatności.
- **Co się zmieniło:** transakcja powiązana z terminem pokazuje skarbnika terminu albo skarbnika planu jako wartość zapasową.
- **Uzasadnienie:** skarbnik planu wpływów jest przechowywany na planie, a nie kopiowany do terminu, żeby zachować dotychczasowe zasady przypomnień.
- **Weryfikacja:** test widoku transakcji powiązanej z płatnością cykliczną, `npm run build:css`, `regression_scan.py` i `ui_guard.py` przechodzą.
- **Spodziewany efekt:** skarbnik jest widoczny również na stronie szczegółów powiązanej transakcji.

## 2026-11-15: Zachowanie skarbnika w planie wpływów

- **Zmienione obszary:** walidacja formularza planu, generowanie terminów, testy i dokumentacja płatności cyklicznych.
- **Co się zmieniło:** wybór skarbnika jest zachowywany na planie wpływów i pokazywany w jego szczegółach. Skarbnik wpływu nie jest kopiowany do terminów, więc nie zmienia odbiorców przypomnień. Dodano test edycji istniejącego planu i weryfikację braku przypomnienia dla skarbnika.
- **Uzasadnienie:** pole formularza było dostępne, ale walidacja po cichu odrzucała wybór dla wpływów; potrzebne było zachowanie go jako informacji planu bez zmiany reguł powiadomień.
- **Weryfikacja:** 31 testów `bookkeeping/tests/test_payment_plans.py`, `npm run build:css`, `regression_scan.py` i `ui_guard.py` przechodzą.
- **Spodziewany efekt:** po ponownym wybraniu i zapisaniu skarbnika plan wpływów pokazuje tę osobę, a terminy i przypomnienia zachowują dotychczasowe zasady.

## 2026-11-15: Skarbnik w szczegółach planu płatności

- **Zmienione obszary:** szczegóły planu płatności i test widoku.
- **Co się zmieniło:** wiersz „Skarbnik” jest renderowany niezależnie od kierunku planu; brak przypisanej osoby wyświetla „—”. Dodano test potwierdzający pokazanie przypisanego skarbnika.
- **Uzasadnienie:** szczegóły planu powinny prezentować skarbnika również poza planami wydatków.
- **Weryfikacja:** `.venv\Scripts\python.exe scripts\run_tests.py` zaliczył lint, format, kontrole UI/Tailwind, Django check, kompilację tłumaczeń, collectstatic, 1585 testów pytest i 336 testów Jest. Playwright nie przeszedł konfiguracji logowania: dedykowane konto E2E trafiło na stronę rejestracji/onboardingu bez `#sidebar`; pozostałe 54 testy E2E nie zostały uruchomione.
- **Spodziewany efekt:** skarbnik jest widoczny w szczegółach każdego planu; pusty wybór nie powoduje błędu renderowania.

## 2026-11-14: Stabilizacja mobilnego podglądu listy pokoi

- **Zmienione obszary:** inicjalne dołączanie do pokoju w mobilnym czacie.
- **Co się zmieniło:** dwusekundowe odliczanie podglądu listy rozpoczyna się po pomyślnym dołączeniu do pokoju, a nie w trakcie oczekiwania na odpowiedź WebSocket. Nieudane dołączenie anuluje stan podglądu.
- **Uzasadnienie:** przy wolniejszym połączeniu timer kończył się przed dołączeniem do pokoju; gdy pokój stawał się aktywny, lista była już ukryta.
- **Weryfikacja:** pełny `scripts/run_tests.py` przeszedł: Ruff, kontrole UI/Tailwind, Django check, kompilację tłumaczeń, collectstatic, 1584 testy pytest, 336 testów Jest oraz 38 testów Playwright (17 pominiętych przez warunki projektów). Playwright działał na odizolowanej, tymczasowej bazie; lokalna baza i konto oczekujące na akceptację nie zostały zmienione. `npm run build:css`, `regression_scan.py` i `ui_guard.py` również przeszły.
- **Spodziewany efekt:** mobilna lista pozostaje widoczna przez pełne dwie sekundy po załadowaniu pokoju, także przy opóźnionej odpowiedzi WebSocket.

## 2026-11-12: Zawijanie długich treści na małych ekranach

- **Zmienione obszary:** wspólny arkusz Tailwind i standardy UI.
- **Co się zmieniło:** dodano globalne `overflow-wrap: anywhere` dla treści aplikacji oraz opisano wymóg zawijania długich URL-i i ciągów bez spacji.
- **Uzasadnienie:** linki i inne nieprzerywane ciągi nie mogą poszerzać widoku poza ekran w ankietach ani w pozostałych modułach.
- **Weryfikacja:** `npm run build:css`, regression scan, pełny UI guard, `git diff --check` i wszystkie 336 testów Jest przeszły. Pełny runner przeszedł Ruff, Django check, kompilację tłumaczeń, collectstatic i kontrolę świeżości Tailwinda; pytest zakończył się wynikiem 1572 zaliczonych i 1 niezaliczonym (`SurveyViewsTests.test_active_detail_shows_current_results_by_option`, brak oczekiwanego tekstu „Voters:”). Playwright pominięto, ponieważ nie skonfigurowano `E2E_BASE_URL`.
- **Spodziewany efekt:** długie treści zawijają się w dostępnej szerokości; nie są przycinane ani ukrywane.

## 2026-11-12: Wyniki ankiet według opcji

- **Zmienione obszary:** widok szczegółów ankiety, wspólny partial wyników, lista zakończonych ankiet i testy widoków ankiet.
- **Co się zmieniło:** głosujący są wyświetlani pod wybraną opcją zamiast jako lista osób z przypisanymi opcjami. Szczegóły ankiety pokazują bieżące liczby głosów, procenty i paski, a wyniki na szczegółach i liście są sortowane malejąco według popularności; formularz zachowuje dotychczasową kolejność opcji.
- **Uzasadnienie:** długie treści opcji utrudniały odczytanie wyników w układzie przypisującym opcje do osób.
- **Weryfikacja:** 42 testy `ankiety/tests/test_views.py`, Ruff, budowanie CSS, `regression_scan.py`, `ui_guard.py` i `git diff --check` przechodzą.
- **Spodziewany efekt:** popularność i osoby głosujące są czytelne bez utraty czytelności długich nazw opcji.

## 2026-11-10: Uproszczenie konfiguracji Ruff i lazy gettext

- **Zmienione obszary:** selektory lintingu Ruff i etykiety języków w ustawieniach Django.
- **Co się zmieniło:** usunięto selektory Ruff `E4`, `E7` i `E9`, które są objęte przez `E`; lokalna atrapa `gettext_lazy` została zastąpiona funkcją Django. Poprawiono też przestarzałe oczekiwanie testu usunięcia konta: głosujący z zachowanymi inicjałami jest wyświetlany inicjałami, zgodnie z istniejącą obsługą anonimowości.
- **Uzasadnienie:** ograniczyć redundantną konfigurację i zapewnić poprawne, leniwe tłumaczenie nazw języków.
- **Weryfikacja:** pełny pipeline przeszedł: Ruff, formatowanie, skany UI, build Tailwind, Django check, kompilacja tłumaczeń, collectstatic, 1567 testów pytest i 336 testów Jest. Playwright pominięto, bo nie skonfigurowano `E2E_BASE_URL`; poprawiono nieaktualne oczekiwanie testu inicjałów.
- **Spodziewany efekt:** brak zmiany zakresu reguł lintingu; nazwy języków są obsługiwane przez system tłumaczeń Django.

## 2026-11-10: Wstrzymanie rozwoju lokalnego AI

- **Zmienione obszary:** plan projektu i ten dziennik; porządkowanie dotyczyło wyłącznie prototypu AI.
- **Co się zmieniło:** na prośbę użytkownika wstrzymano dalszy development. Podczas kontroli bieżącego worktree prototypowe moduły API/klienta/testów i trasa API były już usunięte; ustawienia API w `zzz/settings.py` oraz wpisy AI w ignorowanym `.env` również nie występowały. Zachowano historyczny projekt i wyniki prób w dokumentacji. Konto `36`, dokument `34`, baza danych i katalog lokalnego stanu `~/.wikikracja-ai/` nie były usuwane.
- **Ważne ustalenia:** lokalny test rejestracji nie wymaga aliasu e-mail; konsolowy backend wystarcza dla adresu testowego. Wybrano `google/gemma-4-31b-qat` w prywatnej sieci. Syntetyczne żądanie narzędzi do tego modelu działało, natomiast pełny kontekst zwracał HTTP 400 bez uzyskania szczegółu błędu. Odczyt starych wiadomości po ID mógł zagłuszać nowe DM; sortowanie aktywnością i porcje na pokój ograniczały ten problem, ale długi backlog nadal może opóźniać najnowsze wiadomości. Użytkownik chce zachować indywidualną decyzję o odpowiedzi, z większą skłonnością do reakcji na DM i publiczne `@bot`.
- **Dane i bezpieczeństwo:** poprzednie cykle oznaczyły część wiadomości jako przeczytane; logi pokazywały `actions_considered=0` i czasem `1`, lecz nie wykonano audytu wszystkich ewentualnych zapisów. Nie przywracano kursorów ani nie zmieniano danych. Ujawniony lokalny klucz API był obrócony, a konfigurację AI usunięto z `.env`; wartość sekretu nie jest zapisana w dokumentacji.
- **Weryfikacja:** przed usunięciem prototypu 26 testów API/klienta, 10 testów głosowania, Ruff i Django check przechodziły. Po wstrzymaniu kodu tych testów już nie ma; należy je odtworzyć przy wznowieniu.
- **Spodziewany efekt:** obecne repozytorium nie udostępnia klienta ani API lokalnego AI. Można wrócić do zadania na podstawie planu i tych ustaleń, bez ponownego odkrywania ograniczeń pilota.

## 2026-11-10: Listener lokalnego klienta AI

- **Zmienione obszary:** pętla klienta `scripts/local_ai_client.py`, lokalny stan cykli, plan pilota i testy.
- **Co się zmieniło:** zwykłe uruchomienie klienta teraz synchronicznie odpytuje API co 15 sekund i nie rozpoczyna następnego cyklu, dopóki nie skończy się poprzedni. Klucz kontekstu zapobiega ponownemu wywoływaniu modelu bez zmian w wiadomościach, referendach, notatkach, modelu lub promptcie; błędy używają rosnącego odstępu ponowień. `--once` zachowuje pojedynczy cykl, `--dry-run` pozostaje jednorazowym podglądem bez zapisów.
- **Uzasadnienie:** utrzymywać nasłuch bez ręcznego restartowania, nie nakładać wolnych odpowiedzi LM Studio i nie marnować inferencji na niezmieniony kontekst.
- **Weryfikacja:** testy sprawdzają pomijanie niezmienionego kontekstu, ponowne uruchomienie modelu po zmianie notatek oraz brak zapisów w dry-run.
- **Spodziewany efekt:** klient stale nasłuchuje zdarzeń; pojedynczy proces wykonuje najwyżej jedną inferencję naraz.

## 2026-11-09: Większa responsywność na wywołanie bota

- **Zmienione obszary:** system prompt lokalnego klienta i ustalone zasady w planie pilota.
- **Co się zmieniło:** DM skierowany do bota oraz jawne `@bot` wywołanie w pokoju publicznym są opisane jako silniejszy powód do odpowiedzi. Bot nadal samodzielnie ocenia, czy ma użyteczny i bezpieczny wkład, i może wybrać brak działania.
- **Uzasadnienie:** poprawić responsywność na bezpośrednie zwroty bez wymuszania odpowiedzi na każdą wiadomość i bez zmiany autonomii.
- **Weryfikacja:** testy klienta i kontrola Ruff przechodzą.
- **Spodziewany efekt:** przy jasnym pytaniu w DM lub publicznym `@bot` Gemma częściej odpowiada albo prosi o doprecyzowanie.

## 2026-11-09: Diagnostyka Gemma 31B i rotacja klucza

- **Zmienione obszary:** ignorowany lokalny `.env`, diagnostyka błędów klienta, plan pilota.
- **Co się zmieniło:** po ujawnieniu `LOCAL_AI_API_KEY` w wiadomości wygenerowano nowy klucz i zapisano go wyłącznie w `.env` (wartość nie jest zapisana w logu). Użytkownik wybrał `google/gemma-4-31b-qat`. Syntetyczny POST bez prywatnego kontekstu i bez klucza zwrócił HTTP 200 oraz wywołanie narzędzia `note`; klient klasyfikuje teraz błędy LM Studio bez wypisywania treści błędu.
- **Uzasadnienie:** unieważnić ujawniony sekret oraz odróżnić błąd obsługi narzędzi od możliwego przekroczenia okna kontekstu.
- **Weryfikacja:** 25 testów API/klienta, Ruff i `py_compile` przechodzą. Pełny kontekst aplikacji nie był wysyłany w syntetycznym teście; poprzedni HTTP 400 nie zawierał udostępnionego szczegółowego komunikatu.
- **Spodziewany efekt:** po restarcie Django klient uwierzytelni się nowym kluczem; tryb `--dry-run` pokaże bez zapisów, czy pełny kontekst Gemmy 31B mieści się w jej oknie.

## 2026-11-09: Pierwszy cykl lokalnego AI

- **Zmienione obszary:** stan lokalnego pilota, priorytetyzacja pobierania czatu, tryb podglądu i plan testów.
- **Co się stało:** początkowo klient zużył limit 20 wiadomości na starszy pokój i pominął DM. Po poprawce read-only kontrola potwierdziła, że późniejszy cykl oznaczył najnowszą wiadomość w DM jako przeczytaną, ale nadal zwrócił 0 obsługiwanych działań; nie wysłał wiadomości, notatki ani głosu. Użytkownik potwierdził, że bot ma nadal samodzielnie decydować o odpowiedzi nawet na bezpośrednie DM. Nazwisko modelu zostało zaktualizowane przed wywołaniem LM Studio.
- **Uzasadnienie:** rozdzielić błąd dostarczania wiadomości od decyzji modelu o abstencji i nie zakładać, że brak odpowiedzi wynika z promptu.
- **Weryfikacja:** sprawdzono wyłącznie metadane wiadomości i lokalny kursor, bez odczytywania tekstu DM. Testy potwierdzają priorytetyzację aktywnych pokoi; pełna ocena odpowiedzi modelu nadal wymaga ręcznego testu.
- **Spodziewany efekt:** kolejny nowy DM trafi do modelu; `--dry-run` pozwala podejrzeć jego propozycje bez zapisów. Wiadomości już oznaczone jako przeczytane nie będą ponownie pobrane.

## 2026-11-09: Dopasowanie Gemma do LM Studio

- **Zmienione obszary:** żądanie OpenAI-compatible w `scripts/local_ai_client.py` i test klienta.
- **Co się zmieniło:** potwierdzono przez `GET /v1/models`, że LM Studio udostępnia `google/gemma-4-e2b`. Syntetyczne żądanie z `response_format=json_object` zwracało HTTP 400, a bez niego HTTP 200. Logi pokazały też odpowiedź Gemmy w formie `tool_calls`, więc klient wysyła jawne narzędzia `send_message`, `vote` i `note`, parsuje ich argumenty z allowlistą i zachowuje JSON jako alternatywną odpowiedź bez działania. Dodałem też `--dry-run` i odmowę cichego kontynuowania, jeśli LM Studio zgłosi `finish_reason=tool_calls`, ale nie zwróci danych wywołań. Później read-only analiza wykazała starvation DM przez limit wiadomości; API zwraca czas aktywności pokoju, a klient pobiera wiadomości sprawiedliwie.
- **Uzasadnienie:** zachować zgodność z załadowanym modelem bez przekazywania do LM Studio rzeczywistych wiadomości podczas diagnozy.
- **Weryfikacja:** dwa żądania użyły wyłącznie syntetycznego promptu; nie wysłano klucza ani kontekstu grupy. 24 testy API/klienta, w tym parsowanie `tool_calls`, sprawiedliwy podział wiadomości i brak zapisów w trybie podglądu, przechodzą. Pełnego cyklu klienta nie uruchomiono.
- **Spodziewany efekt:** klient może odczytać działania Gemmy jako ograniczone wywołania narzędzi i wykonać je wyłącznie po walidacji.

## 2026-11-09: Konfiguracja lokalnego pilota AI

- **Zmienione obszary:** ignorowany lokalny `.env`, walidacja adresu LM Studio, plan pilota.
- **Co się zmieniło:** skonfigurowano konto `36`, dokument notatek `34`, nazwę `google/gemma-4-e2b` i endpoint LM Studio w prywatnej sieci. Wygenerowany klucz API zapisano wyłącznie w `.env`; nie jest ujawniany ani commitowany. Potwierdzenie e-maila oznaczono zgodnie z informacją użytkownika.
- **Uzasadnienie:** przygotować lokalny test bez aliasu pocztowego i bez umieszczania sekretu w repozytorium.
- **Weryfikacja:** sprawdzono obecność i format wymaganych ustawień bez wyświetlania klucza. Nie nawiązywano połączenia z LM Studio ani nie uruchamiano cyklu AI.
- **Spodziewany efekt:** klient może łączyć się z wybranym modelem po uruchomieniu serwera aplikacji i LM Studio.

## 2026-11-09: Lokalny klient AI jako członek

- **Zmienione obszary:** nowe API pilota AI w `core`, lokalny klient LM Studio, konfiguracja środowiskowa, routing, testy oraz plan pilota.
- **Co się zmieniło:** API autoryzuje wyłącznie skonfigurowanym kluczem Bearer i przypisuje żądania do jednego skonfigurowanego aktywnego konta. Udostępnia dostępne pokoje i wiadomości, otwarte referenda, wskazany dokument grupowy, dopisywanie notatek jako escapowanego tekstu, jawne wiadomości czatu przez istniejącą usługę, głosowanie przez istniejący przepływ oraz aktualizację nazwiska modelu. Jednorazowy klient wykonuje lokalny cykl przez LM Studio, wymaga HTTPS dla zdalnego API, dopuszcza lokalny/private-network endpoint modelu, zapamiętuje kursory i próby zapisów, a kody weryfikacyjne trzyma lokalnie oddzielnie od wyborów.
- **Uzasadnienie:** umożliwić ograniczony pilotaż lokalny bez tworzenia osobnej logiki członkostwa, uprawnień czatu ani głosowania oraz bez przekazywania klucza API do modelu.
- **Weryfikacja:** 21 testów `core/test_local_ai_api.py` i 10 istniejących testów przepływu głosowania, Ruff, `py_compile` i Django check przechodzą. Nie wykonano pełnej sesji z danymi aplikacji ani zapisów przez lokalny serwer.
- **Spodziewany efekt:** po dodaniu `LOCAL_AI_ACCOUNT_ID`, `LOCAL_AI_NOTES_POST_ID` i wspólnego lokalnego `LOCAL_AI_API_KEY` do ignorowanego `.env` można uruchomić pojedynczy cykl poleceniem `.venv\Scripts\python.exe scripts\local_ai_client.py`.

## 2026-11-09: Inicjały usuniętych głosujących

- **Zmienione obszary:** rejestr uczestnictwa w głosowaniu, obsługa usunięcia konta i lista osób głosujących w wynikach referendum.
- **Co się zmieniło:** przed usunięciem konta inicjały są zapisywane przy rekordzie uczestnictwa. Lista wyników pokazuje te inicjały zamiast ogólnej etykiety; starsze rekordy bez zapisanych inicjałów zachowują dotychczasowy fallback.
- **Uzasadnienie:** użytkownik ma pozostać widoczny na liście osób, które zagłosowały, po usunięciu konta, ale bez zachowywania powiązania z kontem.
- **Weryfikacja:** 95 testów modułu `glosowania`, Ruff, kontrola Django i migracji, budowanie CSS, regression scan oraz UI guard przechodzą. Playwright nie został uruchomiony, ponieważ `.env.local` nie zawiera `E2E_BASE_URL`.
- **Spodziewany efekt:** wyniki zachowują listę uczestnictwa i pokazują inicjały usuniętych członków.

## 2026-10-28: Diagnostyka bledow usuwania kont

- **Zmienione obszary:** `obywatele.management.commands.count_citizens` oraz testy usuwania kont.
- **Co sie zmienilo:** Sprzatanie nieaktywnych kont pomija uzytkownikow z `DeletionRequest`, pozostawiajac ich wylacznie sciezce realizujacej prosbe po terminie. Bledy usuwania kont nieaktywnych i zadanych przez uzytkownika uzywaja `log.exception`, dzieki czemu logi zawieraja traceback.
- **Testy:** Dodano regresje pomijania konta z prosba oraz sprawdzenia, ze oba bledy usuwania zachowuja traceback w logu.
- **Uzasadnienie:** Jedno konto nie powinno byc probowane przez dwa niezalezne mechanizmy w tym samym przebiegu, a traceback pomoze wskazac konkretna operacje naruszajaca FK.
- **Spodziewany efekt:** Brak powtorzonej proby usuniecia konta z wnioskiem oraz latwiejsza diagnoza przyszlych bledow FK bez zmiany semantyki terminu prosby.

# 2026-11-02: Inicjaly osob w codziennym e-mailu

- **Zmienione obszary:** sekcja prosb o dolaczenie do zespolow w codziennym e-mailu oraz jej test regresji.
- **Co sie zmienilo:** zamiast pelnego imienia i nazwiska sekcja wykorzystuje istniejacy helper `user_initials`.
- **Testy:** zaktualizowano test wysylki e-maila, aby sprawdzal inicjaly i brak pelnego nazwiska.
- **Uzasadnienie:** ograniczenie ujawnianych danych osobowych w e-mailu bez dodawania nowej logiki formatowania.
- **Spodziewany efekt:** osoby chcace dolaczyc do zespolu sa identyfikowane inicjalami.

# LOG_AI

## 2026-12-07: Informacja o rozpoczęciu fazy dyskusji

- **Zmienione obszary:** opis parametrów głosowań i polskie tłumaczenie.
- **Co się zmieniło:** dodano informację, że faza dyskusji rozpoczyna się po zebraniu wymaganej liczby podpisów i upływie 2 dni od ostatniej modyfikacji propozycji.
- **Uzasadnienie:** użytkownik poprosił o doprecyzowanie zasad rozpoczęcia dyskusji na stronie `/glosowania/parameters/`.
- **Spodziewany efekt:** osoby przeglądające parametry głosowań wiedzą, kiedy rozpoczyna się faza dyskusji.

## 2026-12-07: Czytelniejszy układ parametrów głosowań

- **Zmienione obszary:** widok `/glosowania/parameters/` i polskie tłumaczenia.
- **Co się zmieniło:** zasady procesu głosowania podzielono na responsywne karty trzech etapów, aktualne parametry zebrano w osobnej karcie z czytelnymi wierszami, a akcję zmiany parametrów umieszczono pod tabelą wartości.
- **Uzasadnienie:** użytkownik poprosił o poprawę czytelności działu parametrów głosowań.
- **Spodziewany efekt:** zasady przebiegu głosowania i bieżące wartości są łatwiejsze do zeskanowania na desktopie i urządzeniach mobilnych.

## 2026-11-07: Przyszłe transakcje dla planów cyklicznych

- **Zmienione obszary:** modele i migracja bookkeeping, widoki/formularze/templates Finansów, dispatcher powiadomień, scheduler, tłumaczenia i testy.
- **Co się zmieniło:** plany są miesięczne lub roczne, a każdy wygenerowany termin tworzy planowaną `Transaction` widoczną w Transakcjach, lecz pomijaną w saldach/raportach. Propagacja uzupełnia też brakujące planowane transakcje dla terminów wygenerowanych wcześniej. Potwierdzenie płatności atomowo aktualizuje ten sam rekord do zaksięgowanej transakcji; jej usunięcie odtwarza planowaną pozycję. Lista Cykliczne pokazuje pojedynczy wpis na plan. Nieopłacone składki trafiają na początek każdego wysyłanego Daily Digest aż do zapłaty (bez osobnego e-maila, z zachowaniem push w terminie); opłaty grupy przypominają e-mailem i pushem wyłącznie jednemu skarbnikowi wybranemu w planie.
- **Uzasadnienie:** składki członkowskie i rachunki zewnętrzne wymagają wspólnego śledzenia przyszłych terminów, zaległości i potwierdzeń księgowych.
- **Weryfikacja:** wcześniejszy pełny runner zaliczył 1542 testy pytest i 328 testów Jest; po zmianie digestu i odbiorcy 58 testów bookkeeping/digest przeszło, a build CSS, regression scan, UI guard i kompilacja tłumaczeń również. Playwright nie uruchomił się, bo `.env.local` nie zawiera `E2E_BASE_URL`.
- **Spodziewany efekt:** skarbnik i członkowie widzą należności w Finansach; potwierdzenie płatności od razu ujmuje ją w transakcjach i raportach.

## 2026-11-07: Karencja po blokadzie reputacyjnej

- **Zmienione obszary:** model `Uzytkownik`, komenda `count_citizens` i testy reputacji oraz czyszczenia kont.
- **Co się zmieniło:** dodano `reputation_blocked_at`; przy utracie statusu obywatela zapisuje czas rozpoczęcia karencji, a po ponownej aktywacji znacznik jest czyszczony. Usuwanie byłych obywateli liczy okres od blokady, a istniejącym nieaktywnym byłym obywatelom przy pierwszym przebiegu przyznaje pełny okres karencji. Kandydaci, którzy nie byli wcześniej obywatelami, zachowują dotychczasową regułę opartą na `last_login`.
- **Uzasadnienie:** `last_login` może poprzedzać utratę obywatelstwa o wiele miesięcy i prowadzić do usunięcia kandydata w tym samym przebiegu schedulera.
- **Weryfikacja:** testy sprawdzają rozpoczęcie, wygaśnięcie i wyzerowanie karencji oraz zachowanie czyszczenia kandydatów.
- **Spodziewany efekt:** osoba odebrana z grupy z powodu reputacji pozostaje kandydatem przez skonfigurowany okres, niezależnie od daty logowania.

## 2026-11-07: Read/unread w ChatRoomRepository

- **Zmienione obszary:** repozytorium pokoi, usługi czatu, feed, dashboard oraz widoki aplikacji korzystających z liczników czatu.
- **Co się zmieniło:** logikę oznaczania pokoi/wiadomości, ustalania stanu seen/unread, liczników i unieważniania cache przeniesiono do `ChatRoomRepository`. Widoki używają jego synchronicznych metod; feed zachowuje osobną semantykę oznaczania wiadomości jako przeczytanej wraz z `seen_by`. Funkcje pomocnicze usunięto z `chat.services`.
- **Uzasadnienie:** repozytorium pokoi było już publiczną granicą read/unread, ale wcześniej tylko delegowało do `chat.services`.
- **Weryfikacja:** 552 ukierunkowane testy feedu, dashboardu, repozytorium i dotkniętych widoków oraz Ruff check i format check przechodzą.
- **Spodziewany efekt:** jedno źródło prawdy dla cache i zapytań unread przy zachowaniu dotychczasowych filtrów, `MessageReadBy` i `seen_by`.

## 2026-11-07: Usunięcie ChatRepository

- **Zmienione obszary:** pobieranie paczek wiadomości, serializacja zdarzeń czatu, WebSocket i testy.
- **Co się zmieniło:** `get_recent_messages_batch` i pobieranie autora przeniesiono do `ChatMessageRepository`; `build_chat_message_event` oraz helpery prezentacji wiadomości przeniesiono do `chat.serializers`. Handlerzy i consumer używają dedykowanych repozytoriów, a ogólny `ChatRepository` usunięto.
- **Uzasadnienie:** po wydzieleniu obsługi pokoi, reakcji, read receipt i trwałości wiadomości ogólna fasada nie miała już odrębnej odpowiedzialności.
- **Weryfikacja:** 154 ukierunkowane testy czatu oraz Ruff check i format check przechodzą.
- **Spodziewany efekt:** jednoznaczne granice repozytoriów i serializacji bez zmiany kolejności wiadomości, payloadów ani protokołu WebSocket.

## 2026-11-07: Potwierdzenia przeczytania w ChatRoomRepository

- **Zmienione obszary:** repozytorium pokoi, repozytorium wiadomości, obsługa komend czatu i testy.
- **Co się zmieniło:** oznaczanie pojedynczych i wielu wiadomości jako przeczytanych oraz payload listy czytających przeniesiono z `ChatRepository` do `ChatRoomRepository`. Kontrola dostępu do wiadomości została scentralizowana w repozytorium pokoi i jest współdzielona przez `ChatMessageRepository`.
- **Uzasadnienie:** wszystkie operacje read/unread są dostępne przez kanoniczne repozytorium stanu pokoju.
- **Weryfikacja:** testy repozytorium pokoi, handlerów i powiązanych usług czatu oraz Ruff.
- **Spodziewany efekt:** mniej przeplatania odpowiedzialności repozytoriów bez zmiany zapisów `MessageReadBy`, `seen_by` ani cache unread.

## 2026-11-07: Repozytorium danych reakcji czatu

- **Zmienione obszary:** odczyt i zapis głosów/reakcji, handler WebSocket, consumer i testy.
- **Co się zmieniło:** operacje bazodanowe głosów i reakcji przeniesiono z `ChatRepository` do `ChatReactionRepository`; `ChatReactionService` i konsument czatu korzystają teraz z tej warstwy. Wspólne helpery odczytu reakcji mają jedno źródło prawdy.
- **Uzasadnienie:** oddzielenie zapisu reakcji od odczytu wiadomości i potwierdzeń przeczytania domyka granicę odpowiedzialności już istniejącego serwisu reakcji.
- **Weryfikacja:** ukierunkowane testy repozytorium reakcji, handlerów, consumerów i usług czatu oraz Ruff.
- **Spodziewany efekt:** zmiana sposobu przechowywania reakcji może być testowana niezależnie od obsługi innych danych wiadomości, bez zmiany kontraktu WebSocketu.

## 2026-11-07: Repozytorium wiadomości czatu

- **Zmienione obszary:** dostęp do wiadomości, historia edycji i załączniki czatu; handler WebSocket i testy.
- **Co się zmieniło:** operacje te przeniesiono z `ChatRepository` do `ChatMessageRepository`. Handler używa nowej granicy bezpośrednio, a pozostałe operacje repozytorium korzystają ze wspólnego sprawdzania dostępu przez `ChatRoomRepository`.
- **Uzasadnienie:** oddzielenie zapisu i odczytu wiadomości od reakcji oraz stanu odczytu ogranicza zakres odpowiedzialności repozytorium.
- **Weryfikacja:** 98 ukierunkowanych testów czatu oraz Ruff check i format check przechodzą.
- **Spodziewany efekt:** łatwiejsze testowanie i rozwijanie operacji wiadomości bez zmiany zachowania WebSocketu, danych ani zasad dostępu.

## 2026-11-07: Chronologiczna kolejność argumentów w głosowaniach

- **Zmienione obszary:** widok szczegółów głosowania i test widoku.
- **Co się zmieniło:** argumenty za i przeciw są osobno wyświetlane od najstarszych do najnowszych; przy identycznym czasie utworzenia kolejność rozstrzyga ID argumentu.
- **Uzasadnienie:** najnowsze wypowiedzi powinny pojawiać się na dole, niezależnie od długości treści i liczby argumentów autora.
- **Weryfikacja:** ukierunkowany test widoku i Ruff dla zmienionych plików Pythona przechodzą.
- **Spodziewany efekt:** obie listy argumentów zachowują ten sam chronologiczny porządek, a nowe argumenty trafiają na dół.

## 2026-11-07: Wspólna konfiguracja widoków toolbaru

- **Zmienione obszary:** `core.utils`, widoki aplikacji, nawigacja i test aktywności.
- **Co się zmieniło:** `default_toolbar_views()` przeniesiono z `home.navigation` do `core.utils`; aplikacje domenowe pobierają opcje listy i siatki ze wspólnej warstwy. Test strony aktywności sprawdza, że oba przyciski nadal są renderowane.
- **Uzasadnienie:** widoki domenowe nie powinny zależeć od modułu nawigacji strony głównej tylko po wspólne dane toolbaru.
- **Weryfikacja:** Ruff, `manage.py check` oraz ukierunkowany test aktywności przechodzą.
- **Spodziewany efekt:** brak zmiany UI i preferencji użytkownika; usunięcie zależności modułów domenowych od `home.navigation`.

## 2026-11-07: Wspólne helpery prezentacji obywateli

- **Zmienione obszary:** `core.utils`, tagi szablonowe, importy w czacie i innych aplikacjach oraz testy helperów.
- **Co się zmieniło:** `user_display_name`, `user_initials` i `citizen_color_class` przeniesiono do współdzielonych `core.utils`. Tagi Django nadal rejestrują te same filtry, a konsumenci Pythona importują helpery z warstwy core zamiast z `zzz.templatetags`.
- **Uzasadnienie:** logika używana przez serializację czatu, federację i aplikacje domenowe nie powinna zależeć od modułu rejestrującego filtry szablonowe.
- **Weryfikacja:** Ruff dla zmienionych plików oraz 57 testów `zzz/tests/test_citizen_filters.py`, `chat/tests/test_serializers.py` i `chat/tests/test_federation.py` przeszły.
- **Spodziewany efekt:** bez zmian zachowania nazw, inicjałów, klas kolorów i payloadów; usunięcie zależności aplikacji od modułu tagów szablonowych.

## 2026-11-07: Sekcja uchylanych przepisów przed treścią

- **Zmienione obszary:** szczegóły przepisu i test widoku.
- **Co się zmieniło:** sekcja `znosi` została przeniesiona nad treść przepisu.
- **Weryfikacja:** test widoku sprawdza położenie sekcji uchylanych przepisów przed treścią.
- **Spodziewany efekt:** na stronie szczegółów najpierw widać przepisy uchylane przez propozycję.

## 2026-11-07: Pole uchylanych przepisów przed treścią propozycji

- **Zmienione obszary:** formularze dodawania i edycji przepisu oraz testy widoków.
- **Co się zmieniło:** pole `znosi` pojawia się po tytule i przed treścią przepisu.
- **Weryfikacja:** testy sprawdzają kolejność pól w obu formularzach.
- **Spodziewany efekt:** informacja o przepisach uchylanych jest widoczna przed edycją treści propozycji.

## 2026-11-07: Linki do przepisów uchylanych przez propozycję

- **Zmienione obszary:** widok i szablon szczegółów przepisu oraz test widoku.
- **Co się zmieniło:** numery przepisów wskazanych w `znosi` są renderowane jako linki do ich stron szczegółów.
- **Testy:** dodano regresję sprawdzającą linki dla wielu uchylanych przepisów.
- **Spodziewany efekt:** z propozycji można bezpośrednio przejść do każdego przepisu, który ma zostać uchylony.

## 2026-10-24: Usuwanie wszystkich obrazow podczas edycji czatu

- **Przyczyna:** przycisk czyszczenia podgladu usuwal istniejace obrazy tylko z DOM; nie dodawal ich nazw do listy `removed_attachments`, wiec zapis pozostawial je przy wiadomosci.
- **Zmiana:** `clearFiles()` oznacza teraz wszystkie widoczne, istniejace zalaczniki jako usuniete w aktywnym trybie edycji przed wyczyszczeniem podgladu.
- **Testy:** dodano regresje DOM API potwierdzajaca, ze czyszczenie podgladu przekazuje nazwe istniejacego obrazu do zapisu.
- **Spodziewany efekt:** przycisk usuwania wszystkich obrazow zapisuje ich usuniecie z wiadomosci.

## 2026-10-24: Stabilizacja edycji wiadomosci czatu

- **Przyczyna:** embedded chat odczytywal edytowana tresc i czas z pol `message`/`latest_timestamp`, podczas gdy serwer wysyla `text`/`timestamp`; powodowalo to wyczyszczenie tresci oraz `NaN:NaN`. Edytory nie obslugiwaly rowniez zmian zalacznikow w pelnym i osadzonym czacie.
- **Zmiana:** oba edytory synchronizuja podglady z wybranymi plikami, oznaczaja usuniete zalaczniki i wysylaja zmiany obrazow. Embedded chat aktualizuje widok z pol serwerowego payloadu, a interfejs nie nadpisuje tekstu ani czasu wartosciami brakujacymi lub niepoprawnymi. Poprawiono usuwanie koncowych pustych linii `<br>` po sanitizacji.
- **Testy:** dodano regresje backendu potwierdzajaca, ze edycja samych zalacznikow zachowuje tekst i nie zapisuje wpisu historii tekstu, test odpornosci DOM API oraz E2E dodawania i usuwania obrazu.
- **Spodziewany efekt:** obraz mozna dodac lub usunac podczas edycji w obu wariantach czatu, a tekst wiadomosci pozostaje widoczny po zapisie.

## 2026-10-21: Usuwanie HTML z powiadomień o wydarzeniach

- **Przyczyna:** powiadomienia push otrzymywały HTML z opisu wydarzenia jako zwykły tekst, przez co Windows wyświetlał tagi i encje.
- **Zmiana:** opisy i gotowe treści powiadomień są konwertowane istniejącym helperem `plain_text`, który usuwa znaczniki, dekoduje encje i zachowuje podziały `<br>`/akapitów jako nowe linie.
- **Testy:** dodano regresje dla treści przygotowanej przez scheduler oraz opisu budowanego bezpośrednio w handlerze.
- **Spodziewany efekt:** powiadomienia systemowe pokazują czytelny tekst bez HTML, z zachowanym formatowaniem wierszy.

## 2026-10-20: Kafelek mapy społeczności na pulpicie

- **Przyczyna:** pulpit nie udostępniał szybkiego podglądu istniejącej Mapy społeczności.
- **Zmiana:** dodano kafelek 1×1 w trzeciej pozycji, korzystający ze wspólnego endpointu mapy i oddalony o jeden poziom. Kliknięcie podglądu otwiera pełną mapę; kliknięcia w kontrolki i atrybucję Leaflet zachowują ich działanie. Kafelek pokazuje wyłącznie mapę z markerami — bez etykiet, popupów, list i stopki. Atrybucja dostawcy pozostała widoczna, a jej tekst zmniejszono do 10 px.
- **Weryfikacja:** testy renderowania kafelka i trybu mapy bez szczegółów, build CSS, regression scan i UI guard. Uchwyt sortowania jest zakotwiczony nad warstwami Leaflet, mapa wypełnia wysokość kafelka, a pełna mapa nie zasłania mobilnego menu.

## 2026-10-20: Poprawki błędów CI dla GitHub Pages i testu motywu

- **Przyczyna:** Jekyll interpretował wzmiankę o tagu Django `load` w tym pliku jako własny tag Liquid, a test E2E oczekiwał `dark`, chociaż aplikacja renderuje motyw ciemny jako `tokyo-night`.
- **Zmiana:** opis tagów Django nie zawiera już składni Liquid, a test przełącznika akceptuje rzeczywistą nazwę motywu.
- **Weryfikacja:** sprawdzono brak składni Liquid w logu i poprawność diffu.

## 2026-10-20: Poprawna semantyka ARIA w linkach sortowania

- **Przyczyna:** `aria-pressed` nie jest obsługiwane przez elementy `<a>`; wzorzec występował w przykładzie standardów i wspólnym toolbarze.
- **Zmiana:** aktywny link sortowania używa teraz `aria-current="true"`, a nieaktywne linki nie deklarują bieżącego elementu.
- **Weryfikacja:** sprawdzono przykład dokumentacji i wspólny partial toolbaru; test widoku potwierdza stan aktywnego sortowania, a test strony ustawień potwierdza położenie metadanych wewnątrz `<head>`.

## 2026-10-20: Ładowanie motywu z preferencji profilu

- **Przyczyna:** inicjalizacja przed renderem brała motyw wyłącznie z `localStorage`, a globalny przełącznik wysyłał do serwera `tokyo-night` zamiast zapisanego wariantu `dark`.
- **Zmiana:** dla zalogowanych użytkowników serwerowa preferencja profilu jest źródłem motywu już przed załadowaniem CSS; przełącznik zapisuje do bazy wartość zgodną z modelem. Tagi `load` Django są umieszczone wewnątrz `<head>`, żeby narzędzia HTML nie interpretowały ich jako treści przed `<!DOCTYPE html>`.
- **Weryfikacja:** test renderowania ustawień z zapisaną preferencją oraz test zapisu wariantu ciemnego.

## 2026-10-20: Tailwind skanuje tylko źródła JS aplikacji

- **Przyczyna:** glob `./**/static/**/*.js` obejmował również ignorowany katalog `static/` z wynikiem `collectstatic`. Stary, scalony plik `community-map.js` utrzymywał nieużywaną klasę `tw-bg-accent` lokalnie, ale nie w czystym CI.
- **Zmiana:** zawężono glob do `./*/static/**/*.js`, czyli źródłowych zasobów aplikacji, bez generowanego katalogu root.
- **Weryfikacja:** `npm run build:css` usuwa teraz nieużywaną klasę i daje wynik zgodny ze źródłami.

## 2026-10-20: Stały kolor zasobu na mapie

- **Przyczyna:** utility `tw-bg-success` używa `--badge-approved-color`, którego wartość różni się między motywami.
- **Zmiana:** znacznik zasobu korzysta bezpośrednio ze wspólnego, niezmiennego między motywami tokenu `--color-success`.
- **Testy:** test Jest sprawdza klasę tokenu znacznika zasobu.

## 2026-10-20: Podkład mapy zależny od motywu

- **Zmiana:** w motywie ciemnym filtrowana jest wyłącznie warstwa kafelków Leaflet; jasny motyw pozostawia oryginalny podkład. Znaczniki, kontrolki i atrybucja nie są przyciemniane. Motyw przełącza się natychmiast wraz ze zmianą atrybutu `data-theme`.
- **Testy:** kontrola renderowania mapy, build CSS, regression scan i UI guard.

## 2026-10-20: Kontrast niebieskiego znacznika osoby

- **Zmiana:** jaśniejszy niebieski `info` zastąpiono w znaczniku osoby ciemnym tokenem `citizen-color-9` i białą ikoną. Kolory partnera i zasobu pozostają bez zmian.
- **Testy:** regresja sprawdza przypisanie ciemnoniebieskiego znacznika osobie.

## 2026-10-20: Oddzielne znaczniki dla nakładających się typów

- **Zmiana:** mapa nie łączy już obywateli, partnerów i zasobów w jeden mieszany znacznik. Nakładające się ikony są rozsuwane minimalnie w pikselach bieżącego zoomu; każdy zachowuje osobny typ i popup. Po zmianie zoomu układ jest przeliczany.
- **Testy:** dodano regresję nakładających się obywatela, partnera i zasobu oraz niezmienionych pozycji dla niezachodzących punktów.

## 2026-10-20: Geokodowanie punktów miejskich i lista krajów partnera

- **Zmiana mapy:** lokalizacja z samym krajem i miastem korzysta z najlepszego wyniku geokodera dla osady; wyszukiwanie bez ulicy ogranicza liczbę wyników do jednego. Pełny adres nadal używa precyzyjnego dopasowania, a w razie braku wyniku wraca do miasta.
- **Zmiana formularza:** kraj partnera jest wybierany z katalogu krajów, domyślnie Polska; zapisane wartości ISO i nazwy są odtwarzane, a historyczne `Polska` mapuje się na `PL`.
- **Weryfikacja:** testy wyboru kraju partnera, rozpoznawania `Polska` oraz geokodowania punktu Kielc bez ulicy i numeru.

## 2026-10-20: Kraj w formularzach ludzi, zasobów i partnerów

- **Przyczyna:** profil wysyła kraj jako kod ISO, ale formularz Django inicjalizował wybór kluczem obcym (liczbą). Brak dopasowanej opcji w przeglądarce pokazywał pierwszy kraj na liście, Afganistan.
- **Zmiana:** formularze profilu i onboardingu wybierają kod kraju zapisanego w bazie (lub `PL`, gdy go nie ma). Formularze zasobów i partnerów zachowują zapisany kraj; brak kraju w nowym lub edytowanym wpisie domyślnie daje Polskę z katalogu `Country`, bez zmiany schematu ani istniejących rekordów.
- **Weryfikacja:** testy inicjalizacji i zapisu formularzy, Ruff, Django check i kontrole UI.

## 2026-10-20: Znaczniki zasobów na mapie społeczności

- **Zmiana:** mapa zbiera aktywne oferty i potrzeby z kanonicznego `resources.Entity`, gdy mają własny kraj i miasto oraz są wspólnotowe lub przypisane do aktywnego członka. Zasoby otrzymują znacznik i odnośnik do katalogu; jednostki finansowe, wpisy zamknięte i bez lokalizacji pozostają wykluczone.
- **Prywatność:** zasoby są geokodowane i opisywane wyłącznie na poziomie miasta; adres zasobu i lokalizacja właściciela nie są udostępniane. Publiczny payload nadal zawiera tylko unikalne współrzędne.
- **Diagnoza produkcji:** dopisano do instrukcji wdrożenia sposób sprawdzenia odpowiedzi endpointu i cache. Sam kod nie włącza geokodowania: przy `MAP_GEOCODING_ENABLED=False` i pustym Redisie żadne punkty nadal się nie pojawią. Zewnętrzny ruch wymaga osobnej decyzji operatora.
- **Weryfikacja:** testy mapy po stronie Django i Jest, Ruff, build CSS, skan regresji i UI guard.

## 2026-10-18: Zachowanie fokusu po wyszukiwaniu transakcji

- **Co się zmieniło:** przy wysłaniu formularza wyszukiwania Enterem zapisywana jest pozycja kursora; po załadowaniu wyników fokus i pozycja kursora wracają do pola.
- **Weryfikacja:** dodano test odtwarzania fokusu po przeładowaniu wyników.

## 2026-10-18: Wyszukiwanie transakcji po Enter z dopasowaniem OR

- **Co się zmieniło:** wyszukiwanie listy transakcji uruchamia się przez Enter. Wpisane słowa są osobnymi warunkami OR względem rodzaju, daty, partnera, kategorii, aktywa (kod, nazwa i symbol), kwoty, autora (login, imię i nazwisko) oraz notatki.
- **Weryfikacja:** dodano regresję dopasowującą dwa różne słowa do dwóch transakcji.

## 2026-10-18: Zarządzanie kategoriami bez osobnego kroku

- **Zmienione obszary:** stepper bookkeeping oraz regresja API listy kategorii.
- **Co się zmieniło:** usunięto kategorię ze steppera; zarządzanie pozostaje dostępne z listy transakcji. Poprawiono nazwę relacji reverse używaną do zliczania transakcji w API, która powodowała 500 przy pobieraniu kategorii.
- **Spodziewany efekt:** krótsza nawigacja bez utraty dotychczasowych adresów kategorii ani ich API.

## 2026-10-18: Uproszczenie filtrów listy transakcji

- **Zmienione obszary:** formularz, wyszukiwanie listy transakcji oraz testy.
- **Co się zmieniło:** wyszukiwanie dopasowuje partnera, kategorię, rodzaj, kwotę i datę. Usunięto selektor rodzaju oraz przyciski „Filtruj” i „Wyczyść”; sortowanie, kategorie i widok pozostają we wspólnym toolbarze.
- **Spodziewany efekt:** szybsze wyszukiwanie bez dodatkowych kontrolek, z polem mieszczącym się w jednym rzędzie toolbaru, gdy pozwala na to szerokość ekranu.

## 2026-10-18: Konsolidacja dokumentacji zasobów

- **Zmiana:** po zakończeniu cutoverów usunięto robocze plany zasobów i cutoverów. Trwałe reguły modelu i prywatności są w `SECURITY_EXCEPTIONS.md`, wymagania dostawców mapy oraz procedury kopii/odtworzenia w `DEPLOYMENT_INSTRUCTIONS.md`, a historię, preflight i ograniczenia rollbacku zachowują wpisy tego dziennika.
- **Zakres:** zakończone etapy zachowuje ten log; wycofane przez użytkownika propozycje nie są już listą otwartych zadań. Nie zmieniano kodu ani schematu.

## 2026-10-18: Zamknięcie planu mapy społeczności

- **Zmiana:** uznano plan mapy za wykonany i usunięto `docs/ongoing/PLAN_MAPA.md`. Zasady zakresu danych, widoczności i prywatności mapy są w `SECURITY_EXCEPTIONS.md`; konfiguracja oraz ograniczenia dostawców są w `DEPLOYMENT_INSTRUCTIONS.md`.
- **Zakres:** potwierdzono przyjęte założenia dostawców dla bieżącego MVP; przed zwiększeniem ruchu należy ponownie sprawdzić aktualne warunki usług i przewidywane użycie. Nie zmieniano kodu ani schematu.

## 2026-10-18: Ograniczenie zakresu planu zasobów

- **Zmiana zakresu:** usunięto z `PLAN_ZASOBY_UŻYTKOWNIKÓW.md` wskazane przez użytkownika, odłożone pola i funkcje. Nie zmieniano schematu ani logiki aplikacji w tym kroku.
- **Pozostały zakres:** prywatne dopasowanie aktywnych ofert do aktywnych potrzeb pozostaje wdrożone; sugestie/powiadomienia dla oferentów i przypomnienia nie należą do aktualnej wersji. Read-only audyt migracji potwierdził, że archiwum historycznych pól nie istnieje w schemacie: `0047`–`0048` przeniosły wartości i usunęły źródłowe kolumny, a `0055` usuwa `ResourceItem` bez reverse. Pełne odtworzenie wymaga backupu sprzed migracji; jego dostępności nie sprawdzano.

## 2026-10-18: Dopasowanie aktywnych ofert do potrzeb

- **Zmienione obszary:** usługa dopasowań `resources`, ekran zarządzania zasobami, częściowa karta wpisu, tłumaczenia i testy.
- **Co się zmieniło:** właściciel potrzeby widzi na ekranie zarządzania aktywne, publicznie widoczne oferty z taką samą nazwą po normalizacji Unicode, wielkości liter i białych znaków. Community-owned potrzeby są widoczne członkom; zamknięte wpisy i wpisy przypisane nieaktywnym profilom nie trafiają do sugestii. To wyłącznie lokalna sugestia — bez powiadomień.
- **Prywatność:** karta dopasowanej oferty nie pokazuje autora ani akcji zarządzania; profil aktualnie przypisanego członka pozostaje linkiem kontaktowym zgodnym z katalogiem.
- **Zakres dopasowania:** pierwsza wersja używa wyłącznie identycznej znormalizowanej nazwy. Nie stosuje dopasowania opisów, lokalizacji, promienia ani fuzzy matching.
- **Weryfikacja:** 86 testów widoków/encj/mapy/dopasowań oraz 72 testy migracji/resources/usług przechodzą. Tłumaczenia skompilowane; Ruff, Django check, `makemigrations --check`, build CSS, regression scan i UI guard przechodzą. Playwright nie był uruchamiany bez `E2E_BASE_URL`.

## 2026-10-18: Cutover PhysicalAsset i ResourceListing do Entity

- **Zmienione obszary:** fizyczny CRUD i formularz, agregacja mapy, zarządzanie ofertami/potrzebami, sygnały profilu, `LegacyEntityReference`, migracja `bookkeeping.0041`, testy i plany mapy/zasobów.
- **Co się zmieniło:** usunięto runtime modele `bookkeeping.PhysicalAsset` i `bookkeeping.ResourceListing` oraz dual-write. Fizyczne formularze i mapa korzystają wyłącznie z `Entity`; zarządzanie ofertami/potrzebami aktualizuje encje bez shadow rows. Stare URL-e i markery mapy nadal rozwiązują dawne ID przez `LegacyEntityReference`; nowe aktywa fizyczne mają trasy kanoniczne.
- **Integralność danych:** migracja dopisuje brakujące mapowania, zachowuje pełne lokalizacje i pola wpisów oraz zatrzymuje się przed usunięciem tabel przy błędnych lokalizacjach, rozbieżności danych lub osieroconych referencjach. Nie dopisuje historycznych autorów/właścicieli. `source_profile_id` przechowuje dawny profil shadow row wyłącznie na potrzeby rollbacku; bieżące przypisanie wspólnotowe pozostaje w `Entity`. Daty istniejących mapowanych encji pozostają autorytatywne, a daty niesparowanych wpisów są kopiowane.
- **Kaskada i prywatność:** `pre_delete` profilu usuwa wyłącznie przypisane mu, nie-wspólnotowe encje z legacy referencją; zasoby wspólnotowe pozostają. Mapa zachowuje dotychczasowy payload i nie pokazuje autora ani przypisania.
- **Odtworzenie:** rollback odtwarza stare wiersze oraz URL referencje bez wymyślania profilu. Jeśli historyczny profil wpisu wspólnotowego został już usunięty, pełne odtworzenie wymaga backupu SQLite. Agent nie uruchamiał migracji; później operator uruchomił `start_dev.py --full`. Read-only kontrola `db/db.sqlite3` potwierdziła zastosowanie `bookkeeping.0040`/`0041`, `resources.0007` i brak dawnych tabel. Produkcja nie była sprawdzana.
- **Weryfikacja:** 82 testy widoków, encji, mapy i migracji oraz 69 testów migracji/resources/usług przechodzą. `makemigrations --check`, Django check i Ruff przechodzą. CSS build, regression scan i UI guard przechodzą. Playwright nie był uruchamiany bez `E2E_BASE_URL`.

## 2026-10-17: Cutover finansów z Asset do Entity

- **Zmienione obszary:** model transakcji i formularze, CRUD jednostek finansowych, raporty/salda, feed/powiadomienia, seed demo, testy i migracja `bookkeeping.0040`.
- **Co się zmieniło:** `Transaction.entity` jest jedynym wymaganym FK, a `bookkeeping.Asset` nie istnieje już w modelu runtime. Migracja usuwa tabelę shadow oraz stary FK po preflight zgodności kodu, nazwy, symbolu, precyzji, waluty, domyślności i mapowań transakcji.
- **Bezpieczeństwo danych i kompatybilność:** preflight wymaga dokładnie jednego mapowania każdej jednostki legacy do finansowej encji oraz zgodności `Transaction.entity` z jednostką wynikającą ze starego FK `asset`; brak lub konflikt zatrzymuje migrację przed zmianą schematu, bez automatycznego rozstrzygania ani nadpisywania danych. Kwoty i istniejące transakcje pozostają niezmienione. Migracja wstecz odtwarza shadow rows i FK z zachowaniem PK; nowe encje otrzymują mapowane legacy ID. Stare URL-e nadal rozwiązują istniejące ID przez `LegacyEntityReference`; nowe jednostki mają kanoniczne URL-e encji. Agent nie uruchamiał migracji; późniejszy read-only odczyt po `start_dev.py --full` potwierdził `bookkeeping.0040` w lokalnym `db/db.sqlite3`; produkcja nie była sprawdzana.
- **Pozostałe reguły finansowe:** transakcja nadal chroni używaną jednostkę przez `PROTECT`; zapis odrzuca encję niefinansową; kod, waluta, precyzja i pojedyncza jednostka domyślna pozostają w `resources.Entity`.
- **Weryfikacja:** 32 testy migracji `bookkeeping/resources`, 100 testów modeli/usług/widoków bookkeeping i 163 testy cross-cutting przeszły. `makemigrations --check`, Django check, Ruff check/format, kompilacja tłumaczeń, build CSS, regression scan i UI guard przeszły.

## 2026-10-17: Wspólne wyszukiwanie encji zasobów

- **Zmienione obszary:** katalog `/bookkeeping/resource/`, współdzielona usługa zapytań `resources`, filtry UI oraz testy.
- **Co się zmieniło:** katalog może przeszukiwać encje finansowe, fizyczne i oferty/potrzeby po typie, nazwie/opisie, mieście/kraju/województwie, stanie i zakresie przypisania. Domyślny widok ofert i potrzeb pozostaje zgodny wstecznie.
- **Prywatność i uprawnienia:** wyniki fizyczne pokazują wyłącznie miasto i kraj, nigdy ulicę ani numer domu; autor nie jest ujawniany. Zamknięte oferty/potrzeby widzi wyłącznie osoba uprawniona do zarządzania nimi. Sugestie nazw pozostają ograniczone do typów zasobów.
- **Weryfikacja:** 54 testy `bookkeeping.tests.test_views`, testy Jest wyszukiwarki, Django check, Ruff, kompilacja polskich tłumaczeń, build CSS, regression scan i UI guard przechodzą.
- **Spodziewany efekt:** jeden katalog umożliwia wspólne wyszukiwanie typów `resources.Entity` bez dublowania modeli ani ujawniania szczegółowych lokalizacji.

## 2026-10-17: Katalog i CRUD zasobów na Entity

- **Zmienione obszary:** katalog publiczny, zarządzanie zasobami, filtry lokalizacji i właściciela oraz akcje archiwizacji/usuwania.
- **Co się zmieniło:** Katalog i nowy CRUD czytają/zapisują `resources.Entity`; formularz pozwala autorowi wybrać aktywnego członka albo całą wspólnotę. Publiczne filtrowanie nadal rozdziela oferty od potrzeb i respektuje lokalizację przypisanego członka.
- **Kompatybilność:** Stare URL-e `bookkeeping:resource_*` rozwiązują legacy PK przez `LegacyEntityReference`. Historyczne wpisy `ResourceListing` są synchronizowane; usunięcie starego wpisu/profilu usuwa jego encję członkowską, a zasób wspólnotowy pozostaje.
- **Uprawnienia:** Autor i przypisany członek mogą zarządzać treścią; przypisanie może zmieniać autor, a przy historycznym wpisie bez autora — dotychczasowy właściciel. Zasób wspólnotowy może zarządzać aktywny członek instancji.
- **Weryfikacja:** Przeszło 128 testów bookkeeping/resources/dashboard; Ruff, Django check i kontrola migracji przechodzą. CSS build, regression scan i UI guard przechodzą.
- **Zakres przejściowy:** `ResourceListing` pozostaje jako adapter dla starych rekordów i URL-i; wspólne wyszukiwanie wszystkich typów `Entity` oraz usunięcie modeli legacy są kolejnymi etapami.

## 2026-10-17: Synchronizacja ResourceListing z Entity

- **Zmienione obszary:** zapis ofert/potrzeb, archiwizacja, usuwanie wpisów oraz usuwanie profilu.
- **Co się zmieniło:** Dotychczasowe tworzenie, edycja i zamykanie `ResourceListing` aktualizują również przypisaną `Entity`; nowe wpisy dostają autora, a bieżący profil jest przypisaniem. Autor skopiowanych historycznych rekordów nadal pozostaje nieznany.
- **Usuwanie:** Odbiornik `post_delete` usuwa encję legacy, gdy źródłowy wpis znika — także przy kaskadowym usunięciu profilu — zachowując dotychczasowy `on_delete=CASCADE`.
- **Zakres przejściowy:** Katalog i formularze nadal czytają `ResourceListing`; pełne przełączenie widoczności, transferu przypisania do członka/społeczności i starych URL-i pozostaje następnym etapem.
- **Weryfikacja:** 124 testy bookkeeping/resources/dashboard przechodzą; Ruff, Django check i kontrola migracji przechodzą.

## 2026-10-17: CRUD jednostek finansowych przez Entity

- **Zmienione obszary:** formularz, lista, szczegóły, aktualizacja i usuwanie jednostek finansowych.
- **Co się zmieniło:** Lista oraz formularze tworzenia i edycji pracują na `resources.Entity`. Stare ścieżki URL przyjmują legacy PK i odnajdują encję przez `LegacyEntityReference`.
- **Zgodność:** Przy tworzeniu i edycji utrzymywany jest shadow `bookkeeping.Asset`, potrzebny jeszcze dla legacy FK transakcji i starych adresów. Usunięcie pod starym URL usuwa shadow i encję atomowo; używane jednostki nadal chroni `PROTECT`.
- **Weryfikacja:** 123 testy bookkeeping/resources/dashboard przechodzą; Ruff, Django check i kontrola migracji przechodzą. CSS build, regression scan i UI guard przechodzą.
- **Zakres przejściowy:** Model `Asset` i `Transaction.asset` pozostają do czasu końcowego audytu dual-write, relacji i kompatybilnych URL-i.

## 2026-10-17: Odczyt finansów przez Entity

- **Zmienione obszary:** formularz transakcji, agregacje sald i raportów, pulpit, feed oraz prezentacja transakcji.
- **Co się zmieniło:** Formularz wybiera `Entity`, a salda, pivot raportu, pulpit, feed i widoki transakcji czytają dane finansowe z tego samego modelu. Zapis mapuje wybraną encję z powrotem na stare `Asset` przez `LegacyEntityReference`, dzięki czemu dotychczasowy FK pozostaje spójny.
- **Zachowana semantyka:** Nie zmieniono sumowania wpływów/wydatków, filtrów, sortowania jednostki domyślnej, dokładności kwot ani ochrony przed usuwaniem aktywa użytego w transakcji.
- **Weryfikacja:** 102 testy dotkniętych modeli, usług, widoków, dashboardu i migracji przechodzą; Ruff, Django check, kontrola migracji, build CSS, regression scan i UI guard przechodzą.
- **Zakres przejściowy:** Legacy `Transaction.asset` i zarządzanie `bookkeeping.Asset` pozostają dla zgodności. Ich usunięcie wymaga osobnego końcowego cutoveru.

## 2026-10-17: Dual-write aktywów finansowych i transakcji

- **Zmienione obszary:** synchronizacja finansowego `Asset`, zapis `Transaction` i testy CRUD/finansów.
- **Co się zmieniło:** CRUD jednostek finansowych synchronizuje `Entity` przy tworzeniu, edycji i usuwaniu. Zapis `Transaction` ustawia nowe `entity_id` na podstawie legacy `asset`, również dla transakcji tworzonych przez dotychczasowy interfejs.
- **Ochrona zgodności:** Stary FK `Transaction.asset`, formularze, raporty i usługi pozostają aktywne; transakcje nadal chronią używaną jednostkę. Ustawienie domyślne jest synchronizowane z zachowaniem istniejącej reguły pojedynczej jednostki.
- **Weryfikacja:** 116 testów wybranych z modeli, usług, widoków i migracji przechodzi; Django check, kontrola migracji i Ruff przechodzą.
- **Spodziewany efekt:** Nowe i edytowane dane finansowe są gotowe do późniejszego odczytu z `Entity`, bez jednoczesnego przełączania raportów i rozliczeń.

## 2026-10-17: Wstępne powiązanie transakcji z Entity

- **Zmienione obszary:** model `Transaction`, migracje `bookkeeping.0038`–`0039` i testy migracji.
- **Co się zmieniło:** Dodano nullable FK `Transaction.entity` do finansowej encji i jednorazowo wypełniono go przez mapowanie starego `Asset`/PK. Migracja zatrzymuje się, jeśli nie potrafi znaleźć encji dla któregokolwiek aktywa transakcji.
- **Bezpieczeństwo finansów:** Istniejący FK `Transaction.asset`, kwoty i zachowanie dotychczasowych usług pozostają bez zmian. Migracja odwrotna czyści wyłącznie nowe powiązanie.
- **Zakres przejściowy:** Dotychczasowy kod tworzący transakcje jeszcze nie uzupełnia `entity`; trzeba wdrożyć dual-write albo przełączyć formularze i usługi przed uczynieniem pola wymaganym.
- **Weryfikacja:** 26 testów dotkniętych migracji i encji przechodzi, w tym brak mapowania, rollback, zachowanie kwoty i starego FK; Ruff, Django check i kontrola migracji przechodzą.
- **Spodziewany efekt:** Każda istniejąca transakcja ma sprawdzalne powiązanie z Entity, bez odcięcia aktualnej ścieżki finansowej.

## 2026-10-17: Kopia finansowych Asset do Entity

- **Zmienione obszary:** ograniczenia unikalności zasobów, migracja finansowych `Asset` oraz testy danych i relacji.
- **Co się zmieniło:** Jednostki finansowe są kopiowane do `resources.Entity` z kodem, nazwą, symbolem, precyzją, flagą waluty i ustawieniem domyślnym. Mapowanie starego modelu/PK rozróżnia ich identyfikatory od zasobów i aktywów fizycznych.
- **Bezpieczeństwo finansów:** Transakcje nadal wskazują starą tabelę `Asset`; migracja ich nie przepisuje ani nie usuwa danych źródłowych. Test potwierdza zachowanie relacji i kwoty.
- **Zakres przejściowy:** Formularze, raporty i usługi finansowe nadal używają `bookkeeping.Asset`. Przełączenie klucza `Transaction.asset` pozostaje osobnym etapem.
- **Weryfikacja:** 21 testów `resources` przechodzi, w tym trzy migracje danych w przód/wstecz; Ruff, Django check i kontrola migracji przechodzą.
- **Spodziewany efekt:** Dane wszystkich trzech starych modeli mają addytywne kopie w `Entity`; dotychczasowe CRUD i rozliczenia działają bez zmian.

## 2026-10-17: Kopia ResourceListing do Entity

- **Zmienione obszary:** ograniczenia unikalności encji, migracja `bookkeeping.ResourceListing` oraz testy migracji.
- **Co się zmieniło:** Istniejące wpisy ofert/potrzeb są kopiowane do `resources.Entity` z typem, opisem, statusem zamknięcia, datami i bieżącym profilem jako przypisanym członkiem. Mapowanie modelu/PK zachowuje tożsamość źródła; historyczny autor pozostaje nieznany.
- **Integralność:** Unikalność nazwy bez rozróżniania wielkości liter obowiązuje w obrębie przypisanego członka i typu, a dla współwłasności społeczności — w obrębie typu. Migracja zachowuje tabelę źródłową i jest odwracalna.
- **Zakres przejściowy:** Katalog i CRUD nadal używają `ResourceListing`; kopia `Entity` nie jest jeszcze udostępniana jako druga lista. Przed cutoverem trzeba synchronizować zmiany legacy oraz zachować dotychczasowe usuwanie wpisów przy usunięciu profilu.
- **Weryfikacja:** 19 testów `resources` przechodzi, w tym migracje fizycznych aktywów i wpisów w przód/wstecz; Ruff i kontrola migracji przechodzą.
- **Spodziewany efekt:** Dane ofert i potrzeb mają kopię w wspólnym modelu, bez zmiany aktualnego katalogu ani polityki usuwania kont.

## 2026-10-17: Cutover fizycznych aktywów i mapy

- **Zmienione obszary:** formularz i widoki fizycznych aktywów, synchronizacja `resources.Entity`, agregacja mapy, tłumaczenia i testy.
- **Co się zmieniło:** Nowe fizyczne aktywo zapisuje równolegle stary rekord i encję z autorem oraz jawnym przypisaniem do aktywnego członka albo całej społeczności w jednej transakcji. Aktualizacja synchronizuje pola lokalizacji; przypisanie może zmienić tylko autor encji.
- **Mapa:** Rekordy z mapowaniem są renderowane z `Entity`; rekordy legacy bez mapowania pozostają fallbackiem. Link do szczegółów nadal korzysta ze starego PK, a autor i przypisanie nie trafiają do payloadu.
- **Zakres przejściowy:** Stara tabela nie została usunięta. Zwykli zalogowani zachowują dotychczasową edycję pól aktywa, ale pola przypisania nie są dostępne osobom innym niż autor.
- **Weryfikacja:** 36 wybranych testów dotkniętych modułów, Django check, kontrola migracji, Ruff, build CSS, regression scan, UI guard i kompilacja tłumaczeń przeszły.
- **Spodziewany efekt:** Mapa i nowe zapisy korzystają z `Entity`, stare linki i rekordy bez mapowania nadal działają, a przyszłe odcięcie tabeli legacy pozostaje osobnym etapem.

## 2026-10-17: Migracja fizycznych aktywów do Entity

- **Zmienione obszary:** model mapowania `resources.LegacyEntityReference`, migracja danych oraz testy migracji.
- **Co się zmieniło:** Istniejące `bookkeeping.PhysicalAsset` są kopiowane do `resources.Entity` typu `physical_asset` wraz z krajem i pełnymi polami adresowymi. Mapowanie `(model źródłowy, PK)` zachowuje identyfikator potrzebny do kompatybilności; stary rekord pozostaje bez zmian.
- **Integralność danych:** Migracja zatrzymuje się na pustej miejscowości zamiast tworzyć niewalidowalną encję. Nie przypisuje historycznych autora ani właściciela; migracja odwrotna usuwa wyłącznie skopiowane encje.
- **Bezpieczne przełączenie:** Mapa nadal czyta `PhysicalAsset`, ponieważ bieżące formularze zapisują stary model i nie zbierają autora ani przypisania. Przełączenie źródła mapy nastąpi po dostosowaniu zapisu, by nowe i edytowane obiekty nie znikały ani nie miały wymyślonej własności.
- **Weryfikacja:** 15 testów `resources` przechodzi, w tym migracja w przód/wstecz i kolizje PK między modelami; Ruff, kontrola migracji i `git diff --check` przechodzą.
- **Spodziewany efekt:** Dane fizycznych aktywów mają bezpieczną kopię w nowym modelu, bez zmiany obecnego UI, mapy ani tabel źródłowych.

## 2026-10-17: Pierwszy etap wspólnego modelu Entity

- **Zmienione obszary:** nowa aplikacja `resources`, konfiguracja Django i test discovery.
- **Co się zmieniło:** Dodano `resources.Entity` z typami finansowym, fizycznym i ofertowo-potrzebowym, autorem, przypisaniem członkowi lub całej społeczności oraz walidacją pól specyficznych dla typów. Własność wspólnotowa jest flagą instancji, nie rekordem `auth.Group`; usunięcie przypisanego profilu nie usuwa encji.
- **Integralność finansów:** Zachowano kod, symbol, jednostkę domyślną i jej zachowanie awaryjne (najstarsza jednostka). Ograniczenia bazy pilnują pojedynczej jednostki domyślnej, poprawnego przypisania i wymaganej lokalizacji aktywa fizycznego.
- **Zakres migracji:** Utworzono wyłącznie nową tabelę. Stare modele, dane, transakcje, raporty i mapa pozostają nietknięte do kolejnych etapów.
- **Weryfikacja:** 12 testów `resources` przechodzi; Django check, Ruff, kontrola migracji (`makemigrations --check --dry-run`) i `git diff --check` przechodzą.
- **Spodziewany efekt:** Istnieje przetestowany fundament pod etapowe przenoszenie danych i konsumentów bez zmiany bieżącego zachowania aplikacji.

## 2026-10-17: Zmiana etykiety modułu w menu

- **Zmienione obszary:** główna nawigacja.
- **Co się zmieniło:** Etykieta pozycji prowadzącej do modułu rozliczeń używa teraz istniejącego tłumaczenia `Resources` („Zasoby”) zamiast `Finance`.
- **Spodziewany efekt:** Menu główne i bieżąca nazwa modułu pokazują „Zasoby”; adres i działanie linku pozostają bez zmian.

## 2026-10-17: Naprawa uwierzytelniania kafelków mapy

- **Przyczyna:** Stadia zwracała 401, a OSM blokował kafelki. Django używa globalnej polityki `same-origin`, więc przeglądarka pomijała Referer przy żądaniach międzydomenowych.
- **Zmiana:** Warstwa Leaflet ustawia `referrerPolicy: 'origin'` tylko dla obrazów kafelków. Dostawca otrzymuje origin strony (host/port), bez ścieżki ani query; globalne ustawienia bezpieczeństwa pozostają niezmienione. W `DEBUG=True` domyślnie używamy Stadia Alidade Smooth (dopuszczone keyless na localhost); produkcja zachowuje domyślny OSM. URL i atrybucja są konfigurowalne.
- **Weryfikacja:** Ustawienia wyboru providera sprawdzono w odizolowanych procesach dla `DEBUG=True` i `False`; test Jest sprawdza politykę Referer warstwy. Nie wykonywano żądań kafelków ani geokodera.

## 2026-10-17: Integracja Leaflet i mapy społeczności

- **Zmienione obszary:** widoki/routes mapy, stepper obywateli, Leaflet/webpack-free CSS build, geokodowanie, konfiguracja providerów, Docker, szablony oraz testy.
- **Co się zmieniło:** Dodano publiczną stronę `/obywatele/mapa/` i endpoint danych. Strona członka używa steppera; strona gościa nie zawiera steppera ani danych o typach. Punkty gościa są nieklikalne i zawierają wyłącznie unikalne współrzędne; widok aktywnego użytkownika pokazuje grupowane typy, popupy i listę nieoznaczonych lokalizacji. Leaflet jest lokalnym assetem bundlowanym w Tailwind; mapa używa konfigurowalnych kafelków HTTPS i widocznej atrybucji OSM.
- **Geokodowanie:** Nominatim dostaje wyłącznie kraj, miasto oraz opcjonalnie ulicę/numer domu; adres szczegółowy jest uznawany tylko po dokładnym dopasowaniu, w innym razie używany jest punkt miasta. Cache przechowuje sukces przez 30 dni, błąd przez 15 minut, a współdzielony limiter wymusza 1,1 s między żądaniami. Goście korzystają tylko z cache; `MAP_GEOCODING_ENABLED` jest domyślnie `False`, dopóki nie potwierdzimy ruchu i liczby lokalizacji.
- **Warunki dostawcy:** Sprawdzono oficjalną politykę kafelków OSM i Nominatim; nie wykonano żądań geokodera ani kafelków. Przed włączeniem geokodowania trzeba jeszcze ocenić przewidywaną liczbę zapytań.
- **Weryfikacja:** 14 testów Django mapy/adresu i 3 testy Jest, Django check, kontrola migracji, collectstatic do katalogu tymczasowego, Ruff, kompilacja tłumaczeń, build CSS, regression scan i UI guard przeszły. Playwright nie był uruchamiany, bo pełny runner modyfikuje `.env` i wykonuje `collectstatic --clear`.
- **Uwaga o zależnościach:** `npm install leaflet` zgłosił 32 wysokie podatności w całym drzewie npm; nie uruchamiano automatycznego upgrade'u zależności poza zakresem mapy.
- **Spodziewany efekt:** Mapa działa bez ujawniania danych lokalizacyjnych gościom poza współrzędnymi; ruch geokodera pozostaje wyłączony do chwili potwierdzenia skali.

## 2026-10-17: Poprawa semantyki list adresowych w szczegółach

- **Zmienione obszary:** szablony szczegółów obywatela, partnera i aktywa fizycznego.
- **Co się zmieniło:** Listy `<dl>` są renderowane bez białych znaków między elementami; warunek aktywnego konta znajduje się wewnątrz wartości `<dd>`, a nie bezpośrednio w `<dl>`. Nieaktywni użytkownicy widzą kreskę zamiast numeru mieszkania.
- **Weryfikacja:** Cztery testy widoków szczegółów, build CSS, UI guard i regression scan przeszły.
- **Pozostałe ostrzeżenia:** Ostrzeżenia Edge Tools z `home.html` dotyczą surowych bloków Django wewnątrz list; ten plik nie został zmieniony.

## 2026-10-17: Agregacja lokalizacji mapy i adresy szczegółów

- **Zmienione obszary:** szczegóły profilu obywatela, nowy serwis `obywatele.map_data`, testy i checklistę planu mapy.
- **Co się zmieniło:** Szczegóły profilu pokazują kraj, ulicę i numer domu; numer mieszkania jest widoczny tylko dla aktywnego konta. Serwis zbiera dozwolone pola aktywnych obywateli, partnerów i aktywów fizycznych, dokładnie normalizuje kraj partnera oraz normalizuje miasto wyłącznie do porównań. Budowniczy payloadu oddziela gościnne unikalne współrzędne od grupowanych markerów i nieoznaczonych wpisów dla aktywnych użytkowników.
- **Granice zakresu:** Geokoder nie jest jeszcze podłączony, a payload nie jest wystawiony przez trasę mapy. Funkcja przyjmuje resolver współrzędnych, co pozwala testować prywatność i grupowanie bez połączeń sieciowych. Nie wyszukiwano ani nie wywoływano publicznego Nominatim.
- **Weryfikacja:** 3 testy agregacji/payloadu oraz 2 testy szczegółów adresu przeszły; wcześniej przeszło 88 testów bookkeeping. Django check, kontrola migracji, Ruff, build CSS, regression scan i UI guard przeszły.
- **Spodziewany efekt:** Kolejna warstwa mapy otrzymuje małe, allowlistowane rekordy z ustalonym podziałem gość/członek i bez kontaktów ani danych finansowych.

## 2026-10-17: Model danych i CRUD aktywów fizycznych mapy

- **Zmienione obszary:** modele i migracja `bookkeeping`, formularze partnera i aktywa fizycznego, widoki, routing, stepper, szablony, testy oraz plan mapy.
- **Co się zmieniło:** Dodano odrębny `PhysicalAsset` z wymaganym krajem i miastem oraz opcjonalnym adresem szczegółowym, wraz z listą, stroną szczegółów, tworzeniem i edycją. `Partner` otrzymał analogiczne pola ulicy, numeru domu i mieszkania; dotychczasowy tekst `Partner.address` pozostaje bez zmian i nie jest automatycznie parsowany. Szczegóły obywatela pokazują teraz kraj i adres strukturalny, a numer mieszkania tylko przy aktywnym koncie.
- **Dostęp i separacja:** Widoki fizycznych aktywów korzystają z istniejących uprawnień bookkeeping. Numer mieszkania pokazuje się wyłącznie aktywnemu użytkownikowi. Finansowy model `Asset` oraz transakcje nie zostały zmienione.
- **Weryfikacja:** 88 testów bookkeeping, Ruff check/format, Django check, kontrola spójności migracji, kompilacja tłumaczeń, build CSS, regression scan i UI guard przeszły.
- **Spodziewany efekt:** Partnerzy i fizyczne aktywa mogą przechowywać dane lokalizacyjne potrzebne do późniejszej agregacji mapy bez mieszania nieruchomości z jednostkami finansowymi.

## 2026-10-17: Start realizacji planu mapy — lokalizacja profilu

- **Zmienione obszary:** model i migracja profilu obywatela, katalog krajów, formularze i szablony ustawień/onboardingu/zaproszeń/edycji kandydata, dokumentacja onboardingu, testy oraz plan mapy.
- **Co się zmieniło:** Profil przechowuje kraj z katalogu `Country` (domyślnie Polska) oraz opcjonalną ulicę, numer domu i numer mieszkania. Migracja uzupełnia kraje istniejących profili na podstawie regionu albo przypisuje Polskę oraz zasila katalog kodami ISO z `pycountry`. Formularze ustawień, onboardingu i zaproszenia zapisują te pola; wybór regionu pozostaje opcjonalny i ograniczony do kraju profilu.
- **Granice zakresu:** Nie dodano jeszcze modelu fizycznych aktywów, pól lokalizacji partnerów, geokodowania, publicznego API ani widoku mapy. Adres profilu nie jest na tym etapie ujawniany w widokach publicznych.
- **Weryfikacja:** 27 wybranych testów widoków/formularzy przeszło. Ruff check/format, Django check, kontrola spójności migracji, kompilacja tłumaczeń, build CSS, regression scan i UI guard przeszły.
- **Spodziewany efekt:** Dane profilu mają spójne źródło kraju i miejsce na szczegóły adresowe, potrzebne do dalszej agregacji mapy, bez łączenia kraju lokalizacji z `phone_country`.

## 2026-10-17: Akceptacja obywateli na aktywnej liście

- **Zmienione obszary:** przygotowanie danych w widoku obywateli, lista i siatka aktywnych użytkowników, testy i tłumaczenia.
- **Co się zmieniło:** Lista zbiorczo odczytuje ocenę bieżącego użytkownika dla aktywnych obywateli i pokazuje wspólny badge akceptacji, sprzeciwu lub neutralnego stosunku. Odczyt nie tworzy ani nie zmienia ocen, a ich wartość jest interpretowana po znaku.
- **Testy:** Dodano test stanów dodatniego, ujemnego i neutralnego, w tym braku własnej oceny.
- **Spodziewany efekt:** Na liście aktywnych obywateli użytkownik widzi swoją ocenę w obu układach, bez wpływu na reputację lub logikę członkostwa.

## 2026-10-17: Poprawki po przeglądzie katalogu zasobów

- **Zmienione obszary:** filtrowanie i paginacja katalogu `bookkeeping`, karta zarządzania, testy widoków, plan zasobów oraz wygenerowany CSS.
- **Co się zmieniło:** Filtr `profile` odrzuca niepoprawne i przekraczające zakres identyfikatory zamiast kończyć żądanie błędem 500. Liczniki ofert i potrzeb dotyczą całego filtrowanego zbioru, a na stronach bez danego rodzaju wpisu nie pojawia się fałszywy komunikat o braku wyników. Akcje wpisu zawijają się i przechodzą pod opisem na małym ekranie; puste sekcje używają neutralnego tekstu o braku wpisów.
- **Decyzja produktowa:** Sam filtr miejscowości nadal pokazuje także osoby bez żadnej oferty lub potrzeby, w oddzielnej sekcji. Zachowanie jest potwierdzone testem i opisane w planie.
- **Weryfikacja:** 15 testów `ResourceListingViewTests`, Ruff check/format, build CSS, regression scan, UI guard i `git diff --check` przeszły. Nie uruchamiano ponownie pełnego runnera; ostatnio zatrzymał się na niezwiązanym teście `board`, więc Playwright pozostaje niesprawdzony.
- **Spodziewany efekt:** Katalog nie kończy się błędem na błędnym filtrze, poprawnie opisuje wielostronicowe wyniki i jest czytelniejszy na telefonach bez zmiany widoczności osób filtrowanych po mieście.

## 2026-10-17: Ręczne zamykanie wpisów zasobów

- **Zmienione obszary:** model i migracja `bookkeeping.ResourceListing`, widoki oraz formularz zarządzania, testy i plan zasobów.
- **Co się zmieniło:** Dodano `is_closed`, domyślnie `False`; właściciel może zamknąć lub przywrócić wpis. Katalog pokazuje tylko aktywne wpisy, a strona zarządzania rozdziela aktywne i zamknięte. Zamknięcie nie usuwa danych i nie wygasa automatycznie.
- **Bezpieczeństwo i dane:** Tylko właściciel może zamykać, przywracać, edytować i usuwać wpis. Migracja `bookkeeping.0036` zachowuje dotychczasowe wpisy jako aktywne.
- **Weryfikacja:** 35 testów dotkniętych widoków, migracji, dashboardu i profilu przeszło. CSS build, regression scan, UI guard, Ruff, Django check, kompilacja tłumaczeń i collectstatic przeszły. Pełny pytest: 1356 testów przeszło, jeden niezwiązany test `tests/test_board.py::test_system_post_visible_to_authenticated_users_regardless_of_author_or_private_flag` zawiódł (302 zamiast 404). Playwright nie został uruchomiony, bo runner zatrzymał się na tym błędzie; `E2E_BASE_URL` nie jest skonfigurowany.
- **Spodziewany efekt:** Właściciel może wycofać nieaktualną ofertę z katalogu bez kasowania jej i przywrócić ją później.

## 2026-10-17: Przeniesienie ofert i potrzeb użytkowników do bookkeeping

- **Zmienione obszary:** modele i migracje `bookkeeping`/`obywatele`, katalog oraz formularz zasobów, ustawienia profilu, lista i szczegóły obywateli, nawigacja, dashboard, testy, wyjątki bezpieczeństwa i plany funkcji.
- **Co się zmieniło:** `ResourceListing` w `bookkeeping` przechowuje cztery dotychczasowe typy wpisów wraz z nazwą, opisem, właścicielem i znacznikami czasu. Migracja kopiuje rekordy z `obywatele.ResourceAssignment`, zachowując identyfikatory i dane, a następnie usuwa stary model. Stare adresy przekierowują do nowych widoków. Własne wpisy nadal może edytować i usuwać wyłącznie ich właściciel.
- **UI i granice domen:** katalog i formularz są w Finanse; profil osobisty zawiera tylko odnośnik do zarządzania wpisami. Listy i szczegóły obywateli również pokazują odnośnik, a nie treść wpisów. `ResourceListing` pozostaje oddzielony od finansowego `Asset`, transakcji i fizycznych markerów mapy; aktualizowano spójnie `PLAN_ZASOBY_UŻYTKOWNIKÓW.md` i `PLAN_MAPA.md`.
- **Testy:** 33 testy widoków, formularzy, dashboardu i migracji przeszły. Build CSS, regression scan, UI guard, Ruff, Django check, kompilacja tłumaczeń, collectstatic i 315 testów Jest przeszły. Pełny pytest: 1354 testy przeszły, jeden niezwiązany test `tests/test_board.py::test_system_post_visible_to_authenticated_users_regardless_of_author_or_private_flag` zawiódł (anonimowe żądanie otrzymało 302 zamiast 404). Runner zakończył się na pytest, więc Playwright nie został uruchomiony; `E2E_BASE_URL` nie jest skonfigurowany.
- **Spodziewany efekt:** użytkownicy dodają i przeglądają oferty oraz potrzeby w bookkeeping, a profil nie duplikuje ich treści. Dotychczasowe wpisy są zachowane w nowym modelu bez zmiany właściciela ani uprawnień.

## 2026-10-17: Synchronizacja planów mapy i zasobów

- **Zmienione pliki:** `docs/ongoing/PLAN_MAPA.md` oraz `docs/ongoing/PLAN_ZASOBY_UŻYTKOWNIKÓW.md`.
- **Co się zmieniło:** Plany wskazują teraz wspólny `ProfileForm` jako miejsce przyszłych pól lokalizacji profilu. Mapa obsługuje kraj, szczegółowy adres i geokodowanie; katalog zasobów pozostaje przy filtrach miejscowości i województwa i nie ujawnia dokładnego adresu ani telefonu.
- **Granice zakresu:** Wpisy ofert i potrzeb `ResourceAssignment` nie są markerami mapy. Fizyczne aktywa mapy pozostają odrębnymi rekordami `bookkeeping`, niezależnymi od finansowego `Asset` i zasobów użytkowników. Lokalizacja profilu na mapie nie stanowi zasięgu oferty.
- **Spodziewany efekt:** Realizacja obu planów nie dubluje formularzy ani źródeł danych i zachowuje rozdział zasad widoczności mapy oraz katalogu zasobów.

## 2026-10-17: Oddzielenie edycji profilu od zarządzania zasobami

- **Zmienione obszary:** widoki i szablony `obywatele`, testy widoków oraz plan zasobów.
- **Co się zmieniło:** edycja `ProfileForm` jest dostępna w ustawieniach profilu (`/obywatele/settings/?edit=details`), a `/obywatele/my_assets/` służy wyłącznie do zarządzania wpisami zasobów. Widok ustawień prezentuje dane profilu i zasoby w osobnych sekcjach. Zapis danych profilu aktualizuje nazwę użytkownika i profil w jednej transakcji.
- **Decyzja projektowa:** wspólny słownik zasobów został pominięty zgodnie z decyzją użytkownika; wpisy zachowują swobodne nazwy.
- **Testy:** dodano testy osobnego formularza profilu, walidacji, uprawnień i braku zapisu profilu z widoku zasobów.
- **Weryfikacja:** 17 testów dotkniętych widoków przeszło. Build CSS, regression scan, UI guard, Ruff, Django check, kompilacja tłumaczeń i collectstatic przeszły. Pełny pytest: 1351 testów przeszło, jeden niezwiązany test `tests/test_board.py::test_system_post_visible_to_authenticated_users_regardless_of_author_or_private_flag` zawiódł (anonimowe żądanie otrzymało przekierowanie logowania zamiast 404). Osobny Jest: 315 testów przeszło. Playwright nie został uruchomiony: pełny runner zatrzymał się na błędzie pytest, a `E2E_BASE_URL` nie jest skonfigurowany.
- **Spodziewany efekt:** użytkownik edytuje dane kontaktowe i profil niezależnie od wpisów zasobów, bez zmiany modelu zasobów ani dodawania nowego endpointu.

## 2026-10-15: Kanoniczne maile i normalizacja instancji produkcyjnych

- **Zmienione obszary:** sygnały `obywatele`, komenda i skrypt operacyjny oraz testy `obywatele`.
- **Co się zmieniło:** sygnały `pre_save` zapisują e-maile `User` i `EmailAddress` małymi literami; menedżery allauth również kanonizują zmieniane adresy. Po tej kanonizacji usunięto własne formularze resetu/kodu i własny etap weryfikacji — standardowe wyszukiwanie allauth wystarcza. Komenda `normalize_email_case` domyślnie tylko audytuje; blokuje kolizje między kontami i scali wyłącznie duplikaty tego samego konta z jednym zweryfikowanym głównym adresem oraz niezweryfikowanymi, niegłównymi kopiami bez rekordów `EmailConfirmation`. Zapis wymaga `--apply --confirm` i jest transakcyjny. Skrypt `scripts/normalize_email_case_all_instances.sh` sprawdza HTTP deploymenty instancji, wykonuje audyt na wszystkich przed zapisem i wymaga potwierdzenia backupów.
- **Uzasadnienie:** normalizacja wyłącznie w formularzach nie chroniła zapisów przez admina ani bezpośrednie `save()`. Historyczne dane wymagają osobnej, kontrolowanej normalizacji na każdej izolowanej bazie produkcyjnej; konflikty adresów muszą zatrzymać całą fazę audytu przed zmianą którejkolwiek instancji.
- **Bezpieczeństwo operacyjne:** nie uruchamiano skryptu na produkcji. Wykonanie `--apply` jest osobną decyzją operatora; najpierw trzeba przejrzeć dry-run i wykonać backup każdej instancji. Aktualizacja jest transakcyjna per baza i idempotentna do bezpiecznego ponowienia po częściowym błędzie, ale nie stanowi globalnej transakcji między instancjami. Normalizacja nie wysyła ponownie potwierdzeń; oczekujące linki dla niezaufanych adresów mogą wymagać ponownej wysyłki.
- **Weryfikacja:** 18 testów auth/e-mail i komendy, Django check, Ruff check/format, `git diff --check` i `bash -n scripts/normalize_email_case_all_instances.sh` przeszły przez `.venv`; testy używały bazy testowej w pamięci. Produkcyjnego skryptu nie uruchamiano.
- **Spodziewany efekt:** adresy wprowadzane lub zmieniane przez standardowe ścieżki aplikacji są przechowywane małymi literami; wszystkie istniejące instancje można audytować zbiorczo i naprawić bez automatycznego rozstrzygania kolizji.

## 2026-10-15: Odporne logowanie i reset e-maili na wielkość liter

- **Zmienione obszary:** backend logowania, formularze i etap weryfikacji e-maila django-allauth, formularze zaproszeń/rejestracji oraz testy `obywatele`.
- **Co się zmieniło:** logowanie hasłem przyjmuje pole `email` przekazywane przez allauth; wyszukiwanie przy resecie hasła i żądaniu kodu dopasowuje bez uwzględniania wielkości liter w `User.email` i `EmailAddress.email`. Etap weryfikacji allauth również rozpoznaje zweryfikowane adresy zapisane z inną wielkością liter. Nowe konta z formularzy zaproszeń i rejestracji zapisują e-mail małymi literami.
- **Uzasadnienie:** allauth normalizował wpisany adres do małych liter, ale wykonywał dokładne zapytania. W efekcie istniało konto i zweryfikowany e-mail, lecz hasło mogło nie zostać uwierzytelnione, a po odzyskaniu dostępu weryfikacja mogła przekierować użytkownika do onboardingu bez tokenu.
- **Weryfikacja:** 10 testów `DebugSkipAuthTest`, `LoginByCodePageTest` i `CaseInsensitiveEmailResetTest`, Django check, Ruff check/format oraz `git diff --check` przeszły. Testy działały przez `.venv` na bazie testowej w pamięci, z lokalnym backendem poczty i wyłączonym schedulerem.
- **Spodziewany efekt:** logowanie hasłem, reset hasła i logowanie kodem akceptują adres niezależnie od wielkości liter; zaakceptowane logowanie nie trafia błędnie do potwierdzenia e-maila; nowe adresy są zapisywane w postaci kanonicznej.

## 2026-10-11: Anonimizacja autora w zdarzeniu edycji czatu

- **Zmienione obszary:** payload WebSocket `chat.edit` i testy `chat`.
- **Co się zmieniło:** dla anonimowych wiadomości zdarzenie edycji zachowuje dotychczasowy zestaw pól, ale wysyła `user_id: null`, `username: "Anonymous"` i `display_name: "Anonymous"`. Edycje wiadomości nieanonimowych nadal zawierają dane autora.
- **Uzasadnienie:** handler `chat.edit` pomijał serializer chroniący anonimowość i ujawniał odbiorcom pokoju ID oraz nazwę konta autora.
- **Weryfikacja:** nowy test regresyjny odtwarzał ujawnienie przed poprawką; 21 testów `chat/tests/test_command_handlers.py`, Ruff check/format oraz `git diff --check` przeszły.
- **Spodziewany efekt:** uczestnicy pokoju nie otrzymują tożsamości autora anonimowej wiadomości w aktualizacji jej treści lub załączników.

## 2026-10-11: Logowanie kodem e-mail bez hasła

- **Zmienione obszary:** konfiguracja django-allauth, szablony logowania i formularzy kodu, testy `obywatele`.
- **Co się zmieniło:** włączono opcjonalne logowanie kodem jednorazowym wysyłanym na e-mail i skrócono go z 8 do 6 niejednoznacznych liter w układzie 3-3. Na dotychczasowym ekranie pozostaje logowanie hasłem, a użytkownik może wybrać osobny formularz prośby o kod i formularz jego potwierdzenia. Formularze korzystają ze wspólnego wyglądu Tailwind i standardowych tłumaczeń allauth; rejestracja/onboarding pozostały bez zmian.
- **Bezpieczeństwo:** pozostawiono domyślne limity allauth: 3 próby i 3 minuty ważności. Test integracyjny potwierdza, że samo zgłoszenie kodu nie loguje użytkownika, a poprawny kod loguje go dopiero po potwierdzeniu.
- **Weryfikacja:** po skróceniu kodu przeszły 3 testy logowania kodem, Django check, Ruff check/format i `git diff --check`; wcześniej przeszły też build CSS, regression scan i UI guard. Pełny runner: 1277 testów pytest przeszło, 2 zawiodły — `ProfileFormErrorViewTest.test_change_username_renders_form_for_authenticated_user` (powtarza się także samodzielnie) oraz `TaskCreateViewTest.test_get_returns_form` (przechodzi samodzielnie; awaria równoległa dotyczyła współdzielonego pliku favicon). Playwright: 35 zaliczonych, 16 pominiętych.
- **Spodziewany efekt:** osoby mające problem z resetowaniem hasła mogą logować się bez hasła, odbierając kod na e-mail; jego poprawne wpisanie potwierdza dostęp do skrzynki. Dotychczasowe logowanie hasłem pozostaje dostępne.

## 2026-10-10: Zakończenie naprawy nazw i cyklu życia pokoi czatu

- **Zmienione obszary:** klasyfikacja DM, feed i powiadomienia czatu, cykl życia pokoi, audyt/naprawa danych, ograniczenia relacji i testy `chat` oraz integracji.
- **Co się zmieniło:** `public` oznacza wyłącznie dostęp; pokoje źródłowe są rozpoznawane po `source_app`, a prawdziwe DM-y są bez źródła i mają dwóch członków. Ograniczenia bazy chronią unikalne powiązania pokoi z obiektami. Nowo przyjęci członkowie są dodawani do istniejących pokojów dokumentów, również archiwalnych. Pokoje źródłowe mogą być archiwizowane, ale scheduler ich nie usuwa.
- **Naprawa danych i decyzje:** audyt `repair_discussion_rooms --audit` jest tylko do odczytu. Kontrolowana naprawa po przeglądzie raportu i potwierdzeniu backupu uzupełniła jednoznaczne braki; nie usuwano wiadomości ani niejednoznacznych pokojów. Członkostwa nieaktywnych kont pozostają zachowane, ponieważ konto może zostać przywrócone. Jednoosobowe DM-y pozostają do ręcznej oceny; nie są automatycznie kasowane.
- **Audyt wdrożonych instancji przekazany przez użytkownika:** sprawdzono 13/13 podów, 9 bez uwag. Pozostałe 4 zgłosiły 11 członkostw nieaktywnych kont w pokojach dokumentów (`instance-12`: 3, `instance-6`: 8) oraz 24 prywatne DM-y z 0–1 członkiem (`instance-3`: 6, `instance-6`: 17, `instance-8`: 1). Wśród DM-ów było 21 pokoi z jednym członkiem i 3 bez członków. Audyt nie zmienił danych. Ostrzeżenia o nieaktywnych członkach są zgodne z przyjętą polityką.
- **Puste DM-y:** niechronione prywatne pokoje bez członków są usuwane wraz z historią po `delete_inactive_user_after` dniach (obecnie 30). Retencja liczona jest od nowszej z dat ostatniej aktywności i wiadomości; usunięcie ostatniego członka odświeża znacznik aktywności. Pokoje publiczne, źródłowe, systemowe, federacyjne, Inbox i chronione są wykluczone. Ta zmiana kodu została wprowadzona po przekazanym audycie i zacznie działać po wdrożeniu nowej wersji. Stare pokoje `instance-6` #133/#147/#148 i `instance-8` #79 są kandydatami do usunięcia przy pierwszym przebiegu schedulera, jeśli ich ostatnia wiadomość również przekracza retencję.
- **Weryfikacja:** 10 testów cyklu życia `chat_rooms`, Ruff check/format i `git diff --check` przeszły. Testy obejmują retencję i kaskadowe usunięcie historii, odliczanie od odejścia ostatniego członka, świeżą aktywność oraz wykluczenia typów pokoi.
- **Spodziewany efekt:** rozdzielone reguły dostępu i rodzaju pokoju, zachowana historia aktywnych lub niejednoznacznych DM-ów oraz automatyczne porządkowanie tylko starych, całkowicie pustych DM-ów.

## 2026-10-10: Aktualizacja zależności zgłoszonych przez Dependabot

- **Zmienione obszary:** `requirements.txt`, generowany przez npm `package-lock.json` oraz testy sanityzacji HTML.
- **Co się zmieniło:** podniesiono Bleach do 6.4.0 i Daphne do 4.2.2, a pośrednie zależności narzędzi JS: `form-data` do 4.0.6, `js-yaml` do 3.15.2 i `brace-expansion` do 1.1.21. Dwa testy regresji sprawdzają odrzucanie zamaskowanych Unicode schematów URL w linku oraz atrybucie `formaction` TinyMCE; oba odtwarzały problem przed aktualizacją Bleach.
- **Uzasadnienie:** poprawione wydania usuwają wskazane podatności bez zmiany głównych narzędzi testowych ani kontraktów aplikacji. Alert Bleach dotyczący `parse_email=True` nie dotyczy obecnego wywołania `bleach.linkify`, które używa domyślnego `False`.
- **Weryfikacja:** 44 testy Pythona (sanityzacja i WebSocket), 307 testów Jest, Django check, `pip check`, Ruff check/format i kontrola białych znaków w zmienionych plikach przeszły. `npm audit` nadal pokazuje 40 innych problemów w drzewie narzędzi deweloperskich; zgłasza `js-yaml` pośrednio przez jego zależność `argparse`, a nie przez cztery naprawiane tutaj alerty `js-yaml`.
- **Spodziewany efekt:** zależności używają poprawionych wersji, a sanityzacja odrzuca niebezpieczne schematy URL maskowane znakiem Unicode.

## 2026-10-10: Przewijanie czatu do wiadomości z aktywności

- **Zmienione obszary:** linki feedu `chat`, router i API WebSocketu czatu, pobieranie wiadomości w `ChatRepository`, testy feedu i czatu.
- **Co się zmieniło:** każde zdarzenie wiadomości w aktywności prowadzi do `#room_id=…&message_id=…`. Komenda dołączania może opcjonalnie przyjąć ID wiadomości; repozytorium pobiera maksymalnie 100 wiadomości wokół niej w kolejności chronologicznej, a przy brzegu pokoju uzupełnia porcję z drugiej strony. Nieistniejący lub obcy ID nie ujawnia wiadomości z innego pokoju i powoduje zwykłe pobranie ostatnich wiadomości. Zachowano istniejące przewijanie i podświetlenie, pomijając próbę przewijania przy pojedynczej wiadomości realtime przed historią.
- **Cache:** podbito `FEED_CACHE_KEY` do `feed_raw_v6`, aby cache nie zwracał starych linków bez `message_id`.
- **Weryfikacja:** pełne 1212 testów Pythona i 307 testów Jest, pełny Ruff check/format, Django check, compilemessages, build CSS, regression scan i UI guard przeszły. Pre-push runnera nie uruchamiano, bo wykonuje `collectstatic --clear` i przygotowuje `.env`; te kroki pominięto w bezpiecznej weryfikacji lokalnej. Playwright nie jest częścią pre-push (`--no-playwright`).
- **Spodziewany efekt:** kliknięcie zdarzenia wiadomości otwiera właściwy pokój, ładuje porcję obejmującą wskazany wpis, przewija do niego i podświetla go.

## 2026-10-10: Bookmarki zdarzeń w aktywności głosowań

- **Zmienione obszary:** feed `glosowania`, rejestr providerów i usługa bookmarków `core`, widok aktywności, obsługa JS, testy i migracja stanu modelu `FeedBookmark`.
- **Co się zmieniło:** wpis głosowania nadal używa klucza `decision` + ID głosowania, a każdy argument dostaje osobny klucz `decision_argument` + ID argumentu. Odczyt pozostaje przypisany do głosowania. Lista bookmarków na pulpicie, filtr aktywności i przyciski korzystają z identyfikatora bookmarka konkretnego zdarzenia. Starsze zapisane głosowania są pobierane przez hook providera tylko na potrzeby widoków bookmarków, bez rozszerzania zwykłego 90-dniowego feedu. Zwiększono wersję klucza cache surowego feedu.
- **Migracja:** rozszerzono choices `FeedBookmark.content_type`; `sqlmigrate` potwierdza brak SQL zmieniającego tabelę lub dane.
- **Uzasadnienie:** wspólny identyfikator głosowania powodował, że bookmark jednego argumentu oznaczał wszystkie zdarzenia związane z tym głosowaniem. Dawny rekord nie wskazuje konkretnego argumentu, więc pozostaje bookmarkiem samego głosowania, widocznym także po wyjściu tego wpisu z okna feedu.
- **Weryfikacja:** 111 testów feedu, aktywności, digestu i dashboardu, 8 testów Jest aktywności, Django check, Ruff, kontrola migracji i `sqlmigrate`, build CSS, regression scan, UI guard i `git diff --check` przeszły. Testy obejmują niezależność bookmarków argumentów, starsze głosowania, filtr odczytu oraz brak daty modyfikacji.
- **Spodziewany efekt:** można niezależnie zapisać bookmark dla zdarzenia głosowania oraz każdego argumentu; dotychczasowe bookmarki pozostają dostępne bez zgadywania, który argument był pierwotnie oznaczony.

## 2026-10-08: Zapis ważnego dokumentu nie zamyka transakcji SQLite

- **Zmiana:** powiadomienie w pokoju „Ważne” jest wysyłane przez `transaction.on_commit()` zamiast wewnątrz transakcji `Post.save()`. Sygnał zachowuje dotychczasowe argumenty; przy wycofaniu transakcji wiadomość nie powstaje.
- **Powód:** `database_sync_to_async` w usłudze czatu zamykało plikowe połączenie SQLite podczas zapisu ważnego dokumentu, powodując HTTP 500 (`Cannot operate on a closed database`).
- **Testy:** dodano test edycji przez formularz na plikowej bazie SQLite odtwarzający wyjątek przed zmianą oraz test braku wiadomości po wycofaniu transakcji. Istniejące testy historii ważnych dokumentów wykonują teraz rzeczywisty commit.
- **Weryfikacja:** 64 testy `board` przeszły na bazie w pamięci, a 6 testów ważnych dokumentów na plikowej SQLite; Django check, Ruff i `git diff --check` przeszły. Na Windowsie teardown testów z plikową SQLite zgłasza ostrzeżenie o zajętym pliku po zakończeniu testów.
- **Spodziewany efekt:** zapis ważnego dokumentu kończy się poprawnie, a wiadomość na czacie trafia dopiero po zatwierdzeniu danych.

## 2026-10-08: Samodzielny audyt pokoi na podach przed migracją

- **Zmienione obszary:** nowy `scripts/audit_discussion_rooms_pods.sh`; procedura bezpiecznej kolejności audytu i wdrożenia jest zachowana w sekcji finalizacji naprawy pokoi czatu powyżej.
- **Powód:** wdrożenie nowego obrazu automatycznie uruchamia migracje, więc audyt danych musi działać bez aktualizacji aplikacji.
- **Działanie:** skrypt Bash uruchamiany ręcznie na serwerze odpytuje 13 wskazanych podów przez `microk8s kubectl exec -i`, przekazując przez stdin samodzielny kod Python/SQLite. Baza jest otwierana tylko do odczytu, bez importu Django i bez migracji. Raport rozróżnia blokery nowych ograniczeń od pozostałych uwag, kontynuuje po błędzie jednego poda i podaje zbiorczy wynik. Nie naprawia danych.
- **Weryfikacja lokalna:** `bash -n` oraz próby na izolowanej starej strukturze SQLite: stan czysty, zduplikowany klucz źródła i współdzielony pokój, uwaga o brakującej relacji.
- **Wynik audytu przed wdrożeniem przekazany przez użytkownika:** 13/13 podów sprawdzonych, 0 blokerów, 0 błędów odczytu. Pozostało 28 uwag: sześć członkostw nieaktywnych kont w czterech pokojach dokumentów `instance-12` oraz 24 pokoje prywatne z 0–1 członkiem (`instance-3`: 6, `instance-6`: 17, `instance-8`: 1). Audyt nie zmienił danych. To wynik historyczny sprzed migracji; późniejszy audyt po wdrożeniu i aktualna interpretacja uwag są opisane w sekcji finalizacji powyżej.

## 2026-10-08: Rozdzielenie rodzaju i dostępu do pokojów czatu

- **Zmienione obszary:** `chat` (modele, feed, powiadomienia, sygnały, widoki, komenda archiwizacji i narzędzie audytu/naprawy), testy `chat` oraz feedu, aktywności i digestu w `home`.
- **Co się zmieniło:** `public` nadal określa dostęp, a wspólna reguła oparta o istniejące `source_app` odróżnia pokoje treści od DM. Feed, digest i push zachowują tytuł źródłowy dla grupowych dokumentów; nazwy ankiet są oczyszczane przy wyświetlaniu. Wyszukiwanie, obecność i widoki DM wymagają pokoju bez źródła z dokładnie dwiema osobami; kolizja tytułu nie przejmuje już obcego pokoju. Usuwanie konta kasuje wyłącznie prawdziwe DM, nowi obywatele dostają członkostwo w grupowych i archiwalnych czatach dokumentów, a scheduler może archiwizować pokoje źródłowe, lecz ich nie usuwa ani nie zamienia nieaktywnego członka w powód usunięcia.
- **Dane historyczne:** `repair_discussion_rooms --audit` jest tylko do odczytu. Po przeglądzie i jawnym potwierdzeniu backupu `--repair-source-data` dodał 4 członków do `board #87`, uzupełnił metadane 5 pokoi zadań i później dodał 12 brakujących członkostw w `instance-12`. Wcześniejszy audyt 13 podów: 9 czystych; w `instance-12` pozostał niejednoznaczny `board #24` i sześć członkostw nieaktywnych kont w czterech pokojach; w `instance-3`, `instance-6` i `instance-8` pozostały 24 prywatne pokoje z 0–1 członkiem. Użytkownik zdecydował zachować członkostwa nieaktywnych osób i nie usuwać niejednoznacznych DM. Nie usunięto pokojów ani wiadomości.
- **Uzasadnienie:** `public=False` opisywało ograniczenie dostępu, ale było mylone z prywatną rozmową 1:1; skutkowało to błędnym tytułem aktywności oraz ryzykiem pomylenia, archiwizacji lub usunięcia pokoi dokumentów.
- **Weryfikacja:** 332 testy dotyczące czatu, feedu, aktywności, digestu i dokumentów przeszły; Ruff, Django check, `makemigrations --check --dry-run --noinput` (brak zmian migracji) oraz `git diff --check` przeszły. Wykonano audyt 13 wdrożonych podów przed naprawą i ponownie po niej; raport końcowy zawiera wyżej opisane pozostałości do ręcznej oceny. Nie uruchamiano pełnego E2E.
- **Spodziewany efekt:** Pokoje dokumentów zachowują własne tytuły i dane; działania specyficzne dla DM nie obejmują już pokoju grupowego z błędnej interpretacji `public=False`.

## 2026-10-08: Ograniczenia integralności powiązań pokoi źródłowych

- **Zmienione obszary:** model `chat.Room`, wspólny `ChatRoomModel`, obsługa sygnałów tworzenia/usuwania, preflight `repair_discussion_rooms`, migracje aplikacji `chat`, `board`, `tasks`, `glosowania` i `ankiety` oraz testy cyklu życia.
- **Co się zmieniło:** Baza wymusza unikalny klucz `(source_app, source_object_id)` i zabrania identyfikatora źródła bez aplikacji. Opcjonalne FK obiektu do pokoju stały się OneToOne z `on_delete=PROTECT`. Wspólny handler odłącza FK transakcyjnie przed usunięciem pokoju przy usuwaniu obiektu źródłowego; bezpośrednie usunięcie pokoju przez ORM jest blokowane. Zapis obiektu przerywa się, gdy istniejący FK wskazuje pokój o innym źródle, a ścieżka `bulk_create` odrzuca błędny prelink.
- **Migracje:** wygenerowano `chat.0030`, `board.0024`, `tasks.0013`, `glosowania.0029` i `ankiety.0005`. Nie zastosowano ich na wdrożonych bazach. Przed rolloutem trzeba uruchomić samodzielny audyt relacji (w tym duplikatów `chat_room_id`) na każdej instancji, przejrzeć konflikty i wykonać backup; dopiero potem wdrożyć kod z migracjami i powtórzyć audyt. Po zakończeniu testów użytkownik utworzył nowy pusty pokój dla `board #24` (bez odtwarzania wiadomości).
- **Weryfikacja:** 559 testów dotkniętych modułów przeszło; Ruff, Django check, `makemigrations --check --dry-run --noinput` oraz `git diff --check` przeszły. Testy obejmują wymuszenie unikalności, kolizje powiązań, chronione usuwanie oraz zachowanie pozostałych source apps.
- **Uzasadnienie:** Metadane źródła i FK obiektu były dwoma niezależnymi, opcjonalnymi zapisami. Ograniczenia oraz fail-closed obsługa ograniczają duplikaty, przypadkowe współdzielenie i ciche przepięcie istniejącego pokoju.
- **Spodziewany efekt:** Pokój źródłowy ma najwyżej jeden właścicielski obiekt w ramach aplikacji, jego tożsamość nie może się dublować, a ORM nie usunie podpiętego pokoju bez jawnego cyklu usuwania źródła.
- **Uzupełnienie preflight:** `repair_discussion_rooms --audit` sprawdza duplikaty `(source_app, source_object_id)` także dla nieznanych aplikacji oraz współdzielenie pokojów między wszystkimi aplikacjami nawet przy `--app`. Audyt pozostaje tylko do odczytu, a lokalne sprawdzanie członkostw nadal respektuje `--app`. Testy komendy: 14 zaliczonych w izolowanej bazie w pamięci.

## 2026-10-05: Wyraźne oznaczenie wzmianek w pushu i digescie

- **Zmienione obszary:** `chat.notifications`, `home.management.commands.send_email_digest` oraz testy tych dwóch kanałów.
- **Co się zmieniło:** Tytuł istniejącego powiadomienia o wzmiance i tytuł pozycji czatu w digescie HTML/tekstowym rozpoczyna się od `[wzmianka o Tobie]` (z użyciem już przetłumaczonego tekstu). W digescie etykieta została przeniesiona z małego metadopisku do widocznego tytułu.
- **Uzasadnienie:** Push FCM dla `chat.mention` już działał, ale miał taki sam tytuł jak zwykła wiadomość. Wspólna kolejka, godzinny limit i ustawienia użytkownika pozostają bez zmian zgodnie z decyzją użytkownika; czekające powiadomienie nadal może zostać zastąpione najnowszą wiadomością z pokoju. Nie powstaje dodatkowy e-mail ani drugi push.
- **Weryfikacja:** 29 testów czatu i kolejki oraz 33 testy digestu, Django check, Ruff, build CSS, regression scan, UI guard i `git diff --check`. Wykorzystano istniejący przetłumaczony tekst `mentioned you`, więc nie dodano nowych kluczy tłumaczeń.
- **Spodziewany efekt:** Odbiorca widzi, że został zawołany, zarówno w istniejącym powiadomieniu push, jak i w e-mailowym podsumowaniu.

## 2026-10-05: Jednoznaczne podpowiedzi wzmianek na czacie

- **Zmienione obszary:** endpoint i testy widoków czatu, wspólna logika edytorów głównego i osadzonego czatu.
- **Co się zmieniło:** Wpisanie `@` i fragmentu imienia, nazwiska lub loginu może pokazać jedną podpowiedź uczestnika pokoju. Podpowiedź pojawia się wyłącznie przy jednym dopasowaniu i można ją wybrać Tabem lub kliknięciem; do wiadomości trafia istniejący format `@username`.
- **Uzasadnienie:** Wykorzystuje obecny mechanizm powiadomień o wzmiankach, nie zmienia formatu wiadomości ani schematu danych; brak automatycznego wyboru przy kilku trafieniach chroni przed omyłkowym zawołaniem innej osoby.
- **Weryfikacja:** Testy widoków czatu i Jest dla czatu, Django check, Ruff, build CSS, regression scan oraz UI guard. Uruchomienie testów odświeżyło również `locale/pl/LC_MESSAGES/django.po`; plik pozostawiono zgodnie z decyzją użytkownika.
- **Poprawka kursora:** Po zatwierdzeniu podpowiedzi Tabem lub kliknięciem edytor odzyskuje fokus, a kursor trafia na koniec wstawionego `@username `, nie przed wzmiankę. Testy JS sprawdzają oba sposoby zatwierdzenia oraz pozycję zaznaczenia.
- **Separator po wzmiance:** Zwykłą spację na końcu wstawionego węzła zastąpiono spacją niełamliwą, żeby edytor HTML nie zwijał jej przy dalszym pisaniu. Testy sprawdzają zachowanie separatora i wykrywanie wzmianki przez serwer także po serializacji jako `&nbsp;`.
- **Spodziewany efekt:** Szybsze i bezpieczniejsze wołanie osób także w czatach osadzonych bez rozwijanej listy.

## 2026-10-03: Uproszczenie instrukcji uruchamiania i helpera Compose

- **Zmienione obszary:** `docs/DEPLOYMENT_INSTRUCTIONS.md`, `scripts/build_docker_localy_on_windows.ps1`, `scripts/start_dev.py`.
- **Co się zmieniło:** Skrócono lokalny setup, usunięto odwołanie do skasowanego `start_dev.sh` i instrukcję importowania fixture’ów. Windowsowy helper tworzy `.env` z przykładu, sprawdza Docker Compose v2, zatrzymuje lokalne kontenery, buduje obraz, wykonuje migracje i uruchamia usługi; reset bazy wymaga wpisania `RESET`. Opis `start_dev.py` dopasowano do rzeczywistego serwera Django.
- **Uzasadnienie:** Dokumentacja zawierała powielone kroki i nieaktualne informacje o Redisie, migracjach oraz skryptach; helper nie uruchamiał migracji i obie gałęzie startowały w trybie odłączonym.
- **Weryfikacja:** Parser PowerShella zaakceptował zmieniony skrypt. Testów aplikacji nie uruchamiano; zmiany dotyczą instrukcji i lokalnego helpera.
- **Spodziewany efekt:** Powtarzalniejszy start Compose i mniej ręcznych kroków przy lokalnym uruchomieniu; produkcyjny rollout nadal pozostaje zarządzany przez CI i Flux.

## 2026-09-30: Zabezpieczenia SQLite przed migracją do MariaDB

- **Zmienione obszary:** `core/sqlite.py`, `glosowania` (oddawanie głosu), `scripts/sqlite_maintenance.py`, `scripts/sqlite_contention_test.py`, konfiguracja SQLite, scheduler oraz instrukcje operacyjne.
- **Co się zmieniło:** Dodano bezpieczny backup przez SQLite Backup API z kontrolą integralności, checkpointem WAL i opcjonalnym `VACUUM` po backupie; istniejący plik backupu nie jest nadpisywany bez jawnego usunięcia, a checkpoint `TRUNCATE` wymaga potwierdzenia. Dodano test współbieżności na kopii/tymczasowej bazie z pomiarem blokad i WAL/SHM. Połączenia używają wspólnych pragm SQLite (`WAL`, `foreign_keys`, `busy_timeout`), retry pozostaje ograniczone i ma diagnostykę bez danych wrażliwych, a scheduler ma międzyprocesową blokadę dla Linux i Windows. Końcowy błąd blokady przy głosowaniu daje bezpieczny redirect i komunikat zamiast 500; interfejs blokuje podwójne wysłanie i nie ponawia POST-a automatycznie.
- **Wyniki zachowane do porównania:** W historycznych testach 16 writerów po 5000 operacji odnotowano 74882 zapisy i 5118 blokad przy timeout 0,1 s oraz 79312 zapisów i 688 blokad przy timeout 1 s. Test pilota na docelowym PVC uzyskał 999/1000 zapisów i jedną blokadę; kopia przeszła kontrole integralności. Są to baseline'y testów/pilota, nie bieżące potwierdzenie bezpieczeństwa całego klastra.
- **Decyzje i ograniczenia:** Zabezpieczenia SQLite pozostają wymagane do cutoveru i ewentualnego rollbacku; ich usunięcie jest odroczone do Etapu 7 `PLAN_MIGRACJI_MARIADB.md`. Przed operacją produkcyjną nadal trzeba potwierdzić aktualny backup, integralność, filesystem/blokady, wolne miejsce i monitoring. Nie uruchamiać `VACUUM` równolegle z aktywną bazą.
- **Uzasadnienie:** Ograniczenia współbieżności SQLite wymagają odrębnego modelu operacyjnego; zachowanie kontrolowanego backupu i bezpiecznej ścieżki głosowania chroni dane do czasu przejścia na MariaDB.
- **Weryfikacja:** W planie odnotowano testy obciążeniowe, kontrolę integralności i smoke testy restartów pilota. Nie wykonywałem ich ponownie przy porządkowaniu dokumentacji.
- **Spodziewany efekt:** Obecne instancje mogą pozostać na SQLite z zachowaniem ograniczeń i procedur, a wyniki pomiarów służą jako punkt odniesienia dla migracji bez traktowania historycznego statusu jako bieżącego GO.

## 2026-09-30: Status aktywności na podstawie push i aktywności aplikacji

- **Zmienione obszary:** `core.presence`, aplikacje `obywatele` i `chat`, model profilu i migracja, wspólny avatar/UI, dashboard aktywności oraz testy i dokumentacja UI.
- **Co się zmieniło:** Dodano indeksowany znacznik czasu i źródło ostatniego sygnału (`app`/`push`) na poziomie użytkownika. Sygnały aplikacji obejmują logowanie, heartbeat, widoczność karty, interakcje i WebSocket; kliknięcia i wpisywanie są ograniczone do zapisu najwyżej raz na 5 minut. Obecność push aktualizuje wyłącznie uwierzytelniony użytkownik po ACK `shown` po pokazaniu powiadomienia; `skipped` i `error` nie aktualizują statusu. Zapis jest monotoniczny, nie przechowuje tokenów FCM, a zmiany są rozgłaszane przez istniejący WebSocket. Status ma konfigurowalne progi: zielony do 15 minut, żółty do 7 dni, czerwony przy starszym lub brakującym sygnale.
- **UI i dashboard:** Wspólny partial avatara pokazuje dostępny kropkowy wskaźnik z opisem źródła i czasu; dotknięcie otwiera popover. Wzorzec działa w listach, siatkach, profilach, aktywności, dokumentach, głosowaniach, zadaniach, dashboardzie i prywatnym czacie. Kafelek aktywności pokazuje podział świeżości sygnałów dla ostatnich 30 dni, procent i liczby oraz prowadzi do listy z filtrem; opiera się wyłącznie na `last_presence_at`.
- **Decyzje i ograniczenia:** Status jest heurystyką ostatniego wiarygodnego sygnału, nie dowodem obecności człowieka. Nie opiera się na samym `last_login`, aktywnym tokenie ani wysłaniu push. Model przechowuje tylko najnowszy sygnał, dlatego historia dzienna i heatmapa 30-dniowa pozostają poza zakresem.
- **Uzasadnienie:** Jeden wskaźnik ma informować o ostatniej potwierdzonej aktywności także osób bez push, bez utożsamiania rejestracji tokena lub próby wysłania z faktycznym odbiorem powiadomienia.
- **Weryfikacja:** Zgodnie z planem przeszły testy dotkniętych obszarów backendu i frontendu, Django check, linting, test migracji, build CSS, regression scan i UI guard. Test listy obywateli sprawdza, że liczba zapytań nie rośnie proporcjonalnie do liczby użytkowników.
- **Spodziewany efekt:** Użytkownicy widzą przy avatarach aktualny, opisany status wynikający z najnowszego sygnału z dowolnego urządzenia; aktywność może być raportowana zarówno z aplikacji, jak i z potwierdzonego odbioru push.

## 2026-09-30: Refaktoryzacja architektury między aplikacjami

- **Zmienione obszary:** `chat`, `glosowania`, `tasks`, `board`, `home`, `zzz`, aplikacje dostarczające dane do dashboardu i wyszukiwania oraz powiązane migracje i testy.
- **Co się zmieniło:**
  - Czat komunikuje się z `glosowania`, `tasks` i `board` przez sygnały domenowe (`chat_room_requested`, `chat_message_requested`) zamiast bezpośredniego tworzenia wiadomości/pokoi lub wywoływania usług czatu. `Room` przechowuje `source_app` i `source_object_id`; backfill istniejących rekordów rozdzielono na migracje `tasks` i `glosowania`, aby uniknąć cyklicznej zależności. Widoki i komendy grupują pokoje po `source_app`, a naprawa połączeń używa `django.apps` zamiast importów modeli `Task`/`Decyzja`. `Room.clean_title()` usuwa techniczne prefiksy tytułów przy wyświetlaniu. Testy błędnego tworzenia pokoju mockują teraz `chat.signals.Room.objects.create`.
  - Feed, dashboard i wyszukiwanie korzystają z rejestrów providerów `core.feed_registry`, `core.dashboard_registry` i `core.search_registry`; aplikacje-właściciele rejestrują providery w `AppConfig.ready()`. `core.services.feed` agreguje i cache’uje elementy feedu, a aplikacje-właściciele podpinają unieważnianie cache’u do zmian swoich modeli. Rejestr feedu obsługuje także hooki oznaczania jako przeczytane/nieprzeczytane oraz przygotowania elementów i digestu; czat implementuje własne hooki w `chat.feed`, bez specjalnego przypadku w `home.views.py`. `home.services.dashboard` składa kontekst widoku z providerów oraz elementów należących do `home` (prezentacja feedu, quick links i `DASHBOARD_MODULES`). Widoki używają tych usług i `core.search_registry` zamiast importować modele domenowe do agregowania dashboardu, feedu i wyszukiwania.
  - Wspólne widgety przeniesiono z `home/widgets.py` do `zzz/widgets.py`, a `citizen_color_class`/`citizen_color` do `zzz/templatetags/citizen_filters.py`; zaktualizowano zależne importy i szablon avatara.
  - Powiadomienia scentralizowano przez sygnały domenowe w `zzz/signals.py` i odbiorców w `zzz/notifications.py`, które wybierają kanał FCM, WebSocket lub email. Ręczne wywołania zastąpiono emisją zdarzeń; obsługę pokoi 1-to-1 oraz chatowe sprzątanie po usunięciu obywatela wydzielono do `chat/signals.py`. Obsłużono też błędy `DatabaseError` przy dostępie do odbiorców push i broadcastach, żeby blokada SQLite nie kończyła pracy tła nieobsłużonym wyjątkiem.
  - `count_citizens` rozdziela liczenie reputacji/aktywację od operacji czatu, a `chat_messages` grupuje pokoje dynamicznie po `source_app` z fallbackiem `public`/`private`.
- **Decyzje i ograniczenia:** Przeniesienie `FeedItem` i `ReadStatus` z `home/models.py` do `core` pozostawiono poza zakresem — wymagałoby nowej aplikacji i migracji schematu.
- **Uzasadnienie:** Zmiany zmniejszają sprzężenie między aplikacjami i skupiają obsługę integracji w jawnych kontraktach, rejestrach oraz odbiorcach zdarzeń.
- **Weryfikacja:** Według wykonanych raportów przeszły `manage.py check`, `makemigrations --check --dry-run`, Ruff (`check` i `format --check`), 461 testów pytest oraz 97 testów Jest.
- **Spodziewany efekt:** Moduły zależą od jawnych kontraktów i rejestrów zamiast bezpośrednio od modeli i efektów ubocznych innych aplikacji; dokumentacja planu została zastąpiona tym podsumowaniem wykonanych prac.

## 2026-09-30: Inbox wyłączony z digestu e-mailowego

- **Zmienione pliki:** `chat/feed.py`, `home/test_email_digest.py`, `docs/LOG_AI.md`.
- **Co się zmieniło:** Liczenie wiadomości do digestu pomija pokoje oznaczone jako Inbox zarówno flagą `is_inbox`, jak i kluczem systemowym `inbox`. Test digestu pokrywa oba znaczniki; publiczny Inbox pozostaje dostępny w aktywności.
- **Uzasadnienie:** Wspólne źródło aktywności zaczęło uwzględniać publiczny Inbox, przez co wiadomości gości trafiały także do digestu e-mailowego, który nie powinien zawierać tego kanału.
- **Weryfikacja:** Pełna bramka lokalna bez Playwrighta przeszła: Ruff, regression scan, UI guard, Django check, kontrola buildu Tailwind, 1107 testów pytest i 299 testów Jest. Po rozszerzeniu regresji testy `home/test_email_digest.py` i `home/test_activity.py` przeszły (43 testy). `collectstatic --clear` sprawdzono tylko w trybie `--dry-run`, a `compilemessages` pominięto, by nie czyścić ignorowanego katalogu `static/` ani nie nadpisywać skompilowanych katalogów tłumaczeń bez osobnej zgody.
- **Spodziewany efekt:** Aktywność nadal pokazuje wiadomości z publicznego Inboxa, a digest e-mailowy je pomija.

## 2026-09-30: Krocząca lista wydarzeń i responsywna siatka

- **Zmienione obszary:** `events` (widok, szablon, testy), wspólny CSS Tailwind, standard UI, polskie tłumaczenia i ten log.
- **Co się zmieniło:** Lista wydarzeń obejmuje daty od początku miesiąca wybranego w mini-kalendarzu do 31 dni naprzód. Kliknięcie dnia filtruje listę do dokładnie tego dnia i przekazuje tę datę do formularza nowego wydarzenia. Nowe wydarzenie domyślnie zaczyna się o 12:00 w bieżącym dniu lokalnym. Siatka kart dobiera kolumny do szerokości kontenera, a dzisiejszy dzień z wydarzeniem zachowuje kontrastowy tekst.
- **Uzasadnienie:** Ograniczenie historii do ostatnich 5 dni ukrywało starsze wydarzenia wybranego miesiąca, a kolor tekstu dnia z wydarzeniem nadpisywał kontrast dnia bieżącego; siatka mogła też wymuszać przepełnienie poziome.
- **Weryfikacja:** 17 testów `events/tests/test_views.py`, Ruff, Django check, kompilacja tłumaczeń, regression scan, UI guard i `git diff --check` przeszły. Playwright nie został uruchomiony: brak lokalnego `.env.local` z dedykowanym kontem E2E, a pełny runner przygotowuje `.env` i wykonuje `collectstatic --clear`.
- **Spodziewany efekt:** Wydarzenia od początku wybranego miesiąca są widoczne razem z najbliższymi 31 dniami, kliknięcie daty zawęża je do jednego dnia, dzień bieżący pozostaje czytelny, a karty zawijają się do szerokości ekranu.

## 2026-09-29: Aktywność usunięcia konta, Inbox i filtr finansów

- **Zmienione obszary:** `obywatele` (aktywność i prośby usunięcia konta), `chat.feed`, aktywność `home`, provider `bookkeeping`, testy, polski katalog tłumaczeń i ten log.
- **Co się zmieniło:** Złożenie prośby tworzy ogólny wpis `CitizenActivity` bez powodu; pozostaje on po anulowaniu prośby, a znika wraz z usunięciem konta. Aktywność czatu obejmuje teraz pełną treść wiadomości z publicznego Inboxa. Dodano filtr „Finance” i unieważnianie cache’u po utworzeniu/usunięciu transakcji.
- **Migracja:** Zaktualizowano stan choices `CitizenActivity.activity_type`; nie zmienia to fizycznej kolumny bazy.
- **Audyt dokumentów:** Bieżący model nie ma widoczności „prywatny”. Pozostała wzmianka w `LOG_AI.md` opisuje historyczny stan z datowanego wpisu; nie zmieniano historii ani odniesień do prywatnych pokoi czatu.
- **Uzasadnienie:** Zmiany odpowiadają na prośbę o widoczność tych wpisów i filtr finansowy, zachowując powód usunięcia poza publicznym feedem.
- **Spodziewany efekt:** Prośba o usunięcie, wiadomości Inboxa i transakcje są widoczne w aktywności zgodnie z wybranym zakresem.

## 2026-09-29: Inicjały nadawcy w powiadomieniach czatu

- **Zmienione pliki:** `chat/notifications.py`, `chat/tests/test_consumers.py`, `chat/tests/test_services.py`, `docs/LOG_AI.md`.
- **Co się zmieniło:** Powiadomienia czatu używają inicjałów nadawcy w treści oraz w nazwie pokoju prywatnego; wiadomości anonimowe nadal pokazują wyłącznie „Anonymous”.
- **Uzasadnienie:** Ten sam payload trafia do powiadomień WebSocket i FCM, wyświetlanych na komputerze oraz telefonie. Zmiana wspólnego źródła usuwa pełne imię i nazwisko z obu kanałów.
- **Testy:** Dodano regresję inicjałów dla prywatnego powiadomienia o wzmiance oraz kontrolę zachowania anonimowości.
- **Spodziewany efekt:** Na wszystkich urządzeniach nadawca jest rozpoznawalny po inicjałach, bez ujawniania pełnego imienia i nazwiska.

## 2026-09-29: Licznik pozycji zasobów w stepperze obywateli

- **Zmienione pliki:** `obywatele/templatetags/profile_tags.py`, `obywatele/tests/test_views.py`, `docs/LOG_AI.md`.
- **Co się zmieniło:** Krok „Zasoby” pokazuje liczbę aktywnych przypisań zasobów wszystkich typów: do oddania, do pożyczenia, do sprzedania i potrzeb. Każdy rekord przypisania jest liczony jako jedna pozycja, zgodnie z modelem bez pola ilości.
- **Uzasadnienie:** Użytkownik poprosił o łączną liczbę pojedynczych pozycji z wszystkich czterech kategorii; liczenie przypisań pomija pozycje nieaktywnego profilu i nie zależy od filtrów widoku.
- **Testy:** Dodano regresję sprawdzającą wszystkie typy, filtr widoku oraz wykluczenie nieaktywnego właściciela.
- **Spodziewany efekt:** Licznik „Zasoby” pokazuje sumę widocznych pozycji wszystkich aktywnych obywateli.

## 2026-09-29: Liczniki obywateli i kandydatów w stepperze

- **Zmienione pliki:** `obywatele/templatetags/profile_tags.py`, `obywatele/tests/test_views.py`, `docs/LOG_AI.md`.
- **Co się zmieniło:** Stepper obywateli przekazuje liczbę aktywnych kont oraz nieaktywnych kont z profilem kandydata, zliczonych jednym agregatem ORM. Dodano test renderowania obu wartości.
- **Uzasadnienie:** Wspólny partial steppera już obsługuje liczniki, ale builder obywateli nie dostarczał danych.
- **Spodziewany efekt:** Przy zakładkach „Obywatele” i „Kandydaci” widać aktualną liczbę elementów z odpowiadających im list.

## 2026-09-27: Odporne testy wyszukiwania zasobow na aktywny jezyk

- **Zmieniony plik:** `obywatele/tests/test_views.py`.
- **Co sie zmienilo:** Test widoku zasobow porownuje naglowki `Offers` i `Needs` przez istniejaca funkcje tlumaczen zamiast oczekiwac angielskich tekstow niezaleznie od aktywnego jezyka.
- **Uzasadnienie:** Pelny runner kompiluje katalogi tlumaczen przed pytestem, a domyslnym jezykiem instancji jest polski. Wtedy poprawnie przetlumaczony interfejs zwracal `Oferty` i `Potrzeby`, co ujawnialo bledne, jezykowo zalezne asercje testu.
- **Testy:** Przeszedl test regresyjny wyszukiwania zasobow, wszystkie 1087 testow pytest, wszystkie 294 testy Jest oraz 35 uruchomionych scenariuszy Playwright (14 pozostalo pominietych zgodnie z konfiguracja projektow).
- **Spodziewany efekt:** Test zachowuje sprawdzanie obecnosci naglowkow i przechodzi zarowno dla polskiego, jak i angielskiego aktywnego jezyka.

## 2026-09-16: Synchronizacja własnego statusu aktywności bez zakłócania odpowiedzi WebSocket

- **Zmienione pliki:** `chat/consumers.py`, `tests/test_websocket.py`.
- **Co się zmieniło:** Początkowa odpowiedź WebSocket zawiera razem z `unread_count` także własny `presence_update`, jeśli zapis aktywności zmienił stan. Broadcast do pozostałych klientów odbywa się przed dołączeniem nowego połączenia do grupy `presence`, a klient dołącza do niej zawsze po wysłaniu odpowiedzi początkowej.
- **Uzasadnienie:** Dołączenie klienta do grupy przed pierwszym broadcastem aktualizowało jego zieloną kropkę, ale zostawiało niezależny komunikat `presence_update` przed odpowiedzią na pierwszą komendę czatu. Z kolei całkowite pominięcie członkostwa bieżącego klienta usuwało mu przyszłe aktualizacje obecności. Połączenie obu danych w jednym pakiecie zachowuje zieloną kropkę i deterministyczną kolejność odpowiedzi.
- **Testy:** Dodano regresję własnego statusu oraz broadcastu statusu do już połączonego klienta.
- **Spodziewany efekt:** Własna i cudza obecność w czacie pozostają aktualne, bez pojawiania się niezamówionego komunikatu przed odpowiedzią `join`/`error`.

## 2026-09-16: Własny status aktywności w czacie

- **Zmieniony plik:** `chat/consumers.py`.
- **Co się zmieniło:** Połączenie WebSocket dołącza do grupy `presence` przed zapisaniem i rozgłoszeniem pierwszego sygnału aktywności.
- **Uzasadnienie:** Wcześniej pierwszy broadcast był wysyłany zanim własny klient dołączył do grupy, więc pozostawał przy starym, często czerwonym statusie, mimo że lista osób otrzymywała aktualną aktywność.
- **Spodziewany efekt:** Status zalogowanej osoby w czacie odświeża się od razu po nawiązaniu połączenia, tak samo jak status innych użytkowników.

## 2026-09-15: Audyt kompatybilności ze starymi urządzeniami — bez zmian w kodzie

- **Status:** Tylko udokumentowane znalezisko; nie wprowadzono żadnych zmian w kodzie, konfiguracji ani zależnościach.
- **Problem:** Na starych fizycznych urządzeniach anonimowy Burger Menu może być niewidoczny i nie reagować. Przycisk zależy od JavaScriptowego dropdownu, który używa m.in. `Element.closest()`, `const`/`let` i `Object.assign()`, a sama ikona jest dostarczana przez zewnętrzny Font Awesome 7. Menu jest ukryte przez CSS (`display: none`) do czasu dodania klasy `tw-show`, więc awaria JS blokuje całą zawartość menu.
- **Szersze znalezisko:** `home/static/home/js/app.js` zawiera optional chaining, a czat i część funkcji współdzielonych używają nowoczesnej składni JavaScript, modułów ES, `async`/`await`, `fetch()`, `URLSearchParams`, `AbortController`, obserwatorów DOM i innych API. Starsza przeglądarka może odrzucić cały plik podczas parsowania, przez co przestaną działać m.in. motyw, mobilny sidebar, PagePrefs, filtry, część akcji aktywności, modale, zakładki i czat.
- **Warstwa wizualna:** CSS opiera się na custom properties, Flexbox/Grid, `gap`, `position: sticky` i miejscami `:has()`. Font Awesome 7 używa nowocześniejszych mechanizmów CSS i może dodatkowo nie załadować się na starym urządzeniu albo przy problemach z CDN, co ukrywa także inne ikony w aplikacji.
- **Brak kompatybilności:** Projekt nie ma obecnie Babela, `browserslist`, polyfilli ani osobnego pakietu legacy; JavaScript jest dostarczany bezpośrednio jako źródłowy kod, a część skryptów jako `type="module"`.
- **Wniosek:** Najprostsza docelowa strategia to zapewnić anonimowym akcjom (logowanie, rejestracja, kontakt, język) działanie z samego HTML jako progressive enhancement, a następnie — jeśli zostanie określona minimalna wersja urządzeń — dodać wspólny build legacy, polyfille oraz fallback CSS/ikon. Sama ręczna zamiana pojedynczych konstrukcji JS nie rozwiąże problemów CSS, CDN, modułów, WebSocketów ani push.
- **Decyzja:** Na tym etapie niczego nie naprawiamy; wpis zachowuje diagnozę i kierunek ewentualnego przyszłego zadania.

## 2026-09-15: Gmail-odporny nagłówek codziennego digestu

- **Zmienione pliki:** `home/templates/emails/digest.html`, `home/test_email_digest.py`.
- **Co się zmieniło:** Nagłówek digestu zastąpiono panelem `<div>` wzorowanym na działającym panelu podsumowania: ma jasne, kontrastowe tło, większą nazwę strony i ciemną typografię. Usunięto zależność od tła komórki tabeli, `bgcolor` oraz inline CSS.
- **Uzasadnienie:** Gmail nadal renderował obszar nagłówka jako biały, przez co biały tytuł i nazwa strony były niewidoczne. Panel typu `div`, tak jak istniejący panel podsumowania, jest faktycznie widoczny w odebranej wiadomości.
- **Spodziewany efekt:** W Gmailu nazwa strony i tekst „Activity digest” są widoczne na jasnofioletowym panelu bez zielonego akcentu; motyw ciemny zachowuje własny wariant tła.

## 2026-09-14: Zachowanie pełnego formatowania artykułów TinyMCE

- **Zmienione pliki:** `core/richtext.py`, `zzz/tests/test_richtext.py`.
- **Co się zmieniło:** Usunięto whitelistę tagów, atrybutów i właściwości CSS dla treści TinyMCE. Sanitizer zachowuje dowolny HTML/CSS użyty w artykule, usuwając tylko elementy wykonywalne: bloki `<script>`, event handlery, niebezpieczne URL-e oraz niebezpieczne URL-e w CSS. Dodano regresję opartą o responsywny layout z `flex`, `gap`, `flex-basis` i gradientem.
- **Uzasadnienie:** Poprzednia whitelist wycinała legalne właściwości layoutu (`flex`, `flex-wrap`, `gap`, `justify-content`, `background`), przez co artykuł na stronie tracił responsywność i formatowanie widoczne w edytorze.
- **Spodziewany efekt:** Artykuł zachowuje układ, odstępy, tła, gradienty, responsywne kolumny i niestandardowe elementy HTML z edytora, przy zachowaniu blokady wykonania skryptu.

## 2026-09-14: Naprawa pełnego pipeline'u testów

- **Zmienione pliki:** `tests/test_board.py`, `tests/test_sqlite_business_concurrency.py`.
- **Co się zmieniło:** Asercje komunikatów pokoju „Ważne” uwzględniają aktywne tłumaczenie zamiast zakładać język angielski. Testy współbieżności dostały brakujące importy, przekazują zwykłą wartość głosu do procesów potomnych oraz bezpiecznie zamykają tymczasowe bazy SQLite na Windows.
- **Uzasadnienie:** Pełny runner ujawnił 7 błędów: 3 wynikające z lokalizacji `pl` oraz 4 związane z inicjalizacją modeli w procesach `spawn` i blokadą pliku SQLite podczas sprzątania.
- **Weryfikacja:** pełny pipeline zakończył się powodzeniem: 1001 testów pytest, 285 testów Jest oraz 35 testów Playwright (14 pominiętych), a także Ruff, Django check, collectstatic, skan regresji i kontrola buildu Tailwind.

## 2026-09-14: Cztery stany widoczności dokumentów

- **Zmienione obszary:** `board`, synchronizacja pokoi `chat`, aktywność i wyszukiwanie dokumentów, tłumaczenia oraz testy.
- **Co się zmieniło:** Zastąpiono trzy flagi widoczności jednym polem `Post.visibility` ze stanami „Tylko ja”, „Grupa”, „Publiczny” i „Archiwum”. Dodano migrację zachowującą dotychczasowe znaczenie flag, z priorytetem archiwum, prywatności i publiczności oraz wymuszeniem publiczności i ważności dokumentów systemowych.
- **Uprawnienia:** Tylko autor może ustawić dokument jako prywatny; prywatny dokument jest czytelny i edytowalny wyłącznie dla autora. Dokumenty grupowe są widoczne dla zalogowanych członków, publiczne także dla gości, a archiwalne są tylko do odczytu i przywracają się do grupy.
- **Czat i aktywność:** Prywatne i archiwalne dokumenty nie trafiają do aktywności. Historia pokoju „Ważne” nie jest usuwana; wyłączenie znacznika „Ważne” oraz zmiany widoczności ważnego dokumentu publikują komunikaty statusu, także przy ponownym udostępnieniu.
- **UI:** Opcje widoczności są prezentowane inline, metadane kart siatki mają kolejność: ikona użytkownika, autor, data, a autor systemowy korzysta ze wspólnego partialu `home/_brand_mark.html`, który pobiera logo ustawione w parametrach systemowych przez głosowanie.
- **Spodziewany efekt:** Znika ujawnianie prywatnych dokumentów w aktywności, zapis prywatności nie kończy się błędem 404, a dokumenty systemowe zachowują publiczny i ważny charakter przy zapisie `updated_by`.

## 2026-09-14: Usunięcie tekstowych dzieci z list błędów formularzy

- **Zmienione pliki:** `obywatele/templates/obywatele/my_assets.html`, `obywatele/templates/obywatele/onboarding_details.html`.
- **Co się zmieniło:** Pętle renderujące błędy formularzy zostały złożone bezpośrednio wewnątrz elementów `<ul>`, bez białych znaków będących tekstowymi dziećmi listy.
- **Uzasadnienie:** Narzędzia Microsoft Edge zgłaszały ostrzeżenie HTML, ponieważ `<ul>` miał bezpośrednie dzieci tekstowe obok dozwolonych elementów `<li>`.
- **Spodziewany efekt:** Ostrzeżenia walidatora znikają, a lista błędów zachowuje dotychczasową treść i działanie.

## 2026-09-12: Wyrównanie kategorii czatu do prawej

- **Zmieniony plik:** `home/static/home/css/tailwind.css`.
- **Co się zmieniło:** Zawartość przycisków kategorii czatu jest wyrównana do prawej strony niezależnie od szerokości ekranu; usunięto redundantne nadpisanie mobilne.
- **Uzasadnienie:** Użytkownik poprosił o dosunięcie nagłówków kategorii do prawej strony przy zachowaniu kolejności licznika, nazwy i strzałki.
- **Spodziewany efekt:** Nagłówki wszystkich kategorii czatu są skupione przy prawej krawędzi panelu.

## 2026-09-12: Kolejność elementów nagłówków kategorii czatu

- **Zmienione pliki:** `chat/templates/chat/chat.html`, `home/static/home/css/tailwind.css`.
- **Co się zmieniło:** Nazwy kategorii zostały opakowane w elementy flex, a strzałki otrzymały stałą kolejność po nazwie. Licznik nieprzeczytanych pozostaje przed nazwą dzięki istniejącemu porządkowi CSS.
- **Uzasadnienie:** Nagłówki kategorii powinny być czytelne i spójne: patrząc od prawej, strzałka stanu, nazwa kategorii, a następnie po lewej liczba nieprzeczytanych wiadomości.
- **Spodziewany efekt:** Na desktopie i urządzeniach mobilnych przyciski kategorii mają kolejność wizualną: licznik, nazwa, strzałka od lewej do prawej.

## 2026-09-12: Nawigacja Previous/Next na szczegółach ankiet, transakcji, wydarzeń i dokumentów

- **Zmienione obszary:** `core.utils`, wspólny partial `home/templates/home/includes/detail_navigation.html`, aplikacje `ankiety`, `bookkeeping`, `events` i `board` oraz ich testy.
- **Co się zmieniło:** Dodano wspólny builder URL-i nawigacji oraz wspólny partial renderujący ikonowe guziki „Previous”/„Next”. Widoki szczegółów wyliczają sąsiadów w kolejności bieżącej listy, zachowują parametry wyszukiwania, sortowania, zakładki, kategorii i miesiąca, a na krańcach listy renderują nieaktywne guziki z `aria-disabled`. Linki z list przekazują ten sam kontekst do szczegółu.
- **Wydarzenia:** linki zawierają także identyfikator wystąpienia, dzięki czemu nawigacja może przejść przez każde wystąpienie wydarzenia cyklicznego bez zapętlenia na tym samym URL-u.
- **Ujednolicenie:** logika sąsiadów i markup UI nie są kopiowane między modułami; listy dokumentów korzystają z wyodrębnionej wspólnej logiki sortowania i filtrowania także przy budowaniu nawigacji.
- **Testy:** Dodano testy zachowania kolejności, zachowania kontekstu i stanów brzegowych dla ankiet, transakcji, wydarzeń oraz dokumentów.
- **Uzasadnienie:** Użytkownik może przechodzić między elementami bez powrotu do listy i bez utraty aktywnego widoku, a wspólny komponent ogranicza rozbieżności dostępności i wyglądu.
- **Spodziewany efekt:** Spójne guziki Previous/Next na czterech typach szczegółów, poprawna nawigacja przez filtrowane listy i wystąpienia kalendarza oraz prostsze utrzymanie wspólnego wzorca.

## 2026-09-11: Uatrakcyjnienie porannego digestu e-mail

- **Zmienione pliki:** `home/templates/emails/digest.html`, `home/test_email_digest.py`.
- **Co się zmieniło:** Odświeżono wizualną hierarchię digestu: nagłówek otrzymał wyraźniejszą etykietę i typografię, wprowadzono panel wprowadzenia, karty aktywności z akcentem oraz responsywne odstępy. Zachowano bez zmian markup, tekst i adres guzika „Zarządzaj powiadomieniami e-mail”.
- **Testy:** Test wysyłki digestu sprawdza obecność nowych elementów wizualnych oraz niezmieniony kontrakt guzika i adresu ustawień.
- **Uzasadnienie:** E-mail wysyłany o 08:00 powinien szybciej prowadzić wzrok do najważniejszych aktywności i dobrze działać na urządzeniach mobilnych, bez ryzyka naruszenia działającej akcji zarządzania powiadomieniami.
- **Spodziewany efekt:** Czytelniejszy, bardziej nowoczesny digest HTML w jasnym i ciemnym motywie oraz na małych ekranach; wersja tekstowa i działanie guzika pozostają bez zmian.

## 2026-09-09: Dodanie obowiązku dokumentowania zmian w `docs/LOG_AI.md`

- **Zmieniony plik:** `AGENTS.md`
- **Co się zmieniło:** W `AGENTS.md` dodano nową sekcję `## 9. Dokumentowanie zmian`, która nakazuje, aby po każdym zadaniu rejestrować w `docs/LOG_AI.md` wszystkie wprowadzone zmiany kodu wraz z uzasadnieniem, opisem tego, co się zmieniło, oraz spodziewanym efektem.
- **Uzasadnienie:** Projekt potrzebował jednolitego źródła informacji o modyfikacjach wprowadzanych przez asystenta AI. Dzięki temu decyzje są przejrzyste, a ich historia dostępna do audytu, debugowania i dalszego rozwoju.
- **Spodziewany efekt:** Po każdym zadaniu asystent będzie aktualizował `docs/LOG_AI.md`, co poprawi transparentność prac i dostarczy kontekstu dla przyszłych zmian.
- **Plik logu:** Powstał ten dokument (`docs/LOG_AI.md`) jako pierwszy zapis zgodny z nową regułą.

## 2026-09-11: Audyt zmian UI dokumentów i liczników czatu

- **Zmienione obszary:** `board`, `chat.services`, listy i szczegóły `tasks`/`glosowania`, wspólny CSS oraz `docs/UI_STANDARDS.html`.
- **Co się zmieniło:** Dokumenty przechowują osobno twórcę (`author`) i ostatnią osobę aktualizującą (`updated_by`), a migracja `board.0017_post_updated_by` dodaje nullable FK bez zgadywania danych historycznych. Formularze zachowują pierwotnego autora i zapisują wykonawcę każdej edycji, także dokumentu systemowego.
- **Liczniki czatu:** `chat.services.get_unread_message_counts_for_rooms()` zbiorczo liczy wiadomości bez `MessageReadBy` dla bieżącego użytkownika. Widoki dokumentów, głosowań i działań przekazują jeden policzony słownik do kart zamiast wykonywać zapytania w szablonach; wskaźnik `get_unseen_room_ids()` pozostaje oddzielnym kontraktem opartym o `Room.seen_by`.
- **UI i architektura:** Widok siatki dokumentów pokazuje datę i autora utworzenia oraz datę i osobę aktualizującą. Jednorazowe klasy CSS dokumentów zastąpiono istniejącymi utility `tw-*`, a standard czatu i kart zapisano w `docs/UI_STANDARDS.html`.
- **Testy:** Dodano sprawdzenie częściowo przeczytanego pokoju oraz zachowania autora i `updated_by` przy zwykłej i systemowej edycji dokumentu.
- **Uzasadnienie:** Rozdzielenie odpowiedzialności usuwa niepoprawne nadpisywanie autora, centralizuje obliczanie liczników, eliminuje N+1 w szablonach i zachowuje odrębne znaczenie `MessageReadBy` oraz `Room.seen_by`.
- **Spodziewany efekt:** Poprawne dane audytowe dokumentów, dokładne liczniki nieprzeczytanych wiadomości i prostsza, spójna implementacja zgodna z zasadami KISS, DRY i wspólnego pipeline’u UI.

## 2026-09-11: Oznaczenie wiadomości nieprzeczytanych przy wejściu do czatu

- **Zmienione obszary:** payload historii w `chat.services`, renderowanie historii w `chat.js`, wspólny arkusz Tailwind, safelista i `docs/UI_STANDARDS.html`.
- **Co się zmieniło:** Historia pokoju zwraca `read_by_current_user` obliczone przed zbiorczym oznaczeniem wiadomości jako przeczytanych. Frontend nadaje wiadomościom bez wcześniejszego `MessageReadBy` klasę `tw-chat-message--unread-on-entry` i dopiero potem wysyła `messages-mark-read-bulk`.
- **UI:** Wiadomość otrzymuje subtelne tło i lewy akcent bez zmiany wymiarów. Stan pozostaje widoczny podczas bieżącej wizyty i znika po ponownym wejściu, gdy istnieje już `MessageReadBy`.
- **Przypadek brzegowy:** Pojedyncza wiadomość historyczna korzysta ze ścieżki batch, a ścieżka real-time jest wybierana wyłącznie dla wiadomości z `new=true`; dzięki temu pojedyncza historia jest oznaczana i zapisywana jako przeczytana tak samo jak większy batch.
- **Testy:** Test usługi czatu sprawdza oba stany `read_by_current_user`; uruchomiono pełny zestaw 249 testów Jest.
- **Spodziewany efekt:** Użytkownik po wejściu do pokoju widzi, które wiadomości były nowe, bez utrzymywania dodatkowego stanu w bazie i bez zmiany istniejącego protokołu oznaczania odczytu.

## 2026-09-11: Liczniki wiadomości przy obywatelach i na liście pokoi

- **Zmienione obszary:** lista i szczegóły obywateli, widok i szablon listy pokoi czatu, model `Room`, wspólny CSS oraz `docs/UI_STANDARDS.html`.
- **Co się zmieniło:** Istniejące pokoje 1:1 są zbiorczo mapowane na obywateli, a `get_unread_message_counts_for_rooms()` dostarcza dokładne liczniki wiadomości bez `MessageReadBy`. Te same liczniki są przypisywane wszystkim grupom pokoi na stronie czatu.
- **Deduplikacja UI:** Dodano wspólny komponent `.tw-chat-count` i zastosowano go także w dokumentach, działaniach i głosowaniach zamiast lokalnego formatowania liczby.
- **Wydajność:** `Room.find_private_rooms_for_user_pairs()` korzysta z prefetchu członków i stałej liczby zapytań; liczniki są liczone jednym zapytaniem dla całego widoku, bez N+1.
- **Testy:** Dodano test częściowo przeczytanej rozmowy prywatnej przy obywatelu oraz test dokładnego licznika na liście pokoi.
- **Spodziewany efekt:** Użytkownik widzi tę samą, dokładną liczbę nieprzeczytanych wiadomości przy osobie, na kartach modułów i na liście pokoi czatu.

## 2026-09-11: Wzmocnienie granicy wiadomości nieprzeczytanych

- **Problem:** Pierwotne tło mieszało 45% koloru akcentowego z tłem karty i było praktycznie niewidoczne w części motywów.
- **Co się zmieniło:** Przed pierwszą wiadomością nieprzeczytaną przy wejściu dodano separator „Unread”, a wszystkie wiadomości bez wcześniejszego `MessageReadBy` otrzymują pełne tło `accent-muted` i mocniejszy lewy akcent.
- **Logika:** Wspólna funkcja frontendowa `wasUnreadOnEntry()` steruje zarówno separatorem, jak i klasą wiadomości. Wiadomości czasu rzeczywistego nie są zaliczane do historycznej grupy nieprzeczytanych.
- **UI:** Dodano wspólną klasę `.tw-chat-unread-divider`, safelistę Tailwind i zaktualizowano `docs/UI_STANDARDS.html`.
- **Spodziewany efekt:** Po wejściu do pokoju użytkownik natychmiast widzi granicę nowych wiadomości oraz każdą wiadomość, która nie była wcześniej przeczytana.

## 2026-09-11: Sumy nieprzeczytanych wiadomości w działach czatu

- **Zmienione obszary:** `chat.views`, nagłówki kategorii w `chat/chat.html`, wspólny komponent licznika i `docs/UI_STANDARDS.html`.
- **Co się zmieniło:** Po zbiorczym policzeniu wiadomości bez `MessageReadBy` widok sumuje wartości dla działów Public, Activities, Referendums, Documents i Private, obejmując pokoje aktywne oraz archiwalne.
- **Architektura:** Sumowanie wykorzystuje obiekty pokoi już pobrane do renderowania i nie wykonuje dodatkowych zapytań. Słownik `chat_section_unread_counts` jest jedynym źródłem danych dla nagłówków.
- **UI:** Statyczny wariant `.tw-chat-count--section` umieszcza sumę bezpośrednio po nazwie działu i jest ukrywany dla zera.
- **Testy:** Test widoku czatu sprawdza sumę trzech nieprzeczytanych wiadomości z dwóch pokoi oraz osobny licznik pokoju.
- **Spodziewany efekt:** Użytkownik może ocenić liczbę nowych wiadomości w każdym obszarze jeszcze przed rozwinięciem działu.

## 2026-10-31: Aktualizacja pinow zaleznosci bezpieczenstwa Wikikracji

- **Zmienione obszary:** `requirements.txt`.
- **Co sie zmienilo:** `msgpack` zaktualizowano z `1.2.1` do `1.2.4`, a `setuptools` z `80.9.0` do `84.1.0`; `urllib3==2.8.0` pozostawiono bez zmian.
- **Uzasadnienie:** VulnerabilityReport dla aktywnego digestu Wikikracji zglaszal High dla msgpack oraz vendored `jaraco.context`/`wheel` powiazanych z setuptools. Poprawki wymagaja nowego obrazu; aktywnego obrazu ani wdrozen nie zmieniano.
- **Weryfikacja:** `.venv` uzywa Python `3.14.3`; `pip check` nie wykryl niespojnosci, a parser potwierdzil zadane piny. `.venv` nadal zawiera poprzednie wersje bibliotek, wiec nie jest to test nowych pakietow. Nie instalowano pakietow, nie uruchamiano testow ani builda.
- **Spodziewany efekt:** Nastepny obraz bedzie zawieral poprawione wersje zaleznosci aplikacyjnej; CI, skan nowego digestu i rollout pozostaja do wykonania.

## 2026-10-31: Usuniecie starych globalnych pakietow z runtime Wikikracji

- **Zmienione obszary:** `Dockerfile`.
- **Co sie zmienilo:** Etap runtime usuwa globalne kopie `msgpack`, `setuptools`, `urllib3` i `pip` z obrazu bazowego przed skopiowaniem zaleznosci aplikacji. Build sprawdza, ze pozostaja poprawione wersje z user-site i ze `pip` nie jest dostepny w runtime.
- **Uzasadnienie:** Trivy nadal raportowal stare wersje z warstwy bazowej aktywnego digestu, mimo ze aplikacja importowala poprawione kopie z `/root/.local`. Runtime nie potrzebuje menedzera pakietow.
- **Weryfikacja:** `docker buildx build --check --pull=false --network=none` nie zglosil bledow Dockerfile. Nie zbudowano ani nie przeskanowano obrazu lokalnie; pelny build i SBOM wymagaja CI po pushu. `git diff --check` przechodzi.
- **Spodziewany efekt:** Nowy obraz powinien zawierac tylko poprawione kopie tych pakietow, ograniczyc skanerowe residual findings i usunac `pip` z runtime. Flux image automation wdrozy go tylko na instancjach 1-2.

## 2026-11-03: Umieszczenie próśb o dołączenie przy działaniach w digest

- **Zmienione obszary:** HTML i tekstowy szablon digestu, składanie jego sekcji, testy oraz przykład `test.html`.
- **Co się zmieniło:** tytuł digestu jest pierwszym elementem nagłówka; oczekujący pomocnicy są wyświetlani przy odpowiadającym im działaniu w sekcji działań, także gdy digest nie zawiera innej aktywności.
- **Weryfikacja:** przeszły testy `home/test_email_digest.py` (38 testów) oraz Ruff dla zmienionych plików Pythona.
- **Spodziewany efekt:** powiadomienie o chęci dołączenia wskazuje bezpośrednio działanie, którego dotyczy.

## 2026-11-03: Digest pomija zakończone działania w prośbach o dołączenie do zespołu

- **Zmienione obszary:** sekcja próśb o dołączenie do zespołów w daily digest oraz jej test integracyjny.
- **Co się zmieniło:** lista głosujących za dołączeniem uwzględnia tylko aktywne działania; test sprawdza pominięcie działań ukończonych i anulowanych.
- **Uzasadnienie:** zakończone działania nie przyjmują już nowych członków zespołu, więc nie powinny generować nieaktualnych powiadomień.
- **Spodziewany efekt:** digest zawiera prośby tylko dla aktywnych działań.

## 2026-11-03: Strefy zagnieżdżania podzadań

- **Zmienione obszary:** widok szczegółów zadania, interakcje drag-and-drop podzadań i testy.
- **Co się zmieniło:** Podczas przeciągania dostępne listy zagnieżdżonych podzadań otrzymują przerywaną ramkę w kolorze subtelnego obramowania. Jej rozmiar pozostaje stały także wtedy, gdy Sortable umieszcza w niej przeciągane zadanie, a puste cele zachowują takie samo wcięcie jak zagnieżdżone podzadania. Ramka nadrzędnego zadania rezerwuje wysokość przeciąganego podzadania po najechaniu na jego strefę zagnieżdżenia. Sortowanie podzadań używa trybu fallback Sortable, aby pokazywać placeholder podczas przeciągania. Tag `spaceless` usuwa białe znaki tworzące tekstowe węzły bezpośrednio w listach HTML.
- **Fokus formularza:** Pole tytułu podzadania otrzymało `autofocus`, obsługiwane przez wspólny modal po otwarciu.
- **Uzasadnienie:** Rozszerzenie widocznych celów drag-and-drop ułatwia przenoszenie podzadań bez zmiany obowiązującego limitu jednego poziomu zagnieżdżenia.
- **Weryfikacja:** Przeszły testy Jest dla interakcji podzadań, 11 testów Django `TaskSubtaskViewTest`, `regression_scan.py` i `ui_guard.py`; przebudowano CSS Tailwind.

## 2026-11-06: Ochrona obrazów używanych w czacie i dokumentach

- **Zmienione obszary:** obsługa mediów Board, routing mediów oraz testy dostępu.
- **Co się zmieniło:** Dodano dedykowany endpoint dla `/media/uploads/`. Obraz jest serwowany tylko wtedy, gdy jest używany przez dokument widoczny dla bieżącego użytkownika albo wiadomość z dostępnego mu pokoju czatu. Niepowiązane uploady i pliki spoza dozwolonych typów obrazu zwracają 404. Odpowiedzi mają `private, no-store` i `X-Content-Type-Options: nosniff`.
- **Dokumentacja wyjątków:** Doprecyzowano świadomie zaakceptowane ryzyka dotyczące aktywnego HTML/stopki oraz kolizji kodów weryfikacyjnych; te decyzje produktowe pozostają poza zakresem tej poprawki.
- **Testy:** `tests/test_board.py` — 77 testów; Ruff i `manage.py check` przechodzą.
- **Uzasadnienie:** Ogólny fallback `MEDIA_ROOT` nie znał widoczności dokumentu ani członkostwa w pokoju, przez co URL obrazu omijał te kontrole.
- **Spodziewany efekt:** Osoby niezalogowane nadal widzą obrazy z publicznych dokumentów, a obrazy z dokumentów grupowych i prywatnych wiadomości nie są dostępne poza właściwym zakresem.

## 2026-11-07: Zachowanie historycznych potwierdzeń odczytu w czacie

- **Zmienione obszary:** `chat.notifications` oraz testy powiadomień czatu.
- **Co się zmieniło:** Przy obsłudze nowej wiadomości dla offline’owych uczestników czyszczony jest stan przeczytania pokoju (`Room.seen_by`), ale nie są już usuwane ich historyczne wpisy `MessageReadBy`.
- **Testy:** Dodano regresję sprawdzającą zachowanie potwierdzenia wiadomości i wyczyszczenie stanu pokoju; `chat/tests/test_notifications.py` — 10 testów, Ruff dla zmienionych plików przechodzi.
- **Uzasadnienie:** Usuwanie wszystkich potwierdzeń odbiorcy w pokoju powodowało, że po powrocie do czatu w liczniku przeczytań zostawały tylko wpisy dodane ponownie przez aktualnie czytające osoby.
- **Spodziewany efekt:** Licznik nadal uwzględnia osoby, które przeczytały starsze wiadomości; nowa wiadomość pozostaje nieprzeczytana dla offline’owego odbiorcy.

## 2026-11-08: Uporządkowanie odnośników i helperów frontendowych

- **Zmienione obszary:** README oraz globalny skrypt `home/static/home/js/app.js`.
- **Co się zmieniło:** Zaktualizowano wersję Django i poprawiono odnośnik do dokumentacji powiadomień; usunięto nieaktualny odnośnik TODO. `app.js` korzysta teraz ze wspólnego `wkOnReady` z `dom-utils.js` bez lokalnego fallbacku. Usunięto nieużywany w repozytorium alias `initSortButtonResponsiveness`.
- **Uzasadnienie:** README wskazywał niezgodną wersję zależności i nieistniejące ścieżki, a wspólny helper był już ładowany przed `app.js`. Alias nie miał lokalnych wywołań.
- **Weryfikacja:** 6 ukierunkowanych zestawów Jest (48 testów), `scripts/regression_scan.py`, `scripts/ui_guard.py` oraz `git diff --check` przechodzą.
- **Spodziewany efekt:** Mniej nieaktualnych odnośników i jedna lokalna definicja `wkOnReady`, bez zmiany zachowania przy standardowym ładowaniu strony.

## 2026-11-08: Poprawny stan głosowania w teście digestu

- **Zmienione obszary:** fixture testu e-maila o nieopłaconej składce.
- **Co się zmieniło:** Dane referendum w teście ustawiają aktywny status głosowania i termin końcowy równy bieżącemu dniu testowemu.
- **Uzasadnienie:** Test oczekiwał sekcji o restarcie, ale tworzył obiekt z domyślnym statusem propozycji i bez daty końca. Produkcyjny digest prawidłowo pomija takie obiekty.
- **Weryfikacja:** pełny runner z `--no-playwright`: Ruff, Django check, kompilacja tłumaczeń, collectstatic do katalogu tymczasowego, 1554 testy pytest oraz 335 testów Jest przechodzą. Playwright pominięty, ponieważ `.env.local` nie zawiera `E2E_BASE_URL`.
- **Spodziewany efekt:** Test sprawdza kolejność sekcji digestu przy użyciu referendum kwalifikującego się do przypomnienia.

## 2026-11-08: Usunięcie zbędnego pola adresu partnera i dokładniejsze geokodowanie

- **Zmienione obszary:** model, migracja, formularze i widok szczegółów partnera, mapa oraz dopasowywanie ulic w geokoderze.
- **Co się zmieniło:** Usunięto zbędne pole „Address” z modelu partnera, bazy danych, formularzy, widoku szczegółów i danych mapy. Dopasowanie ulic obsługuje teraz prefiksy typu „ul.”/„al.” oraz różnice w polskich znakach.
- **Uzasadnienie:** Adres lokalizacji jest wprowadzany w osobnych polach miejscowości, ulicy i numeru domu. Geokoder odrzucał poprawny wynik, gdy nazwa ulicy w odpowiedzi różniła się tylko prefiksem lub diakrytykami, po czym używał współrzędnych miasta.
- **Weryfikacja:** 13 ukierunkowanych testów pytest, `makemigrations --check`, Django check, Ruff, budowanie CSS, `regression_scan.py` i `ui_guard.py` przechodzą.
- **Spodziewany efekt:** Formularz ma jedno źródło adresu, a potwierdzone lokalizacje uliczne częściej trafiają na dokładne współrzędne zamiast centrum miasta.

## 2026-11-19: Natychmiastowe ładowanie nowych obrazów czatu

- **Zmienione obszary:** renderowanie nowych i edytowanych załączników w czacie oraz test regresji frontendowej.
- **Co się zmieniło:** Obrazy w optymistycznie wyświetlanych nowych wiadomościach i właśnie dodawane przy edycji są ładowane natychmiast; obrazy starszych wiadomości nadal korzystają z lazy loading.
- **Uzasadnienie:** Odroczenie ładowania nowo dodanego obrazu mogło pozostawić placeholder do czasu ponownego renderowania po odświeżeniu strony.
- **Weryfikacja:** 10 ukierunkowanych testów Jest, `npm run build:css`, `scripts/regression_scan.py`, `scripts/ui_guard.py` i `git diff --check` przechodzą.
- **Spodziewany efekt:** Załącznik obrazkowy jest widoczny zaraz po wysłaniu wiadomości, bez pogarszania ładowania historii czatu.

## 2026-11-10: Precyzja kwot i nazwa modułu Zasoby

- **Zmienione obszary:** aktywność finansowa, widoki transakcji i płatności, raporty, kafel podsumowania finansów, etykiety modułu oraz polskie tłumaczenia.
- **Co się zmieniło:** Kwoty są formatowane zgodnie z `decimal_places` waluty w aktywności, transakcjach, płatnościach, raportach i podsumowaniu. Nazwa modułu, etykiety transakcji w aktywności oraz kategoria powiadomień zmieniły się z „Finanse” na „Zasoby”; tytuł podsumowania finansowego pozostaje bez zmian.
- **Uzasadnienie:** Poprzednie formatowanie nie korzystało z precyzji skonfigurowanej dla danej waluty, a użytkownik poprosił o zmianę nazwy modułu.
- **Weryfikacja:** 90 testów `bookkeeping/tests/test_payment_plans.py` i `bookkeeping/tests/test_views.py`, test podsumowania dashboardu, Ruff, kompilacja tłumaczeń, `npm run build:css`, regression scan, UI guard i `git diff --check` przechodzą.
- **Spodziewany efekt:** Kwoty mają właściwą liczbę miejsc dziesiętnych, a moduł i jego etykiety aktywności/powiadomień nazywają się „Zasoby”.

## 2026-11-10: Wyjaśnienie zablokowanych pól reguły cyklicznej

- **Zmienione obszary:** formularz reguły cyklicznej, polskie tłumaczenie i test widoku.
- **Co się zmieniło:** Pola kierunku, częstotliwości i pierwszej daty pozostają nieedytowalne; są teraz wyszarzone, a formularz wyjaśnia, że ich zmiana wymaga zakończenia reguły i utworzenia nowej.
- **Uzasadnienie:** Wcześniejszy formularz blokował te pola bez widocznego wyjaśnienia.
- **Weryfikacja:** Ukierunkowany test formularza (1 zaliczony), kompilacja tłumaczeń, `npm run build:css`, `regression_scan.py`, `ui_guard.py` i `git diff --check` przechodzą.
- **Spodziewany efekt:** Ograniczenie jest widoczne i zrozumiałe, bez zmiany logiki harmonogramu.

## 2026-11-10: Opcja usuwania partnera w zasobach

- **Zmienione obszary:** akcje na stronie szczegółów partnera i test widoku.
- **Co się zmieniło:** Dodano ikonę usuwania prowadzącą do istniejącego ekranu potwierdzenia.
- **Uzasadnienie:** Brakowało dostępnej z interfejsu akcji, mimo że endpoint usuwania oraz ochrona rekordów powiązanych z finansami już istniały.
- **Weryfikacja:** Ukierunkowany test widoku (1 zaliczony), `npm run build:css`, `scripts/regression_scan.py`, `scripts/ui_guard.py` i `git diff --check` przechodzą.
- **Spodziewany efekt:** Partnera można usunąć z poziomu szczegółów, a dotychczasowe zabezpieczenia usunięcia pozostają aktywne.

## 2026-11-09: Dokładne lokalizacje zasobów na mapie

- **Zmienione obszary:** rekordy zasobów przekazywane do mapy i testy mapy.
- **Co się zmieniło:** Rekord zasobu uwzględnia ulicę i numer domu w zapytaniu geokodera oraz etykiecie widocznej dla członka. Goście otrzymują znaczniki z dokładnymi współrzędnymi; numer mieszkania nie jest ujawniany.
- **Uzasadnienie:** Użytkownik zdecydował, że mapa ma pokazywać dokładne lokalizacje zasobów.
- **Weryfikacja:** 16 testów mapy, Django check, Ruff, budowanie CSS, `regression_scan.py` i `ui_guard.py` przechodzą.
- **Spodziewany efekt:** Zasoby z pełnym adresem są geokodowane na poziomie ulicy i numeru domu, bez zmiany filtrów widoczności zasobów.

## 2026-11-09: Ograniczenie mapy do aktywnych członków

- **Zmienione obszary:** widok mapy społeczności i endpoint danych mapy.
- **Co się zmieniło:** Strona mapy i endpoint przekierowują niezalogowanych oraz użytkowników nieaktywnych do logowania. Goście nie otrzymują już nawet samych współrzędnych.
- **Uzasadnienie:** Użytkownik zdecydował o wyłączeniu mapy dla gości.
- **Weryfikacja:** 8 ukierunkowanych testów mapy i strony głównej, Django check oraz Ruff przechodzą.
- **Spodziewany efekt:** Dokładne lokalizacje są dostępne wyłącznie dla aktywnych członków; publiczna strona główna nadal nie renderuje mapy.

## 2026-11-09: Interakcja ze znacznikami w nakładającym się klastrze

- **Zmienione obszary:** interakcja kliknięć znacznika na mapie społeczności.
- **Co się zmieniło:** Pierwszy klik otwiera dymek; kolejny klik przybliża mapę i centruje kliknięty znacznik, którego pozycja jest wyliczana dla docelowego poziomu zoomu.
- **Uzasadnienie:** Odsunięte znaczniki klastra zmieniają położenie podczas powiększania, więc użycie ich starej pozycji przesuwało wycentrowanie.
- **Weryfikacja:** 5 testów Jest dla mapy oraz `build:css`, `regression_scan.py` i `ui_guard.py` przechodzą.
- **Spodziewany efekt:** Pojedynczy klik pokazuje informacje; ponowny klik lub dwuklik przybliża mapę z klikniętym znacznikiem w centrum.

## 2026-11-25: Własne wiadomości czatu a licznik aktywności

- **Zmienione obszary:** przygotowanie wpisów czatu do feedu aktywności oraz test licznika.
- **Co się zmieniło:** Feed traktuje wiadomość wysłaną przez bieżącego użytkownika jako przeczytaną, nawet gdy nie ma rekordu `MessageReadBy`; ustala to jednym zapytaniem obejmującym własne wiadomości i zapisane potwierdzenia odczytu.
- **Uzasadnienie:** Lokalna baza pokazała, że jedna nowa wiadomość przychodząca dawała licznik `2`, ponieważ feed doliczał również wcześniejszą wiadomość napisaną przez odbiorcę.
- **Weryfikacja:** Test sprawdza, że własna wiadomość nie zwiększa licznika, a jedna nowa wiadomość przychodząca zwiększa go dokładnie o jeden.
- **Spodziewany efekt:** Licznik dzwonka jest zgodny z logiką czatu i nie traktuje własnych wiadomości jako nieprzeczytanych.

## 2026-11-25: Horyzont spotkań w codziennym mailu

- **Zmienione obszary:** filtr nadchodzących spotkań w digescie oraz test maila.
- **Co się zmieniło:** Skrócono zakres uwzględniania nadchodzących spotkań z 3 do 2 dni; test sprawdza spotkanie poza nowym zakresem.
- **Uzasadnienie:** Użytkownik poprosił o zmianę powiadomienia w codziennym mailu na 2 dni przed terminem.
- **Weryfikacja:** Ukierunkowany test digestu.
- **Spodziewany efekt:** Codzienny mail pokazuje jako nadchodzące spotkania rozpoczynające się w ciągu najbliższych 2 dni.

## 2026-11-09: Odległość od adresu profilu

- **Zmienione obszary:** payload mapy dla aktywnego członka, obliczenia frontendowe, dymki znaczników i tłumaczenie.
- **Co się zmieniło:** API przekazuje współrzędne własnego profilu, a mapa oblicza odległość w linii prostej wzorem Haversine i pokazuje ją w dymkach z etykietą „Przybliżona odległość w linii prostej”. Współrzędne nie są zapisywane ani wysyłane dodatkowo przez przeglądarkę.
- **Uzasadnienie:** Użytkownik wskazał adres profilu jako punkt odniesienia i zaakceptował przybliżoną odległość.
- **Weryfikacja:** 11 ukierunkowanych testów pytest, 6 testów Jest, kompilacja tłumaczeń, Django check, Ruff, budowanie CSS, `regression_scan.py` i `ui_guard.py` przechodzą.
- **Spodziewany efekt:** Aktywny członek widzi przy znacznikach dystans od lokalizacji wynikającej z jego adresu profilowego; gdy nie ma współrzędnych profilu, dystans nie jest pokazywany.

## 2026-11-09: Zoom kółkiem na dużej mapie

- **Zmienione obszary:** inicjalizacja mapy społeczności i testy interakcji mapy.
- **Co się zmieniło:** Włączono `scrollWheelZoom` na pełnej mapie; w podglądzie mapy na pulpicie pozostał wyłączony.
- **Uzasadnienie:** Użytkownik poprosił o przybliżanie i oddalanie dużej mapy kółkiem myszy.
- **Weryfikacja:** 5 testów Jest dla mapy, `build:css`, `regression_scan.py` i `ui_guard.py` przechodzą.
- **Spodziewany efekt:** Kółko myszy przybliża i oddala pełną mapę bez przechwytywania przewijania strony w kafelku pulpitu.

## 2026-11-09: Kontrast i motyw dymków mapy

- **Zmienione obszary:** wspólne style Leaflet w pipeline Tailwind oraz treść dymków mapy.
- **Co się zmieniło:** Tło i tekst dymków korzystają z tokenów motywu; linki używają koloru akcentu, a opisy w dymku mocniejszego koloru tekstu zamiast bladego `text-muted`.
- **Uzasadnienie:** Domyślne białe tło Leaflet nie zmieniało się wraz z motywem, przez co jasne opisy traciły kontrast.
- **Weryfikacja:** 6 testów Jest, `build:css`, `regression_scan.py` i `ui_guard.py` przechodzą.
- **Spodziewany efekt:** Dymek pozostaje czytelny w jasnym i ciemnym motywie.

## 2026-11-09: Wyjątek UI guard dla mockupu digestu

- **Zmienione obszary:** lista wyjątków w `scripts/ui_guard.py`.
- **Co się zmieniło:** Dodano `docs/DAILY_DIGEST_MOCK.html` do istniejącej listy samodzielnych mockupów e-mailowych, które używają osadzonych stylów poza produkcyjnym pipeline'em Tailwind.
- **Uzasadnienie:** UI guard zgłaszał style i lokalną klasę prezentacyjną w mockupie, mimo że takie mockupy są już objęte wyjątkiem.
- **Weryfikacja:** Ruff, regression scan, UI guard, kontrola Django, kompilacja tłumaczeń, collectstatic, 1561 testów pytest i 336 testów Jest przeszły w `scripts/run_tests.py`. Playwright nie wystartował, bo nie ustawiono `E2E_BASE_URL`.
- **Spodziewany efekt:** Mockup przechodzi kontrolę UI bez przenoszenia izolowanych styli e-maila do produkcyjnego arkusza Tailwind.

## 2026-12-15: Domyślne ograniczenie mediów i aktualizacja zależności bezpieczeństwa

- **Zmienione obszary:** routing `/media/`, serwowanie awatarów i zasobów brandingowych, testy mediów, `requirements.txt` i bazowy obraz Docker.
- **Co się zmieniło:** Usunięto publiczny catch-all `/media/`; bezpośrednie pliki wersji dokumentów, transkrypcji i nieznane prefiksy nie są już serwowane. Awatary są dostępne dla zalogowanych aktywnych użytkowników, publiczne pozostają wyłącznie aktualne i pochodne zasoby brandingowe, a proponowane logo wymaga zalogowania. Zaktualizowano Django do 6.0.11, PyJWT do 2.15.1 i bazę do `python:3.14.11-alpine3.25`.
- **Uzasadnienie:** Bezpośrednie ścieżki pod `board/versions/` i `transkrypcje/` omijały obiektowe kontrole dostępu, a zależności oraz poprzedni obraz bazowy zawierały znane podatności.
- **Weryfikacja:** 6 ukierunkowanych testów mediów i 2 testy tokenów LiveKit przechodzą; Ruff przechodzi; obraz Docker buduje się, zawiera Python 3.14.11/Django 6.0.11/PyJWT 2.15.1, `manage.py check` nie zgłasza problemów, a Trivy nie znajduje podatności HIGH/CRITICAL. Pełny pytest w czystej kopii HEAD z tą zmianą dał 1679 zaliczonych i 20 niezaliczonych; te same 20 testów nie przechodzą w nienaruszonym HEAD oraz na Django 6.0.9, więc nie są regresją tej aktualizacji.
- **Spodziewany efekt:** Prywatne kopie wersji i pliki robocze transkrypcji nie są dostępne przez bezpośrednie URL-e, legalne zasoby publiczne nadal działają, a produkcyjny obraz nie zawiera znanych podatności HIGH/CRITICAL w zakresie skanu Trivy.

## 2026-12-17: Serwerowy lease własności mediów rozmowy grupowej

- **Zmienione obszary:** lease własności w `obywatele/services.py`, token i heartbeat w `obywatele/views/audio.py`, klient `citizens_list.js`, testy Django i Jest oraz dokumentacja `docs/AUDIO.md`.
- **Co się zmieniło:** Dokładnie jedna sesja na parę (pokój, użytkownik) jest właścicielem mediów — publikuje mikrofon, odtwarza zdalne audio i zasila transkrypcję; pozostałe zakładki/urządzenia są pasywne, ale widzą stan pokoju i mogą udostępniać ekran. Lease w cache przejmowany atomowo (`cache.add`, first-owner-wins), odnawiany heartbeatami readiness, które zwracają `is_owner` i pozwalają pasywnej sesji przejąć własność po wygaśnięciu lease znikniętego właściciela. Klient wykrywa zmianę `is_owner` i reconnectuje pokój, a token sesji pasywnej nie zawiera `microphone` w `canPublishSources`. Po drodze naprawiono błędy pierwszej wersji: duplikat deklaracji `isAudioOwner` wyłączający cały skrypt (dlatego audio i udostępnianie ekranu w ogóle nie działały), odczyt własności z nieistniejącego pola odpowiedzi, brak odnawiania lease, martwe helpery broadcastu oraz nadpisywanie preferencji mikrofonu przez sesję pasywną.
- **Uzasadnienie:** Dwie zakładki tego samego konta dotychczas powielały strumień dźwięku (każda publikowała mikrofon i odtwarzała zdalne audio); koordynacja musi być serwerowa, bo obejmuje też inne przeglądarki i urządzenia.
- **Weryfikacja:** 32 testy Django widoku audio (w tym 5 nowych dla lease: first-owner-wins, heartbeat, przejęcie po wygaśnięciu, zwolnienie przy leave) oraz 38 testów Jest (w tym 3 nowe: sesja pasywna nie publikuje ani nie odtwarza, właściciel publikuje i odtwarza, utrata własności rozłącza pokój do renegocjacji) przechodzą.
- **Spodziewany efekt:** Konto ma jeden strumień audio niezależnie od liczby otwartych zakładek; po zamknięciu zakładki właściciela inna przejmuje dźwięk automatycznie w ciągu około minuty.

{% endraw %}
