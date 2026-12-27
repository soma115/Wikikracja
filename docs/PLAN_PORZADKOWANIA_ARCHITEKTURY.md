# Plan: porządkowanie architektury modularnej

Data utworzenia: 2026-12-22  
Status: ARCHIWALNY — plan zamknięty 2026-12-22

> Dokument jest zapisem planu i jego realizacji. Aktualne, nienaruszalne kontrakty architektoniczne są utrzymywane w `AGENTS.md`.

## 1. Ustalenia z użytkownikiem

- Transkrypcję i analizę spotkań przenosimy do nowego modułu.
- Integracje czatu z domenami, separację preferencji powiadomień i automatyczną kontrolę importów akceptujemy jako kierunek.
- Przetwarzanie asynchroniczne może zostać ujednolicone, ale **anonimowość referendum jest ważniejsza niż trwałość kolejki**: surowe głosy specjalnie nie są zapisywane na dysku.
- Z największych plików rozbijamy przede wszystkim najbardziej opłacalny kandydat, nie wszystko naraz.
- Frontend porządkujemy bez przechodzenia na SPA i bez rozbudowywania własnego frameworka.
- Scheduler nie jest priorytetem, bo docelowo poszczególne instancje federacji będą utrzymywane przez niezależne grupy na własnych serwerach.

## 2. Cele

1. Przywrócić czytelny kierunek zależności między `core`, `chat`, aplikacjami domenowymi oraz warstwą kompozycji `home`/`zzz`.
2. Wydzielić transkrypcję i analizę spotkań z `core` do osobnego modułu domenowego.
3. Ujednolicić powiadomienia asynchroniczne bez pogarszania anonimowości głosowań.
4. Rozbić najbardziej kosztowny „god object” backendu przy zachowaniu obecnego zachowania.
5. Zmniejszyć kruchość frontendu przy zachowaniu stacku Django + HTMX + lokalne moduły JS.
6. Ograniczyć ryzyko operacyjne schedulera bez projektowania niepotrzebnej architektury multi-node.

## 3. Non-goals

- Nie przechodzimy na mikroserwisy.
- Nie migrujemy w tym planie z SQLite na PostgreSQL/MariaDB.
- Nie wprowadzamy frameworka frontendowego SPA.
- Nie zmieniamy logiki głosowania, migracji produkcyjnych, uwierzytelniania ani konfiguracji bezpieczeństwa bez osobnej konsultacji.
- Nie zapisujemy trwale surowych głosów referendum w SQL ani w generalnym outboxie.

## 4. Nienaruszalny invariant anonimowości referendum

Dotyczy wszystkich faz, szczególnie kolejek i powiadomień:

- `operation_id`, kod weryfikacyjny, wybór głosującego i jakiekolwiek powiązanie tych danych z użytkownikiem nie trafiają do SQLite, outboxa, logów, e-maili, payloadów powiadomienia ani ogólnego Redis Stream.
- Jedynym mechanizmem buforowania surowych głosów pozostaje istniejący, wyspecjalizowany `glosowania/vote_buffer.py`; nie zastępujemy go generyczną kolejką.
- Powiadomienia o zmianie stanu referendum mogą zawierać identyfikator decyzji i metadane procesu, ale nigdy informację o pojedynczym głosie, wyborze ani kodzie.
- Przed wdrożeniem zmian w Redis trzeba zweryfikować konfigurację trwałości Redis używanego dla bufora głosów. Jeśli produkcyjny Redis ma włączone RDB/AOF, trzeba rozważyć osobną, nietrwałą instancję Redis dla bufora. Nie da się wyłączyć trwałości tylko dla jednej logicznej bazy współdzielonego Redis.
- Testy i review muszą odróżniać: „powiadomienie o referendum” od „surowego głosu referendum”.

## 5. Docelowy kierunek zależności

Roboczy model warstw:

