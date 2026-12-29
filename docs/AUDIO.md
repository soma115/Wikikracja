# Audio — rozmowa grupowa (LiveKit)

Rozmowa grupowa na liście obywateli działa przez LiveKit (WebRTC). Klient
(`obywatele/static/obywatele/js/citizens_list.js`) pobiera token z backendu,
dołącza do pokoju i odtwarza zdalne ścieżki audio. Serwer LiveKit jest
własny/self-hosted; konfiguracja połączenia to `LIVEKIT_URL`,
`LIVEKIT_API_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET` i
`LIVEKIT_INSTANCE_NUMBER` (zob. `.env.example`).

## Własność mediów dla konta (media ownership)

Jedno konto może być otwarte w kilku zakładkach lub na kilku urządzeniach,
ale **dokładnie jedna sesja na parę (pokój, użytkownik)** jest właścicielem
mediów: publikuje mikrofon, odtwarza zdalne audio i zasila transkrypcję.
Pozostałe sesje są pasywne — nie publikują mikrofonu i nie podpinają zdalnych
torów audio do `<audio>`, dzięki czemu dwie zakładki nie powielają strumienia.
Sesje pasywne nadal widzą stan pokoju i mogą publikować oraz oglądać
udostępnianie ekranu.

Implementacja to serwerowy lease w cache (`obywatele/services.py`,
klucz `<room>:audio-ownership:<user_id>` przechowujący `session_id`):

- **Przejęcie:** atomowe `cache.add` — wygrywa pierwsza żywa sesja
  (first-owner-wins); samo otwarcie drugiej zakładki nie kradnie dźwięku.
- **Odnawianie:** heartbeat readiness (`POST /obywatele/audio/session/`,
  co 30 s z klienta) odnawia lease właściciela i zwraca `is_owner` w
  odpowiedzi. TTL lease to `AUDIO_OWNERSHIP_TTL_SECONDS` (90 s) — z zapasem
  ponad interwał heartbeatu także przy tłumieniu timerów zakładek w tle —
  więc ani pominięty heartbeat, ani throttling nie odbierają własności.
- **Zwalnianie przy handoffie:** heartbeat z `handoff: true` to ostatni
  heartbeat sesji przed unloadem strony (`pagehide` przy nawigacji,
  przeładowaniu albo zamknięciu) — nie odnawia on lease, tylko zwalnia go,
  o ile należy do tej sesji. Bez tego handoff odnawiałby lease do pełnych
  90 s dokładnie w momencie śmierci sesji, a odtworzona po pełnej nawigacji
  sesja (nowe `session_id`) lądowała w roli pasywnej na cały ten czas: token
  bez granta `microphone` i klient bez podpiętego zdalnego audio — obustronna
  cisza po każdym wejściu na `/chat/` w trakcie rozmowy. Po zwolnieniu
  kolejna sesja tego samego konta przejmuje własność przy pierwszym
  heartbeatcie albo pobraniu tokenu, więc dźwięk wraca w ciągu sekund od
  załadowania strony. Handoff sesji pasywnej lease nie zwalnia — własność
  żywego właściciela jest nietknięta.
- **Transfer:** gdy właściciel zniknie bez handoffu (crash, utrata sieci,
  niedoszły do serwera heartbeat `pagehide`), lease wygasa i najbliższy
  heartbeat pasywnej sesji przejmuje własność. Klient wykrywa zmianę
  `is_owner` w odpowiedzi heartbeatu (`reconcileAudioOwnership`), rozłącza
  pokój przez `disconnect(false)` i łączy się ponownie — reconnect pobiera
  świeży token i aplikuje nową rolę. Przejściowe rozłączenie nie zatrzymuje
  przechwytywania ekranu, natomiast tor mikrofonu jest zatrzymywany przed
  odłączeniem starego pokoju.
- **Token:** `citizens_audio_token` zwraca `is_owner` w JSON. Dla sesji
  pasywnej grant `canPublishSources` nie zawiera `microphone`, więc serwer
  LiveKit odrzuciłby publikację mikrofonu nawet przy błędnym kliencie.
- **Leave:** `citizens_audio_leave_all` zwalnia lease razem z resztą stanu.

Brak pola `is_owner` w odpowiedzi (starszy backend) jest traktowany przez
klienta jako własność — zachowanie sprzed wprowadzenia lease.

## Automatyczna kontrola głosu (floor control)

Rozmowa ma jeden aktywny „floor" — prawo do bycia słyszanym. Nie ma
podnoszenia ręki ani klikania kolejki: klient analizuje lokalny poziom
mikrofonu przez istniejący VAD, a pierwsza osoba, której heartbeat mowy
dotrze do backendu, otrzymuje floor. Pozostali uczestnicy z włączonym
mikrofonem są chwilowo wyciszeni przez `setMicrophoneEnabled(false)` po
stronie klienta LiveKit. Gdy mówca przestaje mówić, klient wysyła końcowy
heartbeat kotwiczący początek ciszy, a floor wygasa po
`AUDIO_FLOOR_GRACE_SECONDS` (3 s); wtedy mikrofony pozostałych osób są
odblokowywane i kolejna osoba może przejąć głos.

Kontrakt techniczny:

- **Serwerowy arbiter:** stan trzyma cache pod kluczem `<room>:floor` i
  zmienia go atomowo `POST /obywatele/audio/floor/` z ważnym
  `session_id`. Pierwszy ważny claim wygrywa; claim obcego aktywnego floor
  zwraca `granted: false`. Własnoręczne zwolnienie i odświeżenia mają ten
  sam endpoint. Stan jest publicznie zwracany jako `speaker_key`,
  `expires_in_ms` i monotoniczny znacznik `updated_at` bez danych osobowych.
- **Propagacja:** odpowiedź endpointu trafia do zgłaszającego, broadcast
  `citizens_audio_floor` idzie współdzielonym WebSocketem `/chat/stream/`
  przez grupę zarejestrowaną w `core.realtime_state_registry` (bez importu
  `obywatele` w `chat`). Broadcast zawiera wyłącznie pseudonimizowany
  `speaker_key` oraz znaczniki czasu, nie surowe ID użytkownika. Token LiveKit
  zawiera świeżą migawkę przed pierwszym włączeniem mikrofonu, a
  `GET /obywatele/audio/presence/` zwraca `floor` jako fallback przy zgubionej
  wiadomości. Klienci ignorują starsze aktualizacje po `updated_at` i lokalnie
  domykają wygaśnięcie timerem — pasywne wygaśnięcie nie wymaga schedulera
  ani broadcastu.
