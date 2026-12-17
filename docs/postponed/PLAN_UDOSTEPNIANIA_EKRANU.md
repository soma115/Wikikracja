# Plan udostępniania ekranu w rozmowie grupowej

## Cel

Uczestnicy rozmowy głosowej (LiveKit) mogą udostępniać swój ekran — obraz oraz opcjonalnie dźwięk karty/systemu — pozostałym uczestnikom rozmowy. Funkcja jest rozszerzeniem istniejącego, globalnego czatu głosowego: działa w tym samym pokoju LiveKit, na tych samych zasadach obecności i bez zmian w schemacie bazy danych.

## Decyzje projektowe (uzgodnione)

- **Miejsce wideo:** modal/overlay z `hx-preserve` (przetrwa nawigację HTMX tak jak sterowanie audio). **Overlay otwiera się automatycznie u wszystkich słuchających, gdy ktoś zaczyna udostępniać** — oglądanie nie wymaga żadnego kliknięcia. Wskaźnik w topbarze pozostaje jako sposób ręcznego otwarcia (np. po świadomym zamknięciu).
- **Jeden nadawca naraz (zmiana decyzji po implementacji):** początkowo planowano wiele jednoczesnych transmisji (natywna cecha LiveKit); po wdrożeniu użytkownik zdecydował o semantyce przejmowania — **ostatni wygrywa**. Koordynacja jest czysto kliencka (`canPublishData` pozostaje `False`, zero zmian backendu): klient zapamiętuje moment startu własnej publikacji oraz czas pojawienia się i `sid` każdego zdalnego screen share; gdy zdalna transmisja jest wyraźnie nowsza (ponad 1 s po starcie własnej) albo wygrywa rozstrzyganie remisu (okno ±1 s, porównanie `sid` — deterministycznie, dokładnie jeden klient ustępuje), własne udostępnianie jest kończone, a nadawca dostaje powiadomienie toast z imieniem przejmującego. Wiele kafelków może więc wystąpić co najwyżej przejściowo lub przy pominiętym zdarzeniu.
- **Dźwięk ekranu:** tak — udostępnianie obejmuje dźwięk karty/systemu (`screen_share_audio`), o ile przeglądarka i wybór użytkownika w oknie systemowego pickera na to pozwalają.
- **Subskrypcja wideo:** `adaptiveStream` + `dynacast` w opcjach `Room` — LiveKit sam wstrzymuje warstwy wideo, których nikt nie ogląda (overlay zamknięty/ukryty). Nie piszemy własnego zarządzania subskrypcjami.

## Kontekst techniczny (stan obecny)

- Klient: `obywatele/static/obywatele/js/citizens_list.js` — singleton w topbarze (`home/templates/home/base.html`), przyciski join/mute z `hx-preserve`; zdalne tory audio trafiają do ukrytego `#citizens-audio-tracks` (też `hx-preserve`).
- Token (`obywatele/views.py` → `citizens_audio_token`) ma grant `video` z `canPublishSources: ['microphone']` — bez rozszerzenia publikacja ekranu zostanie odrzucona przez serwer LiveKit.
- Obsługa `TrackSubscribed` odrzuca dziś wszystko poza `kind === 'audio'`; tory wideo wymagają nowej ścieżki.
- Stan obecności/gotowości (cache w `obywatele/services.py`) służy kworum pokoju i wskaźnikom mikrofonu; **nie rozszerzamy go** o stan udostępniania — informacja o tym, kto nadaje, pochodzi wyłącznie z publikacji torów LiveKit (dostępnej po dołączeniu do pokoju). Ewentualny znacznik „udostępnia" na liście obywateli to osobne, opcjonalne rozszerzenie (poza zakresem v1).
- Serwer LiveKit v1.13.11 (self-hosted, docker-compose) nie wymaga zmian konfiguracji — screen share to standardowy tor WebRTC.

## Wymagania docelowe

### Backend