```text
core
  - techniczne i generyczne mechanizmy; bez importów modeli domenowych

chat
  - usługa komunikacyjna/platformowa; zna core, nie zna domen

aplikacje domenowe
  - board / tasks / glosowania / ankiety / events / obywatele / bookkeeping / resources
  - mogą korzystać z core oraz integracji platformowych, ale nie importują home/zzz

meetings
  - moduł domenowy transkrypcji i analizy spotkań
  - zna core i publiczne usługi board; nie jest importowany przez core

home / zzz
  - warstwa kompozycji, routing, dashboard, digest, konfiguracja procesów
  - może znać aplikacje domenowe
```

`site_settings` jest obecnie liściem konfiguracyjnym używanym szeroko w projekcie. Nie traktujemy go jako pierwszego problemu, ale docelowo warto odróżnić generyczną konfigurację instancji od domenowych preferencji użytkownika.

## 6. Decyzja nazewnicza nowego modułu

Robocza nazwa: `meetings`.

Uzasadnienie: granica domenowa dotyczy spotkania jako całości, a ASR/LLM są tylko mechanizmami. W przyszłości moduł może naturalnie obejmować dalsze artefakty spotkań. Jeśli zakres ma pozostać wyłącznie technicznym przetwarzaniem mowy na tekst, alternatywą jest `transcriptions`.

Przed rozpoczęciem Fazy 1 należy potwierdzić nazwę, bo późniejsza zmiana będzie niepotrzebnie kosztowna.

---

# Fazy wdrożenia

## Faza 0 — Baseline i zapora architektoniczna

Cel: zatrzymać pogarszanie zależności zanim zaczniemy przenosić kod.

- [x] Wygenerować aktualną listę importów między aplikacjami i zapisać ją jako baseline do review.
- [x] Dodać `scripts/check_architecture.py` oparty o AST, bez nowej zależności zewnętrznej.
- [x] Zdefiniować w skrypcie pierwsze reguły:
  - `core` nie może importować aplikacji domenowych;
  - `chat` nie może importować `ankiety`, `board`, `glosowania`, `tasks`, `obywatele`, `bookkeeping`, `events`, `resources` ani `home`;
  - aplikacje domenowe nie mogą importować `home`/`zzz`;
  - `home`/`zzz` pozostają warstwą kompozycji i mogą importować domeny.
- [x] Obecne naruszenia umieścić w jawnej, komentowanej allowliście przejściowej. Skrypt ma blokować nowe naruszenia, a nie od razu cały projekt.
- [x] Podpiąć kontrolę do pre-commit/CI i dokumentacji weryfikacji.

Kryterium zakończenia: nowe importy łamiące kontrakt nie przechodzą CI; istniejący baseline nie rośnie.

## Faza 1 — Moduł `meetings` dla transkrypcji i analizy

Cel: usunąć domenę spotkań z `core` i zachować obecne zachowanie użytkownika.

### 1.1 Inwentaryzacja i zabezpieczenie zachowania

- [x] Ustalić ostateczną nazwę modułu: `meetings` albo `transcriptions`.
- [x] Zinwentaryzować wszystkie publiczne punkty wejścia:
  - REST: stan, toggle, upload segmentu;
  - WebSocket: stan początkowy i broadcast;
  - command `analyze_transcription`;
  - scheduler;
  - szablon `base.html` i `transcription.js`.
- [x] Dopisać brakujące testy charakteryzujące obecne zachowanie tam, gdzie obecne testy nie pokrywają kontraktu endpointów.
- [x] Zanotować, które cache keys, nazwy command i ścieżki mediów są kontraktami, których nie wolno zmienić przypadkiem.

### 1.2 Przeniesienie backendu

- [x] Utworzyć aplikację `meetings` bez modeli i bez migracji w pierwszym kroku.
- [x] Przenieść z `core/services/transcription.py`:
  - stan włączenia transkrypcji,
  - walidację aktywności i grace period,
  - zapis segmentów WAV,
  - integracje ASR HTTP/gRPC/ElevenLabs,
  - usuwanie/zachowywanie segmentów.