- **Heartbeat mowy:** właściciel mediów wysyła odświeżenie co 1 s tylko
  podczas wykrytej mowy. Żądania są szeregowane na kliencie, więc spóźniona
  odpowiedź nie może nadpisać nowszego zwolnienia ani przejęcia.
- **Wykrywanie mowy podczas blokady:** LiveKit mutuje tor przez wyłączenie
  `mediaStreamTrack.enabled`, więc analizator używa niezależnego klonu toru
  z włączonym `enabled`. Klon pozwala wykryć, że zablokowana osoba próbuje
  mówić, ale nie publikuje dźwięku. Jeżeli uczestnik pierwszy raz włącza
  mikrofon już podczas cudzego floor, klient tworzy publikację przez
  `createLocalAudioTrack`, mutuje ją przed `publishTrack` i dopiero potem
  ją publikuje — mikrofon działa jako czujnik VAD bez wysłania nawet
  krótkiego fragmentu zakłócenia.
- **Oznaczenie mówcy:** posiadacz floor ma ikonę `fa-microphone-lines`;
  zablokowani widzą `fa-microphone-lines-slash` i pomarańczowy stan.
  Te ikony pokazują stan przydziału głosu także w trakcie 1-sekundowej
  pauzy mówcy, natomiast pulsowanie `.tw-voice-speaking` nadal oznacza
  bieżący poziom mowy.
- **Sygnały dźwiękowe:** zablokowana osoba słyszy dwukrotnie krótki dźwięk
  ostrzegawczy na epizod próby mówienia. Gdy floor się zwolni, słyszy
  krótki dźwięk potwierdzenia tylko wtedy, gdy wcześniej próbowała mówić.
  To lokalne pliki WAV z paczki Kenney Interface Sounds (CC0 1.0):
  `floor_blocked.wav` (oryg. `back_002.wav`) i `floor_available.wav`
  (oryg. `confirmation_001.wav`). Źródło:
  <https://github.com/Calinou/kenney-interface-sounds/tree/4596a49eaf5a533948d49a47467f606bcdea70ff>;
  licencja: `addons/kenney_interface_sounds/LICENSE.txt` (CC0 1.0). Dźwięki
  nie trafiają do innych uczestników. Każdy dźwięk jest odtwarzany przez
  lokalny element audio utrzymywany i ponownie wykorzystywany przez stronę.
- **Transkrypcja:** `wk:citizens-audio-mic` raportuje `active: true` tylko
  dla właściciela floor. Osoby zablokowane ani osoby bez głosu nie wysyłają
  segmentów ASR, więc ich niesłyszalne wtrącenia nie trafiają do dokumentu,
  a etykieta mówcy pozostaje zgodna z tym, kogo słyszeli uczestnicy.

Ograniczenia v1: mechanizm jest kooperacyjny po stronie klienta (nie używa
administracyjnego wyciszenia ścieżki w LiveKit przeciw złośliwemu klientowi),
a przy jednoczesnym rozpoczęciu mówienia krótkie nakładanie do czasu
propagacji sieciowej jest nieuniknione. Pierwszy claim rozstrzyga serwer według
kolejności dotarcia żądania.

### Odroczony plan: głosowa kolejka mówców

Nie implementować w v1. Docelowe rozszerzenie ma zapamiętywać zablokowane
próby mówienia jako zgłoszenia do kolejki — nadal głosowo, bez przycisku.
Osoba zgłoszona miałaby przy liście obywateli ikonę podniesionej ręki z numerem
kolejki, a po zwolnieniu floor kolejny zgłoszony otrzymywałby krótkie okno
priorytetu na zabranie głosu. Do zaprojektowania pozostają: serwerowe
uporządkowanie pierwszych wykryć mowy, anulowanie zgłoszenia po dłuższej
ciszy lub ręcznym wyciszeniu, deduplikacja wielu urządzeń przez media
ownership, odporność na szum/kaszel, prezentacja numerów i dostępne
komunikaty oraz zachowanie, gdy kolejna osoba nie zacznie mówić w oknie
priorytetu.

## Stan pokoju i przejściowe błędy sieci

Przez internet pojedyncze błędy zapytań zdarzają się regularnie, więc
pokój nie może być zrywany przez transjentny błąd sieci ani odczytu stanu.
Warstwy obrony:

- **Źródła stanu:** autorytatywne broadcasty websocketowe
  `citizens_audio_room_state` (przez `/chat/stream/`), odpowiedzi heartbeatu
  readiness oraz pomocniczy poll `GET /obywatele/audio/presence/` co 5 s
  z `chat/static/chat/js/presence.js`, który utrzymuje też wskaźnik
  sidebara i stan `room_active` przycisku transkrypcji przy przerwanym
  websockecie. Wszystkie trafiają do jednego punktu — `applyRoomState`.
- **Poll jest fail-open:** przy `!response.ok` albo wyjątku sieciowym
  klient nie publikuje stanu pokoju wcale — transjentny błąd nie może
  udawać wiedzy o pokoju. `room_active` jest propagowane wyłącznie jako
  prawdziwy boolean; odpowiedź bez tego pola (starszy backend) oznacza
  „nieznane", nie `false`, a `applyRoomState` ignoruje wartości
  niebędące booleanami. Wskaźnik sidebara przy błędzie zachowuje poprzedni
  stan zamiast znikać.
- **Histereza teardown:** odczyt `room_active: false` z dowolnego źródła
  uruchamia 8-sekundowy timer łaski (`roomInactiveGraceMs` w
  `citizens_list.js`) zamiast natychmiastowego rozłączenia. Odczyt `true`
  przed upływem kasuje timer i łączy bez opóźnienia. Prawdziwe zamknięcie
  pokoju następuje więc z opóźnieniem do 8 s — nieszkodliwe, bo przy
  utracie kworum nikogo nie ma w zasięgu transmisji.
- **Transjentne rozłączenie zachowuje tory ekranu:** teardown po łasce
  i flip własności rozłączają pokój przez `room.disconnect(false)`;
  szczegóły republikacji w sekcji „Udostępnianie ekranu". Świadome
  wyjście z rozmowy i `pagehide` zatrzymują przechwytywanie jak
  dotychczas.
- **Prywatność mikrofonu:** nie wolno globalnie wyłączać opcji pokoju
  `stopLocalTrackOnUnpublish` — zatrzymałoby zwalnianie mikrofonu przy
  wyciszeniu. Zamiast tego przy transjentnym rozłączeniu tor mikrofonu
  jest jawnie zatrzymywany, a ścieżki unpublish mikrofonu (np. zmiana
  urządzenia) przekazują `stopOnUnpublish=true`.