- Token dokłada do `canPublishSources` wartości `screen_share` i `screen_share_audio` (obok `microphone`); `canPublishData` pozostaje `False`.
- Token zawiera pole `name` z nazwą wyświetlaną użytkownika — potrzebne do podpisów kafelków wideo (informacja i tak jawna dla uczestników pokoju przez listę obywateli, więc bez nowej ekspozycji danych).
- Żadnych zmian schematu bazy, migracji, kontraktu sesji gotowości ani broadcastów websocket.

### Publikacja (nadawca)

- Trzeci przycisk w topbarze (ikona ekranu) obok join/mute, zgodny z istniejącym wzorcem stanów (aria-pressed, title/aria-label, klasy `tw-`); ukryty lub wyłączony, gdy `navigator.mediaDevices.getDisplayMedia` jest niedostępne (mobile — oglądanie nadal działa).
- Publikacja przez `room.localParticipant.setScreenShareEnabled(true, {audio: true, systemAudio: 'include'})`. Brak toru audio (użytkownik nie zaznaczył udostępnienia dźwięku albo przeglądarka nie wspiera) nie jest błędem — kontynuujemy sam obraz.
- Kliknięcie bez dołączonego pokoju dołącza do rozmowy i od razu zaczyna udostępniać — analogicznie do przycisku mikrofonu.
- Zatrzymanie z poziomu natywnego paska przeglądarki („stop sharing") musi być wykryte (koniec toru / `LocalTrackUnpublished`) i zsynchronizowane ze stanem przycisku.
- Leave z rozmowy, rozłączenie i `pagehide` zawsze kończą publikację ekranu i sprzątają elementy wideo.
- Preferencja udostępniania **nie jest** zapamiętywana między sesjami — każda sesja zaczyna bez udostępniania (udostępnianie ekranu nie może włączać się „samo" po reloadzie).

### Odbiór (overlay)

- Overlay/modal z `hx-preserve`: siatka kafelków wideo (auto-fit), jeden kafelek na aktywne źródło `screen_share`; podpis z `name` uczestnika. Zamknięcie ukrywa overlay, ale nie zrywa subskrypcji — dzięki `adaptiveStream` wideo i tak zatrzymuje się, gdy element jest niewidoczny.
- **Automatyczne otwarcie:** overlay otwiera się u słuchającego bez kliknięcia, gdy w pokoju pojawia się pierwsza zdalna publikacja ekranu (przejście liczby zdalnych źródeł z 0 na 1+). Dotyczy wyłącznie uczestników połączonych z pokojem — osoby niedołączone niczego nie widzą (zgodnie z decyzją o braku rozszerzania stanu backendu).
- **Świadome zamknięcie wygrywa z automatem:** ręczne zamknięcie overlayu tłumi automatyczne otwieranie do końca bieżącego „epizodu" udostępniania — dopiero gdy wszystkie zdalne transmisje znikną (liczba źródeł spadnie do 0), tłumienie się resetuje i kolejne udostępnienie znowu otworzy overlay automatycznie. Nowi nadawcy dołączający w trakcie epizodu nie wywołują ponownego auto-otwarcia.
- Auto-otwarcie nie może kraść fokusu klawiatury ani przerywać pisania — overlay nie jest modalem blokującym, tylko warstwą nad treścią; zamknięcie zawsze jednym kliknięciem (i klawiszem Escape).
- Własna transmisja nie wymusza auto-otwarcia (nadawca sam zainicjował akcję), ale kafelek podglądu własnej transmisji jest widoczny po otwarciu overlayu.
- Wskaźnik w topbarze (osobny, dyskretny — nie mylić z przyciskiem własnego udostępniania) pojawia się, gdy w pokoju istnieje co najmniej jedna zdalna publikacja ekranu lub trwa własna; jest przyciskiem przełączającym overlay (otwiera i zamyka, `aria-pressed` + etykiety `data-label`/`data-label-hide`).
- Responsywność: na mobile overlay pełnoekranowy, wideo z `object-fit: contain` i zawijaniem; bez poziomego overflow. Kafelek z przyciskiem fullscreen (native fullscreen elementu wideo).
- **Geometria overlayu (dopisek po implementacji, zmiana decyzji 2026-12-18):** na desktopie (`(pointer: fine)` i `min-width: 700px`) overlay da się przeciągać za nagłówek i rozciągać uchwytem w rogu; pozycja/rozmiar zapisywane inline z klamrowaniem do viewportu. **Resize jest zawsze swobodny — pierwotna blokada proporcji przy pojedynczym kafelku została wycofana** (sprzęganie rozmiaru z `videoWidth`/`videoHeight` powodowało przeskoki przy resize okna i wystawanie obrazu przy niskim viewportcie). Zamiast tego rozmiarowanie prowadzi od kontenera: domyślna wysokość overlayu wynika z szerokości (`aspect-ratio: 8 / 5`), a wideo z `object-fit: contain` zawsze mieści się w kafelku w całości — nic nie wystaje poza okienko niezależnie od proporcji nadawanej treści. Na mobile gesty celowo wyłączone — panel i tak jest niemal pełnoekranowy.
- **Widoczność przycisku udostępniania (dopisek po implementacji):** przycisk jest domyślnie ukryty (`tw-d-none` w markupie) i odsłaniany przez JS dopiero po potwierdzeniu `getDisplayMedia` — bez mrygnięcia ikony przy ładowaniu strony na urządzeniach bez wsparcia (m.in. Android).
- `contentHint: 'detail'` dla czytelności tekstu; domyślne parametry enkodowania LiveKit (1080p) jako punkt startowy — ewentualne strojenie bitrate/fps dopiero po testach na żywym łączu.

### Dźwięk udostępnianego ekranu

- Tor `screen_share_audio` jest dołączany i odtwarzany automatycznie jak mikrofon (ukryty kontener audio), niezależnie od stanu overlayu — dźwięk jest częścią miksu rozmowy.
- **Wykluczony z VAD i wskaźników mówienia:** obecna ścieżka traktuje każdy tor audio jak mikrofon — bez filtracji po `track.source`/`publication.source` film odtwarzany przez uczestnika fałszywie zapalałby jego ikonę „mówi". Statystyki utraty pakietów audio mogą go obejmować bez szkody, ale detekcja mówienia — nie.
- **Ryzyko echa:** udostępnienie dźwięku *systemowego* przechwytuje też głosy rozmówców i odsyła je do pokoju. Łagodzenie: (1) w dokumentacji dla użytkownika promować udostępnianie karty zamiast całego ekranu, (2) ~~sprawdzić przy implementacji, czy używana wersja `livekit-client` przekazuje `restrictOwnAudio`/`suppressLocalAudioPlayback` do `getDisplayMedia`~~ — **zweryfikowano:** SDK 2.26.2 obsługuje `restrictOwnAudio` (`AudioCaptureOptions`) i `suppressLocalAudioPlayback` (`ScreenShareCaptureOptions`); `restrictOwnAudio: true` jest włączone przy publikacji. `suppressLocalAudioPlayback` celowo pominięte — wyciszałoby lokalne głośniki nadawcy.

### Aktywność i bezczynność

- Trwające własne udostępnianie oraz oglądanie (overlay otwarty z odtwarzanym wideo) liczą się jako aktywność — inaczej 30-minutowy idle timeout rozłączyłby widza w trakcie prezentacji. Implementacja: okresowe `markAudioActivity()` w trakcie aktywnego udostępniania/oglądania, nie zmiana samego timeoutu.

### Jakość i pasma

- `new sdk.Room({..., adaptiveStream: true, dynacast: true})` — warstwy wideo nieoglądane przez nikogo nie są przesyłane; audio nie jest tym objęte.
- Weryfikacja na devowym serwerze LiveKit (UDP 7882 / TCP fallback 7881) — wideo jest znacznie cięższe od audio; przy słabym łączu degradacja wideo nie może zabierać pasma głosowi (LiveKit priorytetyzuje audio, ale sprawdzić na realnym słabym łączu).

## Etapy

- [x] **Backend tokena:** rozszerzyć `canPublishSources` o `screen_share`/`screen_share_audio`, dodać `name` do JWT; zaktualizować testy w `obywatele/tests/test_views.py` (asercja `canPublishSources` w linii ~985 i nowa asercja `name`). Bez migracji i bez zmian kontraktów.
- [x] **Fundament klienta:** opcje `adaptiveStream`/`dynacast` przy tworzeniu `Room`; rozgałęzienie `TrackSubscribed`/`TrackUnsubscribed` po `kind`/`source` (video → overlay, `screen_share_audio` → bez VAD); sprzątanie elementów wideo przy disconnect/leave/pagehide.
- [x] **Publikacja:** przycisk w topbarze, maszyna stanów (idle/connecting/sharing), integracja z dołączaniem do pokoju, wykrywanie natywnego stopu, feature-detection `getDisplayMedia`.
- [x] **Overlay UI:** kontener z `hx-preserve`, siatka kafelków, podpisy, wskaźnik w topbarze, fullscreen, responsywność; nowe klasy `tw-` i dokumentacja wzorca w `docs/UI_STANDARDS.html` + `docs/UI_DEVELOPMENT_GUIDE.md` (i safelista `tailwind.config.js`, jeśli potrzebna).
- [x] **Dźwięk ekranu:** dołączanie `screen_share_audio` do miksu, filtracja VAD, decyzja o `restrictOwnAudio` po sprawdzeniu wersji SDK.
- [x] **Aktywność:** utrzymywanie sesji przy udostępnianiu/oglądaniu.
- [x] **Tłumaczenia:** nowe stringi po angielsku w szablonach/JS + `makemessages`/`compilemessages`.
- [x] **Testy:** Jest (maszyna stanu przycisku, filtracja torów po source, otwieranie/zamykanie overlayu, wiele publikacji naraz — przy eksporcie testowalnej logiki zgodnie z istniejącym wzorcem `__tests__/citizens_list.test.js`); Django (token); `npm run build:css`; `regression_scan.py`, `check_generated_css.py`, `ui_guard.py`; pełny `scripts/run_tests.py`.
- [x] **Dokumentacja:** rozszerzyć `docs/AUDIO.md` o sekcję udostępniania ekranu (w tym zalecenie karty zamiast systemu przy dźwięku); wpis w `docs/LOG_AI.md` po implementacji.

## Weryfikacja manualna (E2E nie do zautomatyzowania)

`getDisplayMedia` wymaga prawdziwego systemowego pickera — Playwright tego nie obsługuje wiarygodnie, więc protokół ręczny na dwóch profilach przeglądarki (dev, `E2E_BASE_URL` nie dotyczy):

1. A i B w rozmowie → B udostępnia kartę z dźwiękiem → overlay u A otwiera się **bez żadnego kliknięcia**, A widzi i słyszy; A zamyka overlay → wideo zatrzymane (sprawdzić w `chrome://webrtc-internals` brak dekodowania), dźwięk nadal gra; B kończy i zaczyna udostępniać ponownie → overlay u A znowu otwiera się automatycznie.
2. A i B udostępniają na przemian: B zaczyna udostępniać w trakcie transmisji A → udostępnianie A kończy się automatycznie, A dostaje toast „B udostępnia teraz ekran — Twoje udostępnianie zostało zatrzymane", overlay pokazuje tylko kafelek B; potem A może przejąć z powrotem analogicznie. A zamyka overlay w trakcie transmisji B → C zaczyna udostępniać (przejmując od B) → overlay u A **nie** otwiera się automatycznie (tłumienie epizodu), ale A może go otworzyć wskaźnikiem w topbarze.
3. Nawigacja po stronach z otwartym overlayem — wideo nie zrywa (hx-preserve).
4. Natywne „stop sharing" przeglądarki → przycisk i kafelki wracają do stanu spoczynku u obu stron.
5. Udostępnienie dźwięku systemowego → ocena echa głosów rozmówców (zależnie od wsparcia `restrictOwnAudio`).
6. Widok na mobile (bez możliwości nadawania) — overlay pełnoekranowy, brak overflow.
7. Słabe łącze (throttling) — głos pozostaje stabilny kosztem wideo.
8. Oglądanie prezentacji bez interakcji > 30 min — brak rozłączenia z powodu bezczynności.

## Weryfikacja po wdrożeniu na produkcję (2026-12-15)

- [x] Potwierdzić, że wdrożony obraz zawiera funkcję (np. przycisk udostępniania widoczny na desktopie po dołączeniu do rozmowy).
- [x] **Prawdziwy telefon (Android) w sieci komórkowej/WiFi:** dołączenie do rozmowy → ktoś udostępnia → overlay otwiera się automatycznie, panel przy dolnej krawędzi, wideo czytelne, bez poziomego overflow; przycisk udostępniania **nie mryga** przy ładowaniu strony (ukryty na stałe — Android nie ma `getDisplayMedia`).
- [ ] **iPhone (Safari):** to samo oglądanie; jeśli iOS ≥ 27 udostępnia `getDisplayMedia`, sprawdzić dodatkowo publikację z iPhone'a.
- [x] Jeśli na telefonie komórkowym dźwięk/obraz nie dochodzi mimo połączenia sygnałowego — podejrzenie: produkcyjny LiveKit nie ma TURN (`clusters/apps/livekit/configmap.yaml`), symetryczny NAT operatora może blokować media; wtedy rozważyć TURN.
- [ ] **Przejęcie transmisji (po wdrożeniu wersji z koordynacją):** A udostępnia → B zaczyna udostępniać → transmisja A kończy się automatycznie, A widzi toast z imieniem B, overlay u wszystkich pokazuje tylko ekran B; następnie A przejmuje z powrotem. Przy niemal jednoczesnym starcie pozostaje dokładnie jeden nadawca.

## Status

Implementacja zakończona i zweryfikowana lokalnie (pełny `run_tests.py --no-playwright` zielony; testy ręczne desktopowe). Wersja z geometrią overlayu i poprawką mobilną wdrażana na produkcję 2026-12-15 — wyniki weryfikacji powyżej do uzupełnienia po testach na żywym wdrożeniu.

## Kryteria akceptacji

- Uczestnik rozmowy może zacząć i zakończyć udostępnianie ekranu (z dźwiękiem, gdy dostępne) bez przeładowania strony i bez wpływu na mikrofon.
- Po rozpoczęciu udostępniania overlay z wideo pojawia się u wszystkich słuchających automatycznie, bez żadnego kliknięcia; świadome zamknięcie nie jest nadpisywane w trakcie trwania tego samego epizodu udostępniania.
- Jednocześnie aktywna jest co najwyżej jedna transmisja ekranu — nowsza przejmuje: klient, który udostępnia, kończy swoją transmisję, gdy pojawi się nowsza zdalna, i dostaje o tym powiadomienie; rozstrzyganie remisu czasowego jest deterministyczne (właśnie jeden nadawca zostaje).
- Zamknięty overlay nie konsumuje pasma wideo (adaptiveStream/dynacast), a dźwięk ekranu gra niezależnie od overlayu.
- Film udostępniany przez uczestnika nie zapala jego wskaźnika „mówi".
- Żadna preferencja ani stan nie powoduje automatycznego startu udostępniania po reloadzie czy reconnect.
- Brak zmian w schemacie bazy, konfiguracji bezpieczeństwa ani kontraktach websocket/sesji gotowości; wszystkie dotychczasowe testy przechodzą.