- [x] Przenieść z `core/services/transcription_analysis.py`:
  - parsowanie transkrypcji,
  - wygładzanie przez LLM,
  - ekstrakcję wiedzy/action points,
  - zapis sekcji analizy.
- [x] Przenieść z `board/services.py` funkcje specyficzne dla dokumentu transkrypcji do `meetings`:
  - prefix slugów `transkrypcje-`,
  - markery sekcji analizy,
  - append entry,
  - rendering pojedynczego wpisu,
  - zastępowanie sekcji analizy.
- [x] Pozostawić w `board` wyłącznie generyczny model dokumentu/postu. `meetings` może korzystać z modelu `Post`, ale `board` nie powinien znać reguł spotkań.
- [x] Przenieść command `analyze_transcription` do `meetings`, zachowując nazwę command używaną przez scheduler.
- [x] Zweryfikować scheduler i jego testy bez zmiany harmonogramu.

### 1.3 Przeniesienie endpointów i frontendu

- [x] Przenieść widoki transkrypcji z `chat/views.py` do `meetings/views.py`.
- [x] Ustawić nowe kanoniczne adresy pod `meetings`, np. `/meetings/api/transcription/`.
- [x] Przez jedno wydanie zachować stare adresy `/chat/api/transcription/...` jako cienkie aliasy/wrappery, żeby otwarte zakładki przeglądarki nie zepsuły się podczas deploymentu.
- [x] Przenieść `chat/static/chat/js/transcription.js` do `meetings/static/meetings/js/transcription.js` i zaktualizować `base.html`.
- [x] Nie zmieniać protokołu WebSocket ani formatu komunikatów w tej fazie.

### 1.4 Usunięcie zależności przejściowych

- [x] Po przeniesieniu usunąć stare re-exporty i importy `core.services.transcription*`.
- [x] Przenieść lub zaktualizować testy `core/test_transcription_analysis.py` i `chat/tests/test_transcription.py`.
- [x] Usunąć testy z `board/test_services.py`, które dotyczą wyłącznie dokumentu transkrypcji, albo przenieść je do testów `meetings`.

Kryteria zakończenia:

- `core` nie zawiera kodu ASR/LLM ani analizy spotkań;
- `board` nie zna formatu dokumentu transkrypcji;
- endpointy, scheduler i frontend działają bez zmiany zachowania;
- pełny runner przechodzi.

## Faza 2 — Najbardziej opłacalny podział: `core/notifications.py`

Cel: rozbić największy backendowy god object w sposób mechaniczny i niskiego ryzyka.

Dlaczego ten plik zamiast od razu `app.js` albo `vote.py`:

- jest centralny dla architektury powiadomień i bezpośrednio blokuje separację preferencji oraz kolejkę async;
- ma już szerokie testy;
- podział można wykonać bez zmiany zachowania;
- `vote.py` dotyczy krytycznej logiki referendum i powinien być refaktoryzowany dopiero po ustabilizowaniu granic modułów.

### 2.1 Zabezpieczenie zachowania

- [x] Zweryfikować pokrycie obecnych testów dla:
  - fail-closed nieznanego `push_event`,
  - filtrowania odbiorców i preferencji,
  - unsubscribe/List-Unsubscribe,
  - FCM/WebSocket/email,
  - throttlingu edycji dokumentu,
  - synchronicznej i wątkowej ścieżki dispatch.
- [x] Dodać brakujące testy charakteryzujące przed przenoszeniem kodu.

### 2.2 Mechaniczny podział odpowiedzialności

Docelowy układ roboczy:

- `core/notifications.py` — cienka fasada kompatybilności i/lub receiver sygnałów domenowych;
- `core/notification_payloads.py` — budowa payloadu, ikony, click_action, identyfikatory;
- `core/notification_delivery.py` — transport FCM, WebSocket i e-mail;
- `core/notification_policy.py` — mapowanie `push_event`, kanały, fail-closed, throttling;
- `core/notification_preferences.py` — generyczny interfejs preferencji bez znajomości modelu `Uzytkownik`.