- **Instrumentacja diagnostyczna:** stałe `console.warn` z prefiksem
  `[citizens-audio]` oznaczają teardown z `applyRoomState`, flip
  własności, `Disconnected` (z powodem SDK) oraz republikację
  udostępniania — zgłoszenie z produkcji od razu wskazuje strzelającą
  ścieżkę.

Znane ograniczenie: TTL handoffu gotowości to 10 s
(`AUDIO_READY_HANDOFF_TTL_SECONDS` w `obywatele/services.py`), a pełny
reload przez internet (formularze POST) bywa dłuższy — w pokoju
dwuosobowym reload drugiego uczestnika może więc zrywać pokój podobnym
mechanizmem. Ewentualna poprawka to osobne zadanie. Nawigacja do/z
`/chat/` pełnym reloadem już nie jest — czat jest stroną boostowaną
(sekcja „Ciągłość dokumentu przy nawigacji").

## Ciągłość dokumentu przy nawigacji

`MediaStream` (mikrofon, udostępnianie ekranu) umiera razem z dokumentem,
a specyfikacja `getDisplayMedia` zabrania trwałej zgody — po pełnym
przeładowaniu strony picker musiałby wrócić przy każdej nawigacji. Dlatego
ciągłość rozmowy wymaga, żeby dokument przetrwał nawigację: `/chat/` jest
stroną boostowaną jak wszystkie inne, a przejście do/z czatu podmienia
`<body>` przez HTMX zamiast przeładowywać stronę.

Konsekwencje architektoniczne:

- **Kontrolki audio i skrypt kontrolera** (`#citizens-audio-controls`,
  `#citizens-audio-controller-script`) mają `hx-preserve` w `base.html`,
  więc elementy i realm JS przetrwują każdy swap — połączenie LiveKit,
  przechwytywanie mikrofonu i publikacja ekranu płyną bez przerwy.
- **Moduły czatu mają lifecycle mount/unmount** (MutationObserver
  obecności `.tw-chat-rooms`, wzorzec z `chat-embedded.js`), bo moduły ES
  nie re-ewaluują się po swapie. Unmount wysyła `leave` aktywnego pokoju
  (socket `/chat/stream/` przeżywa nawigację) i resetuje stan modułowy;
  remount rejoinuje pokój z URL/hasha albo ostatnio używany.
- **`pagehide`/`beforeunload` nie odpala się** przy przejściach
  boostowanych — handoff sesji i kończenie przechwytywania ekranu przy
  unloadzie dotyczą już wyłącznie prawdziwych unloadów (reload, zamknięcie
  zakładki, formularze POST poza boostem).
- Historia back/forward odtwarza stronę czatu z cache HTMX — remount
  znosi „stary" DOM, bo rejoin i tak odświeża wiadomości. Przy cache-miss
  (`htmx.config.historyRestoreAsHxRequest = false`) następuje pełny reload
  — wtedy handoff sesji i lease własności mediów działają jak przy zwykłym
  reloadzie.

## Lokalny serwer LiveKit (dev)

Do dewelopmentu można uruchomić self-hosted LiveKit w Dockerze zamiast
korzystać z LiveKit Cloud:

```bash
docker compose up -d livekit
```

Serwis `livekit` w `docker-compose.yml` używa obrazu
`livekit/livekit-server` z konfiguracją `livekit.yaml` (porty 7880 HTTP/WS,
7881 TCP, 7882 UDP; `node_ip: 127.0.0.1`, żeby przeglądarka na hoście
Docker Desktop osiągała opublikowane porty). Klucze dev to `devkey` /
`wikikracja-local-dev-secret-not-for-production` — tylko do lokalnych
testów.

W `.env` (z `DEBUG=True`, bo backend akceptuje `ws://` tylko w debuggu)
ustawić:

```bash
LIVEKIT_URL=ws://localhost:7880
LIVEKIT_API_URL=http://localhost:7880
LIVEKIT_API_KEY=devkey
LIVEKIT_API_SECRET=wikikracja-local-dev-secret-not-for-production
```

Uwagi: `node_ip: 127.0.0.1` działa dla przeglądarek na tej samej maszynie;
dla klientów z innych urządzeń w LAN podać IP hosta. WebRTC media idzie
przez UDP 7882 (fallback TCP 7881) — jeśli firewall blokuje UDP, audio
nadal powinno działać wolniej przez TCP.

Produkcja: self-hosted LiveKit w klastrze (`flux-cluster`,
`clusters/apps/livekit`) działa **bez TURN**. Jeśli media WebRTC
(dźwięk albo wideo) nie dochodzą mimo połączonego sygnału — np. na sieci
komórkowej — pierwszym podejrzanym jest symetryczny NAT operatora, a
remedium to dodanie TURN do konfiguracji LiveKita. Podejrzenie to
odnotowano przy weryfikacji produkcyjnej udostępniania ekranu
(2026-12-15); test na prawdziwym Androidzie przeszedł, więc problem nie
jest potwierdzony jako faktyczny.

## Przełączniki przechwytywania dźwięku

Jakość mikrofonu ustawia się przez `MediaTrackConstraints` w `getUserMedia`
albo — w przypadku LiveKit — przez opcje `AudioCaptureOptions` przekazywane
do `setMicrophoneEnabled()` / `audioCaptureDefaults`. Wszystkie poniższe flagi
to *prośby* do przeglądarki: faktyczna realizacja zależy od systemu
operacyjnego i hardware'u (np. AEC3/WebRTC audio processing na desktopach,
platformowe AEC na Androidzie).

### Podstawowe

| Przełącznik | Co robi | Efekt |
| --- | --- | --- |
| `echoCancellation` | Usuwa z sygnału mikrofonu dźwięk odtwarzany przez głośniki/słuchawki | Eliminuje pogłos, gdy rozmówca słyszy dźwięk „dwa razy”. Najbardziej przydatny przy głośnikach; przy słuchawkach jest zbędny |
| `noiseSuppression` | Tłumi szumy tła (wiatr, klimatyzacja, hałas uliczny) | Czystszy głos; zbyt agresywne tłumienie może lekko zniekształcać mowę |
| `autoGainControl` (AGC) | Automatycznie wyrównuje głośność — podgłaśnia cichy głos, ścisza głośny | Stabilniejszy poziom; może „pompować” głośność w ciszy |

### Dodatkowe

