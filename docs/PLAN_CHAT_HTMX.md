# Plan: czat bez pełnego przeładowania strony (HTMX)

Data utworzenia: 2026-12-21
Status: zatwierdzony przez użytkownika (kierunek + obie strony nawigacji + plik planu)

## Cel

Wejście na `/chat/` i wyjście z niego przez `hx-boost`/swap `<body>` zamiast pełnej
nawigacji, tak żeby dokument przeglądarki przeżywał nawigację. Efekt końcowy:

- udostępnianie ekranu (`getDisplayMedia`) przetrwa wejście na czat i powrót — tor
  jest związany z dokumentem, więc bez przeładowania nie umiera;
- rozmowa audio (LiveKit) płynie bez jakiejkolwiek przerwy i bez procedury handoff;
- WebSocket czatu (singleton) nie jest zamykany — wejście do pokoju niemal natychmiastowe.

## Ustalenia z analizy wykonalności

- Wzorzec re-inicjalizacji już istnieje: `wk:page-content-loaded` (dispatchowany
  w `htmx:afterSettle` przez `app.js`) + idempotentne init z markerami.
- `chat-embedded.js` jest w pełni swap-safe (MutationObserver + cleanup) — wzorzec
  do naśladowania dla pełnego czatu.
- `websocket-manager.js` wspiera unsubscribe subskrypcji — WsApi może sprzątać po sobie.
- Serwer trzyma członkostwo w pokojach per-połączenie (`self.rooms` w consumerze);
  przy przeżywającym sockecie klient MUSI wysłać `leave` przy unmount, inaczej
  członkostwo wisiałoby i wiadomości znikały.
- `chat.js`/`handlers.js` są dziś jednorazowe: `wkOnReady` + brak teardown;
  moduły ES nie re-ewaluują się po swapie — mount musi być wyzwalany z zewnątrz.
- Kontrolki audio (`#global-citizens-audio-*`) są w `base.html` na każdej stronie —
  guard `htmx:beforeSwap` przepuszcza czat bez zmian.

## Fazy

### Faza 1 — Infrastruktura lifecycle w modułach czatu
- [x] Inwentaryzacja wszystkich bindingów w `chat.js` i `handlers.js`
      (elementowe vs document/window-level) — zapisana w tym pliku.
- [x] Wydzielenie `mountChatPage()` / `unmountChatPage()` w `chat.js`.
- [x] Trigger mountu: MutationObserver na `document.body` (wzór embedded chat)
      + mount przy pierwszym load, gdy DOM czatu już istnieje.
- [x] Listenery window/document-level: symetryczne add/remove albo bind-once z guardami.
- [x] WsApi: zarządzanie subskrypcjami — unsubscribe przy unmount albo instancja
      współdzielona między mountami.
- [x] Audyt `presence.js`, `notifications.js`, `transcription.js` pod kątem zależności
      od DOM czatu (mają być globalne i nietknięte).

### Faza 2 — Semantyka unmount
- [x] `leave` aktywnego pokoju przy unmount (z rejoin przy następnym mount).
- [x] Czyszczenie `pendingTimeouts`, reset stanu modułowego (`CurrentRoomId` itd.).
- [x] Weryfikacja draftów (localStorage — mają przetrwać naturalnie).
- [x] Odporność na reconnect w trakcie unmount i na mount na starym DOM z cache htmx.

### Faza 3 — Włączenie boost w obie strony
- [x] Usunięcie wykluczeń `/chat/` z `htmx.config.disableSelector` w `base.html`.
- [x] Przywrócenie `hx-boost` na stronach czatu (warunek namespace w `base.html`).
- [x] Odblokowanie czatu w `wkNavigate` (`isChatPageUrl` w `app.js`).
- [x] Aktualizacja kontraktu w AGENTS.md.

### Faza 4 — Testy
- [x] Nowe testy Jest: mount→unmount→mount bez duplikatów listenerów; rejoin
      po swapie; czyszczenie subskrypcji.
- [x] Istniejący zestaw Jest czatu bez regresji.
- [x] Pełny pipeline `scripts/run_tests.py` (z Playwright, `E2E_BASE_URL`) + nowy spec
      `e2e/chat-boost-navigation.spec.js` (ciągłość dokumentu i rejoin — mobile+desktop).
- [ ] Test manualny: udostępnienie ekranu → wejście na czat → powrót — ekran
      i dźwięk płyną bez przerwy.

### Faza 5 — Dokumentacja
- [x] `docs/AUDIO.md` — ciągłość ekranu i dźwięku przez nawigację.
- [x] `AGENTS.md` — nowy kontrakt nawigacyjny czatu.
- [x] `docs/LOG_AI.md` — wpis o zmianie.
- [ ] Zamknięcie/usunięcie tego pliku planu po zakończeniu (decyzja użytkownika).

## Inwentaryzacja bindingów (wynik fazy 1)

### Ustalenia serwerowe
- `join` po stronie serwera automatycznie opuszcza WSZYSTKIE inne pokoje (command_handlers.py:96-102)
  — członkostwo jest zawsze w co najwyżej jednym pokoju.
- `_leave_room` jest tolerancyjne (registry remove + group discard) — podwójny leave jest bezpieczny.

### Ustalenia modułowe
- DomApi jest BEZSTANOWY (brak constructor/this.*) — instancje są wymienne, per-mount bez znaczenia.
- WsApi constructor subskrybuje messages+connection — wymaga `dispose()` przy unmount.
- presence.js / notifications.js / transcription.js — globalne, delegowane, swap-safe już dziś. Bez zmian.
- initGlobalPasteImageHandler — idempotentny (guard wewnętrzny). initFormattingToolbar — delegowany
  z live-resolver inputu + dispose() dla selectionchange — binding per-mount z racji kolizji klas z embedded chat.
- Modal events (`shown.tw.modal` itd.) bubblują — można delegować na document.
- chat.js wkOnReady: window listeners (popstate/hashchange/mobileMedia/offline/online) — per-mount symetryczne;
  element listeners (unreadFilterBtn, sort-activity-btn) — per-mount (GC zbiera martwe); document input (drafty)
  — delegowane, once-ever; syncRouteFromLocation({initial}) — per-mount.
- handlers.js: ~20 listenerów document-delegated (once-ever, ale wymagają naprawy martwych domknięć —
  chatRoomsEl, rename*, roomListCol re-query przy evencie); element-bound (archive btn, room search, addRoom*,
  rename*) — konwersja na delegację; per-mount init: category states, archive restore, breadcrumb observer.
- Kluczowa pułapka stanu: LastAppliedRouteKey musi się resetować przy unmount, inaczej remount z tym samym
  URL nie zastosuje trasy. In-flight join po unmount wymaga MountGeneration guard + kompensującego leave.

### Architektura lifecycle
- Niezależne MutationObserver'y per moduł (wzór embedded chat) — zero koordynacji kolejności eval.
- syncChatPageMountState() idempotentne: porównuje obecność .tw-chat-rooms z flagą mounted.


## Ryzyka i ograniczenia

- Back/forward w historii może odtworzyć stronę z cache htmx — mount musi być
  idempotentny i odporny na nieświeży DOM (rejoin odświeża wiadomości).
- `htmx.config.historyRestoreAsHxRequest = false` — przy cache-miss historii
  nastąpi pełny reload (dopuszczalne: zachowanie jak dziś, handoff audio działa).
- Subtelne ryzyko duplikatów bindingów — główny cel testów lifecycle.