- [x] Przenosić funkcje małymi krokami, zachowując publiczne nazwy używane przez testy i aplikacje.
- [x] Nie zmieniać semantyki wątków w tej fazie; najpierw sam podział.
- [x] Po ustabilizowaniu ograniczyć `core/notifications.py` do receiverów albo jasnej fasady.

Kryterium zakończenia: żaden receiver ani test nie zależy od wewnętrznego układu modułu; plik przestaje być miejscem mieszającym transport, polityki, preferencje i integracje domenowe.

## Faza 3 — Ujednolicona kolejka powiadomień bez naruszania referendum

Cel: zastąpić fire-and-forget wątki trwałym, retryable mechanizmem tam, gdzie jest to bezpieczne i uzasadnione.

### 3.1 Klasyfikacja powiadomień

- [x] Sklasyfikować wszystkie obecne wysyłki jako:
  1. krytyczne/transakcyjne dla konta i bezpieczeństwa — pozostają synchroniczne albo wymagają osobnej decyzji;
  2. powiadomienia społecznościowe FCM/WebSocket — kandydat do kolejki;
  3. digest i bulk email — pierwszy kandydat do kolejki;
  4. payment reminders — kandydat do kolejki po digestach;
  5. chat notifications — już mają Redis Streams, do ujednolicenia bez regresji.

Klasyfikacja obecnych ścieżek: e-mail potwierdzenia adresu pozostaje synchroniczny; digest jest pierwszym jobem Redis Streams; nienasycone broadcasty domenowe FCM/WebSocket są drugim jobem za osobną flagą; przypomnienia o płatnościach są trzecim jobem za osobną flagą; powiadomienia czatu zachowują osobny worker i logikę scalania/cooldownu.

### 3.2 Wspólne prymitywy Redis Streams

- [x] Wydzielić generyczne operacje Streams z `chat/notification_queue.py` dopiero przy drugim realnym użyciu, żeby nie tworzyć przedwczesnej abstrakcji.
- [x] Użyć ich do nowej kolejki ogólnych powiadomień i stopniowo zrefaktoryzować kolejkę czatu na te same prymitywy.
- [x] Zdefiniować envelope zadania:
  - stabilny `job_id`,
  - typ/kanał,
  - odbiorca lub zasada wyboru odbiorców,
  - payload bez sekretów,
  - `dedupe_key`,
  - licznik prób i informację o ostatnim błędzie.
- [x] Dodać obsługę poison messages: po limicie prób przenoszenie do stream/key failed z powodem, bez nieskończonej pętli.

Payload digestu zawiera wyrenderowaną treść e-maila, ale nie zapisuje adresu odbiorcy (worker pobiera aktualny adres po `user_id`). Payload payment reminder zawiera wyłącznie identyfikatory delivery/due/recipient, a worker odtwarza aktualny stan i treść z bazy. Po ack treść jest usuwana ze streamu; dead-letter przechowuje wyłącznie metadane i klasę błędu. Surowe głosy referendum, kody ani wybory nie są jobami tej kolejki.

### 3.3 Worker i wdrożenie

- [x] Dodać command `run_notification_worker` dla powiadomień ogólnych.
- [x] Zdecydować, czy worker czatu i worker ogólny pozostają osobnymi procesami, czy jeden proces obsługuje kilka streamów. Kryterium: izolacja awarii i prostota deploymentu.
- [x] Zaktualizować `docker-compose.yml` jako środowisko deweloperskie.
- [x] Przygotować osobną zmianę GitOps dla produkcyjnego workloadu workera.
- [x] Dodać logowanie `job_id`, typu, liczby prób, wyniku i czasu dostarczenia; bez logowania treści wrażliwych.

### 3.4 Migracja zachowania po etapach

