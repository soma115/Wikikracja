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

- **Token:** `citizens_audio_token` w `obywatele/views.py` nadaje grant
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
