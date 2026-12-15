# Audio — rozmowa grupowa (LiveKit)

Rozmowa grupowa na liście obywateli działa przez LiveKit (WebRTC). Klient
(`obywatele/static/obywatele/js/citizens_list.js`) pobiera token z backendu,
dołącza do pokoju i odtwarza zdalne ścieżki audio. Serwer LiveKit jest
własny/self-hosted; konfiguracja połączenia to `LIVEKIT_URL`,
`LIVEKIT_API_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET` i
`LIVEKIT_INSTANCE_NUMBER` (zob. `.env.example`).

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
| `channelCount` | Liczba kanałów (`1` = mono, `2` = stereo); dla mikrofonu zwykle `1` |
| `deviceId` | Wybór konkretnego mikrofonu |
| `groupId` | Wybór grupy urządzeń (np. słuchawka z jej mikrofonem) |

## Udostępnianie ekranu

Obok dźwięku użytkownicy połączeni z pokojem mogą udostępniać ekran
(przez `getDisplayMedia`). Implementacja:

- **Token:** `citizens_audio_token` w `obywatele/views/audio.py` nadaje grant
  `canPublishSources` z `microphone`, `screen_share` i `screen_share_audio`
  oraz claim `name` (wyświetlana w podpisach kafelków). Bez rozszerzenia
  serwer LiveKit odrzuciłby publikację wideo.
- **Publikacja:** przycisk `[data-citizens-screen-share]` w topbarze
  (`base.html`) jest widoczny tylko gdy przeglądarka ma
  `navigator.mediaDevices.getDisplayMedia` (brak np. na iOS Safari).
  `setScreenShareEnabled(true, {audio: true, systemAudio: 'include',
  contentHint: 'detail'})` pozwala wybrać dźwięk systemowy tam, gdzie
  przeglądarka go oferuje; `contentHint: 'detail'` prosi system o
  maksymalną jakość tekstu. Zatrzymanie: ponowny klik, przycisk stop
  w chooserze przeglądarki albo zakończenie ścieżki — `ended` na
  `MediaStreamTrack` jest nasłuchiwane i wyłącza publikację.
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
- **UI:** overlay `#citizens-screen-share-overlay` (hx-preserve)
  otwiera się automatycznie przy pierwszej zdalnej transmisji;
  świadome zamknięcie tłumi auto-otwarcie do końca epizodu
  (reset przy zniknięciu wszystkich transmisji). Szczegóły we
  `docs/UI_STANDARDS.html` sekcja 21.
- **Echo:** przy włączonym dźwięku systemowym przeglądarka może
  przechwycić głosy rozmówców i odesłać je do pokoju. SDK 2.26.2
  obsługuje `restrictOwnAudio` (Chrome 141+, livekit/client-sdk-js#1799)
  — jest włączone przy publikacji i wyklucza własne audio nadawcy
  z przechwytywanego strumienia; nie wspierające przeglądarki ignorują
  constraint. Głosy innych uczestników dochodzące głośnikami nadal
  mogą być przechwycone — wtedy zalecać udostępnianie samego
  okna/aplikacji zamiast całego ekranu z dźwiękiem.
- **Sesja:** udostępnianie i oglądanie liczą się jako aktywność
  (`markAudioActivity`), więc 30-minutowy idle timeout nie rozłącza
  oglądającego prezentację.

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
  `CITIZENS_AUDIO_GOOG_ECHO_CANCELLATION`, `CITIZENS_AUDIO_GOOG_NOISE_SUPPRESSION`,
  `CITIZENS_AUDIO_GOOG_HIGHPASS_FILTER`, `CITIZENS_AUDIO_GOOG_NOISE_SUPPRESSION2`,
  `CITIZENS_AUDIO_GOOG_DA_ECHO_CANCELLATION`). Każda domyślnie `True`;
  klient scala je z własnymi wartościami domyślnymi i ignoruje wpisy
  niebędące booleanami. Po zmianie w `.env` potrzebny jest restart
  serwera, a przełączniki działają od następnego połączenia z pokojem
  (nowe `getUserMedia` — dopiero przy pierwszym włączeniu mikrofonu
  w danej sesji). Nieznane dla danej przeglądarki klucze są ignorowane.
- EC działa tylko po stronie **nadawcy** (mikrofon). Nie da się go
  zrealizować na serwerze LiveKit bez dodatkowego pipeline'u; LiveKit Cloud
  oferuje Krisp/noise cancellation jako płatny dodatek, a self-hosted
  wymagałby osobnej implementacji.
- **Rozdzielenie głośnika i mikrofonu:** przycisk dołączania (głośnik)
  uruchamia tylko nasłuchiwanie — nowa sesja startuje z wyciszonym
  mikrofonem (`muted: true` jest zapisywane razem z `joined: true`).
  Mikrofon włącza wyłącznie osobny przycisk: kliknięcie go bez
  dołączonego pokoju dołącza do rozmowy i od razu odcisza mikrofon.
  Wyłączenie głośnika (leave na wszystkich urządzeniach) dodatkowo
  resetuje preferencję mikrofonu na wyciszoną, więc kolejne dołączenie
  zawsze zaczyna się bez mikrofonu. Wyjątek: odtworzenie zapisanej
  sesji po przeładowaniu strony zachowuje bieżący stan mikrofonu.
- Przykład jawnego ustawienia w `livekit-client`:

  ```js
  await room.localParticipant.setMicrophoneEnabled(true, {
    echoCancellation: true,
    noiseSuppression: true,
    autoGainControl: true,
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
  urządzenia wymaga republikacji toru (`unpublishTrack` + ponowne
  `setMicrophoneEnabled(true)`), bo `setMicrophoneEnabled(false)`
  w LiveKit v2 tylko wycisza istniejący track.

## Transkrypcja spotkań

Globalny przełącznik transkrypcji głosu rozmowy grupowej znajduje się w
topbarze (`#global-transcription-toggle`, ikona `fa-closed-captioning`).
Każdy zalogowany użytkownik może go włączyć i wyłączyć — stan jest
wspólny dla wszystkich i miga przyciskiem każdemu zalogowanemu, póki
transkrypcja jest aktywna.

- **Stan:** Redis (cache `meeting_transcription:state`), broadcast przez
  `/chat/stream/` jako `transcription_state`; pełny stan (w tym
  `asr_configured`) pobierany też przez `GET /chat/api/transcription/`.
- **Przechwytywanie:** gdy transkrypcja jest włączona, każdy uczestnik
  z aktywnym (niewyciszonym) mikrofonem nagrywa własny tor LiveKit
  jako segmenty ~30 s WAV (16 kHz, mono 16-bit PCM, `AudioContext` +
  `ScriptProcessorNode` — dźwięk nie jest odtwarzany lokalnie) i wysyła
  je na `POST /chat/api/transcription/segment/`. Wyciszony mikrofon,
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
  (`visibility=group`, kategoria System, slug `transkrypcje-YYYY-MM-DD`),
  format `[HH:MM] Mówca: tekst`. Autorami segmentów są znani
  uczestnicy, więc etykiety mówców są dokładne.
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