- [x] Etap 1: digest email.
- [x] Etap 2: nienasycone broadcasty FCM/WebSocket.
- [x] Etap 3: payment reminders.
- [x] Etap 4: decyzja, czy chat przechodzi na wspólny worker, czy zostaje wyspecjalizowany.
- [x] Każdy etap za flagą konfiguracyjną lub jasnym feature switchem, z możliwością szybkiego powrotu.
- [x] Etap 1 ma flagę `DIGEST_EMAIL_QUEUE_ENABLED`, domyślnie wyłączoną; produkcyjne włączenie wymaga osobnej zmiany GitOps dodającej worker.
- [x] Etap 2 ma flagę `NOTIFICATION_BROADCAST_QUEUE_ENABLED`, domyślnie wyłączoną; produkcyjne włączenie wymaga wdrożonego workera ogólnego, a błąd enqueue powoduje fallback do dotychczasowej bezpośredniej ścieżki.
- [x] Etap 3 ma flagę `PAYMENT_REMINDER_QUEUE_ENABLED`, domyślnie wyłączoną; worker dostarcza po ID z bazy, a scheduler może powtórzyć enqueue po utracie RAM-only kolejki dzięki trwałemu `PaymentReminderDelivery`.
- [x] Usunąć wątki fire-and-forget dopiero po udanym przejściu etapu.

### 3.5 Gwarancje

- [x] Przyjąć semantykę at-least-once; dokładnie-once nie jest możliwe dla SMTP/FCM.
- [x] Idempotentność zapewniać przez stabilne klucze i krótkie markery dostarczenia; nie obiecywać więcej niż best-effort deduplication.
- [x] Surowe głosy referendum są poza zakresem tej kolejki — invariant z sekcji 4 pozostaje nienaruszalny.

Kryterium zakończenia: restart procesu nie powoduje cichej utraty zaplanowanych powiadomień objętych zakresem; brak duplikatów w typowych testach retry; surowe głosy nie pojawiają się w SQL/outbox/logach.

## Faza 4 — Rozpięcie cykli `chat` i preferencji użytkownika

Cel: usunąć najważniejsze zależności zwrotne bez wielkiej migracji modeli.

### 4.1 Rejestr źródeł pokoi dyskusyjnych

- [x] Rozszerzyć istniejący mechanizm `register_room_permission_checker` albo dodać obok niego rejestr źródeł dyskusji.
- [x] Interfejs ma pozwalać domenie zarejestrować:
  - `app_label`,
  - fabrykę queryset/iterator obiektów,
  - checker uprawnień,
  - opcjonalne reguły naprawy membershipu.
- [x] Rejestracja odbywa się w `apps.py` aplikacji domenowej; `chat` nie importuje modeli domen.
- [x] Przepisać `repair_discussion_rooms` tak, aby korzystał z rejestru zamiast `model_map` z bezpośrednimi importami `Post`, `Decyzja`, `Survey`, `Task`.
- [x] Zachować obecne opcje `--audit`, `--dry-run`, `--repair-source-data` i wymóg potwierdzenia backupu.

### 4.2 Rejestr integracji pokoju audio i stanu początkowego WebSocket

- [x] Zastąpić bezpośrednie importy `obywatele.services` w `chat` providerem rejestrowanym przez `obywatele`.
- [x] Dla stanu transkrypcji w `ChatConsumer` wprowadzić generyczny provider initial state albo inny minimalny mechanizm rejestracyjny.
- [x] `meetings` rejestruje swój stan zamiast być importowanym przez `chat`.
- [x] Nie zmieniać formatu websocketowych komunikatów.

### 4.3 Separacja preferencji powiadomień

- [x] Przenieść implementację preferencji związanych z profilem do `obywatele`.
- [x] W `core` zostawić tylko generyczny interfejs/provider, np. operacje:
  - czy użytkownik zrezygnował z powiadomień,
  - nagłówki unsubscribe,
  - czy push jest włączony dla kategorii,
  - identyfikatory odbiorców dla kategorii.
- [x] `obywatele` rejestruje implementację przy starcie aplikacji.
- [x] Usunąć import `Uzytkownik` z `core/services/notifications.py`.
- [x] Udokumentować pozostały kontrakt profilu używanego przez presence/utils albo oznaczyć go jako osobny dług do późniejszej decyzji; nie rozszerzać tej fazy ponad zakres powiadomień.