| Przełącznik | Co robi |
| --- | --- |
| `voiceIsolation` | Silniejsza izolacja głosu od szumów (nowsze API, Chrome/Edge) |
| `googEchoCancellation` / `googNoiseSuppression` / `googAutoGainControl` / `googHighpassFilter` | Wewnętrzne flagi Chrome (prefiks `goog`), używane przez LiveKit/WebRTC do wymuszania zachowania silnika |
| `googNoiseSuppression2` | Nowsza, lepsza wersja tłumienia szumów w Chrome |
| `googDAEchoCancellation` | „Downlink Acoustic” EC — dla scenariuszy z odtwarzaniem po stronie zdalnej |

### Powiązane

| Przełącznik | Co robi |
| --- | --- |
| `sampleRate` | Częstotliwość próbkowania (np. `48000`) |
| `channelCount` | Liczba kanałów (`1` = mono, `2` = stereo); aplikacja domyślnie preferuje mono dla rozmów głosowych |
| `deviceId` | Wybór konkretnego mikrofonu |
| `groupId` | Wybór grupy urządzeń (np. słuchawka z jej mikrofonem) |

## Udostępnianie ekranu

Obok dźwięku użytkownicy połączeni z pokojem mogą udostępniać ekran
(przez `getDisplayMedia`). Implementacja:

- **Token:** `citizens_audio_token` w `obywatele/views/audio.py` nadaje grant
  `canPublishSources` z `microphone`, `screen_share` i `screen_share_audio`
  oraz claim `name` (wyświetlana w podpisach kafelków). Bez rozszerzenia
  serwer LiveKit odrzuciłby publikację wideo.
