# Plan ciągłości udostępniania ekranu przy transjentnych rozłączeniach

## Cel

Udostępnianie ekranu (i w ogóle pokój głosowy) nie może być zrywane przez pojedyncze, przejściowe błędy sieci lub odczyty stanu. Obecnie **jeden nieudany poll obecności** (interwał 5 s) zrywa cały pokój u wszystkich uczestników: mikrofon i audio wracają automatycznie po reconnect, ale udostępnianie ekranu umiera na stałe — zatrzymywane jest samo przechwytywanie u źródła. Bug objawia się wyłącznie przez internet, bo lokalnie fetch do localhosta nigdy nie pada; korelacja z klikaniem po podstronach jest czasowa (testowanie trwa minuty, podczas których prawdopodobieństwo transjentnego błędu rośnie), ewentualnie wzmacniana przez burst zapytań przy nawigacji boostowanej.

## Diagnoza (stan ustalony)

- Poller `initializeCitizensAudioPresence` w `chat/static/chat/js/presence.js` odpytuje `/obywatele/audio/presence/` co 5 s. Przy `!response.ok` lub wyjątku sieciowym publikuje `publishPresence([], {}, {}, false, 0)` — czyli `room_active: false` — mimo braku jakiejkolwiek wiedzy o stanie pokoju (fail-closed).
- `wk:citizens-audio-presence` z `room_active: false` trafia do `applyRoomState` w `obywatele/static/obywatele/js/citizens_list.js`, który natychmiast wywołuje `disconnectLocalRoom()` → `resetScreenShareState()` + `room.disconnect()`. SDK LiveKit przy rozłączeniu domyślnie zatrzymuje lokalne tory — przechwytywanie ekranu umiera u źródła, guzik traci zieleń.
- Po reconnect mikrofon jest republikowany (preferencja wyciszenia jest trwała), a udostępnianie ekranu nie — celowe dla reloadów (prywatność), ale obejmuje też transjentne rozłączenia w trakcie sesji.
- Brak histerezy: pojedynczy odczyt `false` z dowolnego źródła zrywa pokój natychmiast.
- Drugim nożem na ten sam mechanizm jest `reconcileAudioOwnership` (lease własności mediów): flip `is_owner` rozłącza pokój — przy wielu zakładkach tego samego konta przypadkowy flip zabija udostępnianie identycznie.
- Zweryfikowane w SDK: `room.disconnect(stopTracks = true)` przyjmuje parametr — `stopTracks = false` zachowuje tory lokalne po rozłączeniu (livekit-client 2.x, PR #79 — oficjalnie wspierany scenariusz utrzymania torów między pokojami). Uwaga: opcja pokoju `stopLocalTrackOnUnpublish` steruje też rozłączeniami inicjowanymi przez silnik, ale **nie wolno** jej globalnie wyłączać — zatrzymałoby zwalnianie mikrofonu przy wyciszeniu (regresja prywatności).

## Decyzje projektowe (do potwierdzenia przy implementacji)

- **Republikacja dotyczy wyłącznie transjentnych rozłączeń w obrębie ciągłej, aktywnej sesji użytkownika.** Po pełnym reloadzie/zamknięciu strony nic się samo nie wznawia — przechwytywanie umiera z dokumentem, a wymóg „udostępnianie nie włącza się samo" z `docs/postponed/PLAN_UDOSTEPNIANIA_EKRANU.md` pozostaje w mocy. Rekomendacja: mieści się w duchu wymogu, bo to ta sama nieprzerwana akcja użytkownika.
- **Czas łaski histerezy: 8 s** (zakres do dyskusji 5-15 s). Wystarcza na przejechanie błędu polla (interwał 5 s) i drobnych flappingów TTL; opóźnienie prawdziwego zamknięcia pokoju jest nieszkodliwe, bo przy utracie kworum nikogo nie ma w zasięgu transmisji.

## Etapy

### Faza 1 — fail-open w pollengu presence (pierwotna przyczyna)

Plik: `chat/static/chat/js/presence.js` (funkcja `refresh`, linie ~165-208)

- [ ] Ścieżka błędu (`!response.ok` oraz `catch`) nie publikuje już `publishPresence([], {}, {}, false, 0)` — zamiast tego nie publikuje stanu pokoju wcale (transjentny błąd sieci nie może udawać wiedzy o stanie pokoju). `applyRoomState` już ignoruje wartości nie-booleowskie, więc autorytetem pozostają dokładne broadcasty websocketowe.
- [ ] Odpowiedź 200 bez pola `room_active` (stary backend) traktowana jako „nieznane", nie jako `false` — propagować wyłącznie prawdziwe booleany.
- [ ] Wskaźnik sidebara przy błędzie zachowuje poprzedni stan zamiast znikać (kosmetyka, spójna z fail-open).

### Faza 2 — histereza przy teardown pokoju (obrona w głąb)

Plik: `obywatele/static/obywatele/js/citizens_list.js` (`applyRoomState`, linie ~1417-1429)

- [ ] Odczyt `room_active: false` nie zrywa pokoju natychmiast — uruchamia timer łaski (8 s, nazwana stała u góry pliku). Odczyt `true` przed upływem kasuje timer.
- [ ] Dopiero upływ timera przy niezmienionym `false` wywołuje `disconnectLocalRoom()`.
- [ ] Odczyt `true` zachowuje natychmiastowość (connect bez opóźnienia). Łaska dotyczy wszystkich źródeł stanu (poll, broadcasty, heartbeaty) jednolicie.

### Faza 3 — zachowanie przechwytywania przez transjentne rozłączenia

Plik: `obywatele/static/obywatele/js/citizens_list.js`

Rozdzielenie intencji użytkownika („udostępniam") od stanu połączenia („pokój połączony"):

- [ ] `disconnectLocalRoom()` i ścieżka flipu własności w `reconcileAudioOwnership` wywołują `room.disconnect(false)` — tory ekranu nie są zatrzymywane przy transjentnym rozłączeniu. Świadome opuszczenie (`leaveLocalSession`, `pagehide`) zatrzymuje tory jak dotychczas.
- [ ] `resetScreenShareState()` rozszczepione: część połączeniowa (kafelki, claims) czyszczona przy disconnect, ale `sharingScreen` (intencja) i referencje torów przeżywają transjentne rozłączenie.
- [ ] Przejście z `setScreenShareEnabled` na jawne `createScreenTracks` + `publishTrack` (te same opcje: `audio` z `restrictOwnAudio`, `systemAudio: 'include'`, `contentHint: 'detail'`), żeby mieć referencje do torów niezależne od cyklu życia pokoju.
- [ ] Po udanym reconnect w `connectToRoom`: jeśli `sharingScreen` trwa i tor żyje (`readyState === 'live'`), republikacja przez `publishTrack` bez ponownego `getDisplayMedia` — brak systemowego pickera, użytkownik zauważa tylko ciągłość. Jeśli tor umarł (`ended` — użytkownik zatrzymał z paska przeglądarki), intencja czyszczona, nic nie republikowane. Integracja z przejmowaniem: `myScreenShareStartedAt` liczone od republikacji.
- [ ] Audyt mikrofonu: ścieżki unpublish mikrofonu (przełączanie urządzenia) muszą jawnie przekazywać `stopOnUnpublish = true` — zachowanie zwalniania urządzenia bez zmian. Bez globalnego `stopLocalTrackOnUnpublish: false` (patrz diagnoza).

### Faza 4 — instrumentacja diagnostyczna

- [ ] `console.warn` z oznaczeniem źródła przy: teardown z `applyRoomState`, flipie własności, `Disconnected` (z powodem SDK), republikacji udostępniania. Małe, zostaje na stałe — kolejne zgłoszenie z produkcji od razu wskaże strzelającą ścieżkę.

## Weryfikacja

- [ ] **Jest** (`obywatele/static/obywatele/js/__tests__/citizens_list.test.js` + testy presence):
  - nieudany poll / poll bez `room_active` nie powoduje teardown pokoju (test przy linii ~951 oczekuje starego zachowania — do aktualizacji);
  - pojedynczy `false` nie zrywa; utrzymany `false` zrywa po łasce; `true` w trakcie łaski anuluje teardown;
  - po symulowanym disconnect+reconnect udostępnianie republikowane bez ponownego `getDisplayMedia`, guzik nie traci zieleni;
  - `leaveLocalSession`/`pagehide` nadal zatrzymują przechwytywanie.
- [ ] **Pełny runner:** `.venv\Scripts\python.exe scripts\run_tests.py`.
- [ ] **Test manualny przez internet** (z drugim uczestnikiem): udostępnianie + kilka minut klikania po podstronach + chwilowe problemy sieci; kontrola logów z fazy 4.
- [ ] Wpis w `docs/LOG_AI.md` po implementacji.

## Spostrzeżenia poboczne (poza zakresem)

- TTL handoffu gotowości to 10 s — przy pełnych reloadach przez internet (formularze POST, `/chat/`) cykl przeładowania bywa dłuższy, więc w pokoju 2-osobowym reload drugiego uczestnika może zrywać pokój analogicznym mechanizmem. Ewentualne osobne zadanie.