Kryteria zakończenia:

- produkcyjny kod `chat` nie importuje modeli/serwisów aplikacji domenowych;
- `core` nie importuje `Uzytkownik` ani modeli `board`;
- kontrola architektury z Fazy 0 przechodzi bez nowych wyjątków.

## Faza 5 — Frontend bez nowego frameworka

Cel: zmniejszyć kruchość hx-boost/lifecycle i ilość inline JS, zachowując obecny stack.

### 5.1 Inline scripts

- [x] Zinwentaryzować inline bloki `<script>` i sklasyfikować je jako:
  - konfigurację danych,
  - inicjalizację modułu,
  - logikę do przeniesienia,
  - przypadki do usunięcia jako martwe.

  Inwentaryzacja 2026-12-22 znalazła 25 bloków bez `src`, w tym 24 produkcyjne; dokumentacyjny `docs/UI_STANDARDS.html` jest wyjątkiem demonstracyjnym. Nie stwierdzono oczywistego martwego kodu. Konfiguracja danych: `base.html` (URL-e akcji, presence i18n), `chat/chat.html`, `chat/_embedded_chat.html`, `tasks/task_detail.html` (i18n oraz URL/ID reorder). Wczesna inicjalizacja lub montaż: `base.html` (anti-FOUC theme, przywracanie URL aktywności, konfiguracja HTMX, patch linków sidebaru, pozycjonowanie toastów), `home/home.html` (sortowalny dashboard), `home/search.html` i `home/activity.html` (chip filters), `tasks/task_form.html` (popover). Logika do przeniesienia: karuzela dokumentów, kalendarz dashboardu, link „moje zadania”, kalendarz/filtr dnia wydarzeń, mark-all-read, quick links w `site_admin`, avatar profilu, toggle push osoby, krok kwoty transakcji, potwierdzenie usunięcia e-maila.
- [x] Dane konfiguracyjne przenosić do `data-*` albo `<script type="application/json">`.
- [x] Wykonywalny inline JS przenosić do modułów ES.
- [x] Docelowy stan: zero wykonywalnych inline bloków poza jawnie udokumentowanymi wyjątkami.

  Osiągnięty stan 2026-12-22: produkcyjne szablony nie zawierają wykonywalnych inline skryptów; jedynym wyjątkiem jest demonstracyjny `docs/UI_STANDARDS.html`. Kontrola jest egzekwowana przez `scripts/regression_scan.py` w pre-commit i CI.

### 5.2 Podział `app.js` przyrostowo

- [x] Zacząć od niezależnych liści o niskim ryzyku:
  - theme,
  - walidacja rozmiaru plików,
  - activity feed layout,
  - quick links,
  - topbar search.
- [x] Następnie wydzielić moduły większego ryzyka:
  - PagePrefs,
  - responsive controls,
  - link titles,
  - akcje feedu,
  - nawigacja/lifecycle bootstrap.
- [x] `app.js` ma zostać cienkim bootstrap/mount orchestratorem; nie dokładać do niego nowej logiki.
- [x] Nie zmieniać publicznego zachowania `wk:page-content-loaded` bez osobnego planu.
- [x] Każdy wydzielony fragment testować w Jest jako logikę oddzieloną od DOM, zgodnie z obecną konwencją.

### 5.3 Największe moduły funkcjonalne

