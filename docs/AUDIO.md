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