- **Publikacja:** przycisk `[data-citizens-screen-share]` na stronie
  modułu Meetings (`/meetings/`) jest widoczny tylko gdy przeglądarka ma
  `navigator.mediaDevices.getDisplayMedia` (brak np. na iOS Safari).
  Kontrolki udostępniania i oglądania ekranu nie są częścią topbara —
  publikacja trwa technicznie bez przerwy przy nawigacji boost, ale
  sterowanie nią jest dostępne wyłącznie w module Meetings.
  Widoczny przycisk ma trzy stany: szary/niedostępny, gdy nikt inny
  nie czeka i pokój jest nieaktywny; niebieski, gdy można rozpocząć;
  zielony podczas transmisji. Dostępność używa potencjalnego kworum —
  wystarczy jedna **inna** gotowa osoba, bo kliknięcie może najpierw
  dołączyć użytkownika do rozmowy; w tej ścieżce klient czeka na
  połączenie LiveKit przed rozpoczęciem publikacji. Gotowość tego
  samego konta na innym urządzeniu nie liczy się jako druga osoba.
  `createScreenTracks` otrzymuje `audio: {restrictOwnAudio: true}`,
  `systemAudio: 'include'`, `contentHint: 'detail'` oraz preferowaną
  rozdzielczość przechwytywania 2560×1440 przy 5 kl./s. To wartości
  idealne, nie wymuszane powiększenie: przy ekranie 1080p przechwytywanie
  pozostaje w 1080p, a przy większym ekranie nie jest już ograniczane
  do 1080p. `contentHint: 'detail'` prosi system o maksymalną jakość
  tekstu. Na Safari 17 ograniczenia rozdzielczości są pomijane, bo
  zgłoszony błąd WebKitu potrafił wtedy obniżyć rozdzielczość
  przechwytywania. Wideo jest publikowane z limitem 5 kl./s i 4 Mb/s
  oraz `degradationPreference: 'maintain-resolution'`, więc przy
  ograniczeniach sieci enkoder ma trzymać rozdzielczość kosztem liczby
  klatek. Limit bitrate'u nie oznacza stałego zużycia 4 Mb/s — statyczny
  slajd zwykle wymaga znacznie mniej, ale zapas jest dostępny dla drobnego
  tekstu i zmian slajdów. Uzyskane `LocalTrack` są publikowane jawnie
  przez `publishTrack`, więc referencje do przechwytywania nie zależą
  od cyklu życia obiektu pokoju.
  Zatrzymanie: ponowny klik, przycisk stop w chooserze przeglądarki
  albo zakończenie ścieżki — `ended` na `MediaStreamTrack` jest
  nasłuchiwane i wyłącza publikację. Transjentne rozłączenie pokoju
  (chwilowy błąd odczytu stanu albo flip własności) zdejmuje publikację,
  ale nie zatrzymuje żywych torów; po reconnect są one republikowane bez
  ponownego systemowego pickera (mechanizm obronny opisany w sekcji
  „Stan pokoju i przejściowe błędy sieci"). Świadome wyjście z rozmowy,
  `pagehide` i martwy (`ended`) tor nadal kończą przechwytywanie.
  Udostępnianie **nigdy** nie wznawia się automatycznie po reloadzie.
- **Pokój:** `new Room({adaptiveStream: true, dynacast: true})` —
  subskrypcja wideo jest zarządzana dynamicznie (niższa jakość
  dla nieaktywnego kafelka, pause dla całkowicie niewidocznego).
- **Odbiór:** `TrackSubscribed` rozdziela tory po `track.source` /
  `publication.source`: `screen_share` (wideo) → kafelek
  `.tw-screen-share-tile` w `#citizens-screen-share-grid`,
  `screen_share_audio` → zwykły `<audio>` w `#citizens-audio-tracks`,
  mikrofon → dotychczasowa ścieżka. Dźwięk ekranu jest **wykluczony**
  z detekcji VAD/„mówienia”, żeby scena nie zapalała ikony mówcy.
- **Jeden nadawca naraz („ostatni wygrywa"):** równoczesne publikacje
  rozstrzyga wyłącznie klient — każdy liczy moment startu własnej
  transmisji oraz czas pojawienia się `sid` każdej zdalnej publikacji
  `screen_share`; transmisja wyraźnie nowsza (ponad 1 s po starcie
  własnej) albo zwycięstwo w oknie remisu ±1 s (porównanie `sid`,
  deterministycznie — ustępuje dokładnie jedna strona) kończy własne
  udostępnianie, a przejęty nadawca dostaje toast z imieniem nowego.
  Bez data-channel — `canPublishData` pozostaje `False`, zero zmian
  backendu; kilka kafelków może wystąpić co najwyżej przejściowo.
- **UI:** overlay `#citizens-screen-share-overlay` (hx-preserve)
  otwiera się automatycznie przy pierwszej zdalnej transmisji;
  świadome zamknięcie tłumi auto-otwarcie do końca epizodu
  (reset przy zniknięciu wszystkich transmisji). Overlay jest
  route-gated: logiczny stan „otwarty" przetrwuje nawigację boost,
  ale poza `/meetings/` overlay jest niewidoczny i nieinteraktywny
  (klasa `tw-d-none`, `aria-hidden`), a wejście na Meetings przy
  aktywnej transmisji pokazuje go ponownie. Szczegóły we
  `docs/UI_STANDARDS.html` sekcja 21.
- **Echo:** przy włączonym dźwięku systemowym przeglądarka może
  przechwycić głosy rozmówców i odesłać je do pokoju. SDK 2.26.2
  obsługuje `restrictOwnAudio` (Chrome 141+, livekit/client-sdk-js#1799)
  — jest włączone przy publikacji i wyklucza własne audio nadawcy
  z przechwytywanego strumienia; nie wspierające przeglądarki ignorują
  constraint. `suppressLocalAudioPlayback` celowo pozostało wyłączone —
  wyciszałoby lokalne głośniki nadawcy. Głosy innych uczestników
  dochodzące głośnikami nadal mogą być przechwycone — wtedy zalecać
  udostępnianie samego okna/aplikacji zamiast całego ekranu z dźwiękiem.
- **Sesja:** udostępnianie i oglądanie liczą się jako aktywność
  (`markAudioActivity`), więc 30-minutowy idle timeout nie rozłącza
  oglądającego prezentację.

## Telefon i minimalizacja przeglądarki

Android może odebrać mikrofon przeglądarce kilka sekund po zminimalizowaniu
aplikacji, przełączeniu się do innej aplikacji albo zablokowaniu ekranu. To
ograniczenie systemu i Chrome/WebRTC, nie ustawienie LiveKit: strona WWW nie
może uruchomić natywnej usługi foreground typu `microphone`, a Service Worker
nie ma dostępu do mikrofonu. Dlatego nie da się zapewnić nieprzerwanego
nadawania z zminimalizowanej przeglądarki. Podczas rozmowy trzeba trzymać
kartę na wierzchu albo użyć podziału ekranu; prawdziwe obejście wymagałoby
natywnej aplikacji/wrappera z usługą foreground.

Łagodzenie w aplikacji webowej:

- podczas dołączenia do aktywnego pokoju klient prosi o `screen` Wake Lock,
  żeby telefon nie gasł automatycznie, gdy strona pozostaje widoczna;
- blokada jest zwalniana przy ukryciu strony, wyjściu z rozmowy i `pagehide`;
  system może też odrzucić żądanie (np. przy oszczędzaniu baterii), więc jest
  to tylko zmniejszenie przypadkowych przerwań, nie gwarancja;
- po powrocie strony do widoczności LiveKit sam ponownie pozyskuje tor
  mikrofonu, a klient po krótkiej chwili dodatkowo sprawdza, czy capture jest
  żywy; gdy tor wygląda na ucięty, próbuje go zrestartować. Jeżeli to się nie
  powiedzie, użytkownik dostaje komunikat zalecający ponowne dołączenie do
  rozmowy.

Wake Lock nie działa po zminimalizowaniu przeglądarki — zgodnie ze specyfikacją
jest automatycznie zwalniany, gdy dokument staje się niewidoczny.

## Praktyczne uwagi

- `echoCancellation`, `noiseSuppression` i `autoGainControl` są **domyślnie
  włączone** w większości przeglądarek — jeśli nigdzie nie są jawnie
  wyłączane, echo cancellation prawdopodobnie już działa.
- Aplikacja ustawia przełączniki jawnie przez `audioCaptureDefaults` przy
  tworzeniu `sdk.Room` w `citizens_list.js`. Wartości pochodzą z backendu:
  endpoint tokena dokłada do odpowiedzi obiekt `capture_options` zbudowany
  w `zzz/settings.py` ze zmiennych środowiskowych `CITIZENS_AUDIO_*`
  (`CITIZENS_AUDIO_ECHO_CANCELLATION`, `CITIZENS_AUDIO_NOISE_SUPPRESSION`,
  `CITIZENS_AUDIO_VOICE_ISOLATION`, `CITIZENS_AUDIO_AUTO_GAIN_CONTROL`,
  `CITIZENS_AUDIO_CHANNEL_COUNT`,
  `CITIZENS_AUDIO_GOOG_ECHO_CANCELLATION`, `CITIZENS_AUDIO_GOOG_NOISE_SUPPRESSION`,
  `CITIZENS_AUDIO_GOOG_HIGHPASS_FILTER`, `CITIZENS_AUDIO_GOOG_NOISE_SUPPRESSION2`,
  `CITIZENS_AUDIO_GOOG_DA_ECHO_CANCELLATION`). Przełączniki logiczne są
  domyślnie `True`, a `channelCount` domyślnie `1`; klient scala je z własnymi
  wartościami domyślnymi i ignoruje wpisy o niezgodnym typie. Po zmianie
  w `.env` potrzebny jest restart serwera, a przełączniki działają od
  następnego połączenia z pokojem (nowe `getUserMedia` — dopiero przy
  pierwszym włączeniu mikrofonu w danej sesji). Nieznane dla danej
  przeglądarki klucze są ignorowane.
- Firefox domyślnie potrafi pozyskiwać mikrofon w stereo, gdy urządzenie
  udostępnia dwa kanały. Przy rozmowie głosowej stereo nie daje korzyści,
  a różnice fazy między kanałami albo osobne wejścia interfejsu audio mogą
  brzmieć jak pogłos/„podwojenie" i utrudniać pracę korekcji echa. Dlatego
  aplikacja preferuje `channelCount: 1` (mono); przeglądarki bez wsparcia
  dla tego constraint zignorują go.
- EC działa tylko po stronie **nadawcy** (mikrofon). Nie da się go
  zrealizować na serwerze LiveKit bez dodatkowego pipeline'u; LiveKit Cloud
  oferuje Krisp/noise cancellation jako płatny dodatek, a self-hosted
  wymagałby osobnej implementacji. Firefox ma przy tym zależne od platformy
  ograniczenia korekcji echa, szczególnie przy nietypowym kierowaniu wyjścia
  audio — aplikacja webowa nie może ich w pełni obejść. Jeśli echo nadal
  występuje, najskuteczniejsze są słuchawki albo głośniki ustawione jako
  domyślne wyjście systemowe nadawcy, niższa głośność głośników oraz
  pozostawienie `CITIZENS_AUDIO_NOISE_SUPPRESSION=True` jako drugiej linii
  obrony przed resztkowym pogłosem.
- **Rozdzielenie głośnika i mikrofonu:** przycisk dołączania (głośnik)
  uruchamia tylko nasłuchiwanie — nowa sesja startuje z wyciszonym
  mikrofonem (`muted: true` jest zapisywane razem z `joined: true`).
  Mikrofon włącza wyłącznie osobny przycisk: kliknięcie go bez
  dołączonego pokoju dołącza do rozmowy i od razu odcisza mikrofon.
  Wyłączenie głośnika (leave na wszystkich urządzeniach) dodatkowo
  resetuje preferencję mikrofonu na wyciszoną, więc kolejne dołączenie
  zawsze zaczyna się bez mikrofonu. Wyjątek: odtworzenie zapisanej
  sesji po przeładowaniu strony zachowuje bieżący stan mikrofonu.
- **Automatyczne wyciszenie jedynego aktywnego mikrofonu:** gdy
  użytkownik jest jedyną osobą z włączonym mikrofonem, klient odmierza
  5 minut (`SOLO_MIC_AUTO_MUTE_MS` w `citizens_list.js`) i po tym czasie
  wycisza mikrofon przez standardową ścieżkę preferencji, z toastem
  wyjaśniającym przyczynę. Timer startuje od nowa, gdy warunek zostaje
  przerwany i zaistnieje ponownie (np. ktoś chwilowo odciszył swój
  mikrofon), a ręczne wyciszenie albo opuszczenie pokoju anuluje go
  całkowicie. Ocena opiera się na scalonych stanach mikrofonów
  z presence i LiveKit w `updatePresence`, więc nie wymaga osobnego
  kanału synchronizacji; klucz presence jest per konto, więc drugie
  urządzenie tej samej osoby nie liczy się jako inny uczestnik.
- **Pytanie o zgodę na mikrofon bez kworum:** pokój LiveKit łączy się
  dopiero przy dwóch gotowych kontach, więc włączenie mikrofonu w
  oczekiwaniu samo w sobie nigdy nie dociera do `getUserMedia` —
  przeglądarka zapytałaby o zgodę dopiero w trakcie późniejszej
  rozmowy. Kliknięcie włączenia mikrofonu przy niepołączonym pokoju
  wywołuje więc preflight `getUserMedia({audio: true})` i natychmiast
  zwalnia strumień; przeglądarka zapamiętuje decyzję, a LiveKit
  pozyskuje mikrofon ponownie przy połączeniu. Preflight uruchamia się
  wyłącznie po bezpośrednim kliknięciu przycisku mikrofonu —
  automatyczne synchronizacje stanu (przywracanie sesji, broadcasty
  `wk:citizens-audio-mute`) nie wywołują promptu bez gestu użytkownika.
  Gdy pokój jest aktywny albo łączy się właśnie, preflight jest
  pomijany, bo prompt obsługuje prawdziwe przechwytywanie LiveKit.
  Odmowa zgody albo brak `navigator.mediaDevices` (kontekst bez
  HTTPS/localhost) cofa stan mikrofonu na wyciszony i pokazuje toast —
  wcześniej taka sytuacja failowała w ciszy tylko z `console.warn`.
- Przykład jawnego ustawienia w `livekit-client`:

  ```js
  await room.localParticipant.setMicrophoneEnabled(true, {
    echoCancellation: true,
    noiseSuppression: true,
    autoGainControl: true,
    channelCount: 1,
  });
  ```

- Wersje `livekit-client` różnią się sygnaturą `AudioCaptureOptions` —
  przed zmianą warto sprawdzić aktualną dokumentację SDK.

## Wybór mikrofonu

Obok przycisku mikrofonu w topbarze znajduje się dropdown
(`#global-citizens-audio-device` + `#citizens-audio-device-menu`)
do wyboru konkretnego urządzenia wejściowego.

- **Lista urządzeń** pochodzi z `navigator.mediaDevices.enumerateDevices()`
  (filtr `audioinput`, bez wpisu `default`); pierwsza pozycja to zawsze
  „System default microphone". Lista jest odświeżana po zdarzeniu
  `devicechange` oraz po pierwszym opublikowaniu mikrofonu w sesji —
  dopiero po nadaniu uprawnień przeglądarka udostępnia etykiety urządzeń.
- **Preferencja** zapisywana jest w `localStorage` per użytkownik
  (`wikikracja:citizens-audio:device:<userId>`, `{id, label}`). Firefox
  rotuje `deviceId` między sesjami bez trwałego uprawnienia, więc przy
  braku zapisanej wartości `id` dopasowanie następuje po etykiecie,
  a bieżące `id` jest przejmowane.
- **Zastosowanie:** constraint `deviceId` trafia do
  `room.options.audioCaptureDefaults` jako `{ideal: id}` (nie `exact` —
  odłączone urządzenie musi fallbackować na domyślny mikrofon systemu
  zamiast wywalać przechwytywanie). Przy połączonym pokoju zmiana
  urządzenia wymaga republikacji toru (`unpublishTrack` z jawnym
  `stopOnUnpublish=true` + ponowne `setMicrophoneEnabled(true)`), bo
  `setMicrophoneEnabled(false)` w LiveKit v2 tylko wycisza istniejący
  track.

## Transkrypcja spotkań

Globalny przełącznik transkrypcji głosu rozmowy grupowej znajduje się na
stronie modułu Meetings (`/meetings/`, `#global-transcription-toggle`,
ikona `fa-closed-captioning`). Każdy zalogowany użytkownik może go
włączyć i wyłączyć — stan jest wspólny dla wszystkich i miga przyciskiem
każdemu zalogowanemu, póki transkrypcja jest aktywna. Włączenie wymaga
jednak skonfigurowanego ASR i aktywnego pokoju (`room_active`, czyli co
najmniej dwóch unikalnych gotowych kont); wyłączenie jest zawsze
możliwe. Miganie oznacza „transkrypcja jest włączona", nie „w tej chwili
ktoś mówi". Jeżeli kworum zniknie po włączeniu, transkrypcja pozostaje
włączona do ręcznego wyłączenia albo auto-wyłączenia po ciszy. Szary
przycisk oznacza brak możliwości włączenia, niebieski — dostępny start,
zielony — aktywną transkrypcję. Kontroler `transcription.js` jest
globalny i niezależny od DOM strony: wiąże się z przyciskiem przez
delegację kliknięć na document i synchronizuje stan przy każdej zmianie
zawartości body, więc działa identycznie niezależnie od tego, gdzie
przycisk jest zamontowany.

- **Stan:** Redis (cache `meeting_transcription:state`), broadcast przez
  `/chat/stream/` jako `transcription_state`; pełny stan (w tym
  `asr_configured`, `room_active`, `ready_account_count` i
  `can_activate`) pobierany też przez `GET /meetings/api/transcription/`.
  Klient aktualizuje `room_active` z websocketowych komunikatów
  `citizens_audio_room_state` oraz z pollingowego zdarzenia DOM
  `wk:citizens-audio-presence`, żeby przycisk nie utknął w nieaktualnym
  stanie po przerwanym połączeniu websocket.
- **Przechwytywanie:** gdy transkrypcja jest włączona, każdy uczestnik
  z aktywnym (niewyciszonym) mikrofonem nagrywa własny tor LiveKit
  jako segmenty ~30 s WAV (16 kHz, mono 16-bit PCM, `AudioContext` +
  `ScriptProcessorNode` — dźwięk nie jest odtwarzany lokalnie) i wysyła
  je na `POST /meetings/api/transcription/segment/`. Wyciszony mikrofon,
  wyjście z pokoju i `pagehide` zatrzymują nagrywanie.
- **ASR:** segmenty trafiają do jednego z trzech backendów, wybieranych env
  (pierwszeństwo jak niżej):
  - **HTTP REST** (self-hosted NVIDIA NIM, port 9000, tryb offline
    `NIM_TAGS_SELECTOR=mode=ofl`/`all`, wymaga GPU):
    `POST {ASR_NIM_URL}/v1/audio/transcriptions`.
  - **ElevenLabs Scribe** (hostowane REST, `ELEVENLABS_API_KEY`,
    model `ELEVENLABS_STT_MODEL` domyślnie `scribe_v1`) — akceptuje
    podpowiedź języka (`ASR_LANGUAGE` → ISO 639-1, np. `pl`), czego
    hostowany NVIDIA nie potrafi wymusić. Gdy klucz jest ustawiony,
    wygrywa nad gRPC NVIDII.
  - **gRPC** (hostowany endpoint NVIDIA z build.nvidia.com, tylko
    gRPC — `nvidia-riva-client`, `ASR_NIM_GRPC_TARGET` np.
    `grpc.nvcf.nvidia.com:443`, `ASR_NIM_FUNCTION_ID` z zakładki
    „Try API" modelu, `ASR_NIM_API_KEY` jako Bearer). Uwaga: model
    Parakeet RNNT zawsze auto-wykrywa język (typ `default`; wariant
    `prompt` nie obsługuje polskiego), więc krótkie/nieczyste fragmenty
    mogą trafić w zły język.
  `ASR_LANGUAGE` to kod BCP-47 (np. `pl-PL`) albo `multi` (auto-wykrywanie).
  Bez żadnego z nich funkcja jest wyłączona.
- **Wynik:** tekst dopisywany jest do dokumentu board z jednego dnia
  (`visibility=group`, kategoria System, slug `transkrypcje-YYYY-MM-DD`).
  Każda wypowiedź jest osobnym akapitem HTML `[HH:MM] Mówca: tekst`,
  więc podział linii zachowuje się też podczas edycji w TinyMCE. Starsze
  dokumenty czysto tekstowe są konwertowane do takiego formatu HTML
  przy pierwszym dopisaniu albo otwarciu w edytorze. Autorami segmentów są znani
  uczestnicy, więc etykiety mówców są dokładne. Zmiana omawianego działania
  (bieżący temat modułu Meetings, zob. `docs/MEETINGS.md`) w trakcie aktywnej
  transkrypcji dopisuje strukturalny nagłówek rozdziału
  `<h2 data-transcription-topic="1" data-task-id="…">[HH:MM] Temat: …</h2>`;
  pierwszy rozdział powstaje też przy starcie transkrypcji, gdy temat jest
  już ustawiony. Nagłówki rozdziałów są zachowywane przez nocne wygładzanie
  i analizę (sentinel chroni je przed przepisaniem i usunięciem).
- **Auto-wyłączanie po ciszy:** serwer zapamiętuje czas ostatniej rozpoznanej
  mowy (dowolnego uczestnika, baseline to moment włączenia). Gdy przy
  kolejnym segmencie minęło ponad 10 minut bez rozpoznanego tekstu,
  transkrypcja wyłącza się automatycznie (broadcast jak przy ręcznym
  toggle'u) — oszczędza to koszty ASR, gdy spotkanie ucichło lub nikt nie
  mówi. Krótkie przerwy w rozmowie nie wyłączają nagrywania, bo liczy się
  mowa wszystkich uczestników łącznie. Po wyłączeniu segmenty są jeszcze
  akceptowane przez 120 s (grace period na końcowy flush klientów).
- **Retencja:** pliki audio w `MEDIA_ROOT/transkrypcje/` są usuwane po
  udanej transkrypcji; po błędzie ASR plik zostaje do ręcznej inspekcji.
  `ASR_KEEP_SEGMENTS=True` (tylko debug) zatrzymuje wszystkie segmenty.
- **Ograniczenia v1:** nakładające się wypowiedzi różnych osób dają
  osobne fragmenty scalane po czasie segmentu; brak joba domykającego
  osierocone segmenty (scheduler to osobna decyzja); audio z
  nieaktywnego taba może być niekompletne.

### Nocne wygładzanie i analiza transkrypcji

Scheduler uruchamia codziennie o 04:00 komendę `analyze_transcription`.
Komenda wybiera najnowszy dokument `transkrypcje-YYYY-MM-DD`. Najpierw
rozbija transkrypcję na wpisy z zachowaniem godzin `[HH:MM]` i mówców,
a następnie wysyła je partiami do NVIDIA Chat Completions. Prompt modelu
ma usuwać wypełniacze (np. „yy", „mm", „eee"), zająknięcia, powtórzenia
oraz adnotacje hałasu i reakcji w nawiasach kwadratowych,
np. `[trzaśnięcie]`, `[brzęk naczyń]` i `[śmiech]`. Nawiasy z treścią
merytoryczną mają pozostać zachowane. Model nie ma streszczać
ani zmieniać treści merytorycznej. Godziny i nazwiska mówców aplikacja
zachowuje poza odpowiedzią modelu, a liczbę oraz kolejność wpisów weryfikuje przed
zapisem; wpisy, w których po oczyszczeniu nie zostaje żadna treść,
znikają z dokumentu.

Po zebraniu wszystkich partii wygładzona treść zastępuje surową
transkrypcję w dokumencie. Standardowy mechanizm wersji board zapisuje
stan sprzed nadpisania w historii dokumentu, o ile dzienna wersja nie
została już utworzona wcześniej. Dopiero ten wygładzony tekst jest
analizowany pod kątem wiedzy merytorycznej oraz zadań do wykonania.
Wynik trafia na koniec tego samego dokumentu jako sekcja
„Analiza transkrypcji" z zadaniami pogrupowanymi po osobach oraz z widoczną
informacją, że tekst został automatycznie wygładzony przez AI. Sama sekcja ma
znacznik `data-transcription-analysis="1"`, więc kolejne uruchomienie nie przetwarza
tego samego dokumentu ponownie; ewentualne późniejsze wpisy transkrypcji
są wstawiane przed sekcją analizy. Jeżeli model zwróci niepoprawny kształt
odpowiedzi, zmieni kolejność wpisów, zgubi je albo usunie całą treść,
dokument nie jest zapisywany. Nieprawidłowa odpowiedź partii jest ponawiana
z dodatkową instrukcją korekcyjną zawierającą wyłącznie techniczny powód
odrzucenia, bez treści transkrypcji. Jeżeli po wyczerpaniu prób model nadal
zwraca nieprawidłową liczbę wpisów, aplikacja rekurencyjnie dzieli wyłącznie
wadliwą partię na połowy (maksymalnie dwa poziomy podziału) i przetwarza
podpartie niezależnie. Poprawnie przetworzone partie nie generują
dodatkowych wywołań. Finalny wyjątek walidacji zawiera numer partii,
ścieżkę podziału, początkowy globalny indeks partii,
indeks i etykietę czasu wpisu oraz długości wejścia/wyjścia, więc log
produkcyjny pozwala zlokalizować problem bez zapisywania treści ani nazwisk
uczestników w logach.

Konfiguracja jest wyłączna bez klucza: przy pustym `NVIDIA_API_KEY`
komenda kończy się bez wywołania API. Zmienne środowiskowe:
`NVIDIA_API_KEY`, `NVIDIA_LLM_URL` (domyślnie
`https://integrate.api.nvidia.com/v1/chat/completions`), `NVIDIA_LLM_MODEL`
(domyślnie `nvidia/nemotron-3.5-lightning-30b-a3b`), `NVIDIA_LLM_TIMEOUT_SECONDS`,
`NVIDIA_LLM_POLL_INTERVAL_SECONDS` i `NVIDIA_LLM_MAX_TOKENS`. Wywołanie wymusza
strict JSON schema i wyłącza reasoning przez `chat_template_kwargs`, żeby model nie
zużywał limitu odpowiedzi na ukryte rozumowanie. Gdy NVIDIA
zakolejkuje żądanie (HTTP 202), backend odpytuje wynik w ramach tego samego
limitu czasu. Limit `NVIDIA_LLM_TIMEOUT_SECONDS` dotyczy pojedynczego wywołania
modelu, nie całej komendy: długi dokument jest przetwarzany sekwencyjnie
partiami, a adaptacyjny podział może dodać wywołania dla wadliwej partii.
Przetwarzanie wysyła treść transkrypcji do zewnętrznej
usługi NVIDIA (raz partiami do wygładzenia i raz całość do analizy), więc
klucz należy włączyć świadomie na danym środowisku. Przed produkcyjnym
użyciem trzeba zweryfikować warunki retencji i użycia danych dla posiadanego
klucza/konta NVIDIA, bo transkrypcje mogą zawierać informacje poufne.

Ręczne uruchomienie: `.venv\Scripts\python.exe manage.py analyze_transcription`;
opcjonalnie `--date YYYY-MM-DD` wybiera konkretny dokument, a `--force`
ponownie przetwarza aktualną treść transkrypcji i zastępuje istniejącą sekcję
analizy nowym wynikiem. `--force` nie przywraca automatycznie surowej wersji
z historii dokumentu.

Brak zmiany dokumentu po nieudanym przetworzeniu jest oczekiwany, bo zapis jest
atomowy i aplikacja nie pokazuje częściowego wyniku. Podczas diagnozy w logach
schedulera szukaj `Transcription analysis status` oraz `Scheduler command failed`.
Statusy: `analyzed` — zapisano analizę; `no_transcript` — nie znaleziono
dokumentu transkrypcji; `not_configured` — brak klucza NVIDIA; `already_analyzed` —
sekcja analizy już istnieje; `empty_transcript` — dokument nie ma treści do
analizy; `transcript_changed` — dokument zmienił się podczas przetwarzania.
Jeżeli dokumentu dziennego w ogóle nie ma, problem jest wcześniej w nagrywaniu,
wysyłce segmentów albo ASR, a nie w nocnej analizie. Spotkanie przechodzące przez
północ tworzy dwa dokumenty, a automat wybiera wyłącznie najnowszy. Wyjątki
walidacji zawierają techniczne pola (`chunk`, `split_path`,
`global_first_entry_index`, `entry_index`, `time_label` oraz liczniki znaków),
więc operator nie musi logować treści transkrypcji ani nazwisk uczestników.

Walidacja jest strukturalna, nie semantyczna: wykrywa m.in. zgubienie wpisu,
zmianę kolejności i nienaturalne wydłużenie, ale nie ocenia jakości parafrazy.
Po zmianie modelu, promptu albo pierwszym wdrożeniu przetwarzania trzeba
manualnie porównać próbkę wyniku z surową wersją w historii dokumentu oraz
sprawdzić przypisania zadań.

### Decyzje architektoniczne i uwagi

- **Dlaczego przechwytywanie po stronie klienta:** każdy uczestnik nagrywa
  własny tor mikrofonowy, więc etykiety mówców są dokładne za darmo
  (każdy strumień = znany użytkownik), nie ma echa i nie potrzeba nowych
  zależności backendowych. Ścieżka ewolucji przy problemach z jakością:
  serwerowa subskrypcja do pokoju LiveKit albo kontener `livekit/egress` —
  kontrakt „dokument dzienny + globalny przełącznik" się nie zmieni.
- **Koszt:** każdy uczestnik to osobny strumień i osobne wywołania API ASR
  (ElevenLabs rozlicza minuty) — auto-wyłączanie po ciszy ogranicza
  największe marnotrawstwo, ale długie spotkania z wieloma mówcami
  warto monitorować.
- **Prywatność:** nagrywany jest głos wszystkich mówiących uczestników —
  migający przycisk u każdego zalogowanego jest świadomym wskaźnikiem
  „trwa transkrypcja". Audio nie zostaje na serwerze po transkrypcji
  (zob. retencja wyżej); w dokumencie zostaje tylko tekst.