- [x] Po `app.js` rozważyć `chat.js` i `citizens_list.js`, ale dopiero na podstawie inwentaryzacji odpowiedzialności.
- [x] Nie wykonywać dużego przepisywania czatu; wydzielać tylko wyraźnie niezależne części.

  Inwentaryzacja 2026-12-22: `chat.js` (1678 linii) łączy routing pokoi i filtry listy, mount/unmount przy boostowanej nawigacji, singleton WebSocket, join/leave, renderowanie wiadomości oraz współdzielony stan odpowiedzi, reakcji, głosów, read-by i szkiców. `citizens_list.js` (2796 linii) jest przede wszystkim kontrolerem globalnego pokoju audio LiveKit: sesji/własności, reconnectów, jakości połączenia, floor, synchronizacji transkrypcji i publikowania mikrofonu; dodatkowo zawiera udostępnianie ekranu z overlayem oraz mniejszą, względnie niezależną część listy obywateli (wyszukiwarka, odświeżanie presence i ukrywanie nazw). W tej fazie nie wydzielono z nich kodu: obie części mają gęsto sprzężony stan, a audio/floor było równolegle rozwijane, więc koszt i ryzyko mechanicznego rozcięcia przewyższały korzyść. Ewentualne kolejne wydzielenia powinny zaczynać się od czystych pomocników z osobnymi testami, nie od przepisywania lifecycle czatu ani audio.

Kryteria zakończenia:

- inline executable scripts praktycznie znikają;
- `app.js` jest bootstrap/em, a nie zbiorem niezależnych funkcji;
- istniejące testy Jest i Playwright przechodzą, w szczególności scenariusze boostowanej nawigacji czatu.

## Faza 6 — Scheduler jako ograniczone ryzyko operacyjne

Ponieważ federacja zakłada niezależne instancje utrzymywane przez różne grupy, nie projektujemy rozproszonego schedulera multi-node. Zakres ograniczamy do higieny operacyjnej.

- [x] Udokumentować kanoniczny model procesów: HTTP/Daphne, worker powiadomień, `run_scheduler`.
- [x] Ustawić produkcyjny scheduler wyłącznie jako dedykowany workload `run_scheduler`.
- [x] Zweryfikować, że proces HTTP nie startuje schedulera.
- [x] Dodać prostą obserwowalność: log startu, lock acquired/skipped, czas zadań, ostatni błąd.
- [x] Nie implementować multi-node locking poza obecną blokadą plikową, dopóki model jednej instancji na serwer/grupę tego nie wymaga.

Stan 2026-12-22: `docs/DEPLOYMENT_INSTRUCTIONS.md` opisuje kanoniczny model procesów, invariant `SCHEDULER_ENABLED=true` wyłącznie dla workloadu `run_scheduler` oraz logi operacyjne. W `flux-cluster` wspólny ConfigMap ma `SCHEDULER_ENABLED: "false"`; wszystkie 14 manifestów `scheduler.yaml` uruchamia `run_scheduler` z `SCHEDULER_ENABLED=true`, a żaden manifest poza `scheduler.yaml` nie ustawia tej flagi na `true`. HTTP/Daphne jest dodatkowo zabezpieczone testem `test_http_process_stays_disabled`. Docker Compose odzwierciedla ten podział: dodano osobny serwis `scheduler`, a web oraz oba workery mają jawne `SCHEDULER_ENABLED=false`. Logi startu/locka zawierają ścieżkę locka, instancję i PID, a `run_scheduler` rozróżnia wyłączenie flagi od zajętego locka. Nie dodawano multi-node locking.

Kryterium zakończenia: operator instancji może jednoznacznie stwierdzić, który proces powinien być uruchomiony i czy scheduler żyje.

---

# Rekomendowana kolejność realizacji

1. Faza 0 — zapora architektoniczna, bo zabezpiecza wszystkie kolejne prace.
2. Faza 1 — `meetings`, bo jest jawnie zatwierdzona i usuwa najbardziej oczywiste zanieczyszczenie `core`.
3. Faza 2 — podział `core/notifications.py`, bo odblokowuje kolejkę i separację preferencji.
4. Faza 4.3 — preferencje powiadomień, zanim kolejka zacznie zależeć od nich trwale.
5. Faza 3 — worker/kolejka ogólna, etapami.
6. Faza 4.1–4.2 — rejestry czatu i usunięcie pozostałych cykli.
7. Faza 5 — frontend, równolegle lub po stabilizacji backendu.
8. Faza 6 — dokumentacja/proces schedulera jako domknięcie operacyjne.

Fazy 1 i 5 są względnie niezależne. Nie należy jednak prowadzić równolegle dużych zmian w `core/notifications.py` i kolejce — to by zwiększyło ryzyko konfliktów i trudnych do zdiagnozowania regresji.

