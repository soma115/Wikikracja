# Audio — rozmowa grupowa (LiveKit)

Rozmowa grupowa na liście obywateli działa przez LiveKit (WebRTC). Klient
(`obywatele/static/obywatele/js/citizens_list.js`) pobiera token z backendu,
dołącza do pokoju i odtwarza zdalne ścieżki audio. Serwer LiveKit jest
własny/self-hosted; konfiguracja połączenia to `LIVEKIT_URL`,
`LIVEKIT_API_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET` i
`LIVEKIT_INSTANCE_NUMBER` (zob. `.env.example`).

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
- EC działa tylko po stronie **nadawcy** (mikrofon). Nie da się go
  zrealizować na serwerze LiveKit bez dodatkowego pipeline'u; LiveKit Cloud
  oferuje Krisp/noise cancellation jako płatny dodatek, a self-hosted
  wymagałby osobnej implementacji.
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