# Weryfikacja dla każdej fazy

Minimalny zestaw zależny od zakresu:

- `.venv\Scripts\python.exe -m ruff check .`
- `.venv\Scripts\python.exe -m ruff format --check .`
- `.venv\Scripts\python.exe manage.py check` z `DJANGO_SETTINGS_MODULE=zzz.test_settings`
- `.venv\Scripts\python.exe manage.py makemigrations --check --dry-run`
- testy pytest dotkniętych aplikacji
- testy Jest dotkniętych modułów JS
- pełny runner `.venv\Scripts\python.exe scripts\run_tests.py` przed zamknięciem fazy
- Playwright przy zmianach UI, hx-boost, czatu lub lifecycle

Dla zmian w kolejce dodatkowo:

- test restartu workera w trakcie przetwarzania,
- test retry/poison message,
- test idempotentnego dedupe,
- test braku danych głosu w payloadach i logach.

Dla `meetings` dodatkowo:

- test grace period po wyłączeniu transkrypcji,
- test niepoprawnego rozmiaru/formatu segmentu,
- test braku konfiguracji ASR/LLM jako degradacji bez awarii,
- test idempotentnej analizy z `--force` i bez `--force`.

# Ryzyka i zasady łagodzenia

- **Zmiana kontraktów URL/WebSocket:** najpierw aliasy i brak zmiany formatu komunikatów; dopiero później czyszczenie.
- **Duplikaty powiadomień po migracji do kolejki:** etapowa migracja, stabilne klucze, testy retry, brak równoległego wysyłania przez wątek i worker.
- **Utrata anonimowości referendum:** invariant z sekcji 4; review wymaga rozróżnienia metadanych referendum od surowego głosu.
- **Rejestry w `apps.ready()` ukrywają kolejność inicjalizacji:** rejestracja ma być idempotentna albo fail-fast przy konflikcie; testy startu aplikacji muszą wykrywać brak rejestracji.
- **Zbyt szeroki refaktor frontendu:** tylko przyrostowe wydzielanie, z testami lifecycle, bez frameworka.
- **Zmiany schematu:** pierwsza iteracja `meetings` nie potrzebuje modeli; każda przyszła migracja wymaga osobnej konsultacji zgodnie z AGENTS.md.

# Kryteria zamknięcia całego planu

- [x] `core` nie importuje modeli aplikacji domenowych.
- [x] `chat` nie importuje aplikacji domenowych w produkcyjnym kodzie.
- [x] Transkrypcja i analiza spotkań nie leżą w `core` ani `board`.
- [x] Kontrola importów działa w CI i nie dopuściła do wzrostu baseline.
- [x] Fire-and-forget wątki powiadomień objętych zakresem zostały zastąpione retryable workerem albo świadomie udokumentowane jako synchroniczne.
- [x] Surowe głosy referendum nadal nie trafiają do SQL/outbox/logów.
- [x] `core/notifications.py` nie jest już god-objectem mieszającym transport, politykę i receiver sygnałów.
- [x] Wykonywalne inline skrypty są usunięte albo wyjątkowo udokumentowane.
- [x] Model procesów produkcyjnych jest opisany i zrozumiały dla niezależnego operatora instancji.

Stan zamknięcia 2026-12-22: pełny `scripts/run_tests.py` z Playwright przechodzi (1831 testów pytest, 512 testów Jest w 67 suitach, 67 testów Playwright zaliczonych i 18 pominiętych). Invariant referendum został zweryfikowany jako brak skorelowanego zapisu kodu lub wyboru z użytkownikiem/czasem oddania głosu; istniejący, zamierzony mechanizm tasowanego zapisu `VoteCode` dopiero po zamknięciu referendum pozostał bez zmian. Pozostała jedna jawna pozycja listy przejściowej `glosowania/management/commands/vote.py -> zzz`, objęta późniejszym refaktorem maszyny referendum poza zakresem tego planu.
