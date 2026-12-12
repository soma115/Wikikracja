# Plan porządków: martwy kod, duplikacje i błędy architektoniczne

## Status

Plan powstał z przeglądu całej bazy kodu (2026-11). Wszystkie ustalenia zostały
zweryfikowane bezpośrednio w kodzie. Odrzucono fałszywe trafienia skanowania:

- szablony `bookkeeping/category_form.html`, `category_confirm_delete.html`,
  `partner_form.html`, `partner_confirm_delete.html` są **żywe** — Django
  rozwiązuje je konwencją nazw w generycznych widokach klasowych;
- `glosowania/views.py::generate_code` i `chat/views.py::check_image_type`
  mają realne wywołania;
- `core/colors.py` jest używany przez providery wyszukiwania wszystkich
  aplikacji.

Zasada realizacji: każdy punkt kończymy osobnym, logicznie wyizolowanym
zestawem zmian z weryfikacją dobraną do ryzyka (sekcja 4 AGENTS.md). Punkty
dotykające obszarów chronionych sekcją 2 AGENTS.md wymagają osobnej zgody —
są oznaczone.

## 1. Martwy kod

### 1.1. Niedokończona i nieaktualna federacja reakcji/odczytów w czacie

**Dowody:** `chat/federation.py` linie 396-530 oraz stałe w liniach 35-36:

- `deliver_reaction` (L416), `deliver_read` (L437) — brak wywołań; obsługa
  reakcji i odczytów w `chat/command_handlers.py` (`react`, `mark_read`,
  `mark_read_bulk`) nigdy ich nie używa;
- `apply_federated_reaction` (L498), `apply_federated_read` (L518) — brak
  endpointów; `chat/urls.py` rejestruje wyłącznie `federation/info/` i
  `federation/message/`;
- pomocnicze `schedule_federated_event` (L401), `federated_actor_name` (L396),
  `_log_federated_event_error`, `_find_federated_message` (L450),
  `_federated_read_by_payload` (L461), `_message_federation_reference` (L361)
  istnieją wyłącznie na potrzeby tego klastra;
- kod jest **nieaktualny**: `apply_federated_reaction` waliduje reakcje
  względem wycofanego zestawu `{'bulb','question','upvote','downvote'}`,
  podczas gdy obecne reakcje to siedem kategorii z `chat/reactions.py`
  (`solid_reasoning` itd.). Po ewentualnym podpięciu cicho odrzucałby
  wszystkie obecne reakcje.

Kontekst: `docs/postponed/PLAN_FEDERACJA_ROZPROSZONA.md` zakłada projekt
endpointów reakcji/odczytu „po osobnej zgodzie" — obecny szkic i tak by go
nie spełniał, bo nie przewiduje weryfikacji HMAC tych zdarzeń w obecnej
postaci.

**Decyzja produktowa wymagana przed realizacją:**

- [ ] zdecydować: usunąć klaster (historia Gita go zachowuje) **albo**
  świadomie dokończyć federację reakcji/odczytów jako osobny projekt
  (wtedy ten punkt wypada z porządków).

**Wariant usunięcia:**

- [ ] usunąć `deliver_reaction`, `deliver_read`, `apply_federated_reaction`,
  `apply_federated_read` z `chat/federation.py`;
- [ ] usunąć osierocone helpery: `schedule_federated_event`,
  `federated_actor_name`, `_log_federated_event_error`,
  `_find_federated_message`, `_federated_read_by_payload`,
  `_message_federation_reference` (o ile nieużywane przez żywy kod);
- [ ] usunąć stałe `FEDERATION_REACTION_PATH` i `FEDERATION_READ_PATH`;
- [ ] sprawdzić, czy `_deliver_event` pozostaje używane wyłącznie przez
  `deliver_message` i uprościć, jeśli tak;
- [ ] weryfikacja: Ruff, Django check, testy czatu;
- [ ] wpis do `docs/LOG_AI.md`.

### 1.2. Porzucone szablony i osierocone metadane modułów dashboardu

**Dowody — szablony bez żadnego odwołania** (poza wpisami w `.po`
i dokumentacją):

| Plik | Linie | Uwagi |
|---|---|---|
| `home/templates/home/_language_switcher.html` | 36 | rozbieżny duplikat — patrz niżej |
| `home/templates/home/includes/confirm_delete_buttons.html` | 23 | |
| `obywatele/templates/obywatele/map_public.html` | 10 | widok renderuje wyłącznie `obywatele/map.html` |
| `bookkeeping/templates/bookkeeping/_nav.html` | 11 | szablony dziedziczą po `menu.html` |
| `home/templates/home/includes/module_card.html` | 7 | jedyny konsument `DASHBOARD_MODULES` |
| `board/templates/board/_post_detail_back.html` | 4 | |

**Osierocony backend:** `home/services/dashboard.py` L33-58 definiuje
`DASHBOARD_MODULES` (8 wpisów z tłumaczeniami), a `get_public_context`
wstrzykuje je do kontekstu jako `dashboard_modules` — żaden szablon tego
nie konsumuje. Wygląda to na niedokończony redesign strony publicznej albo
regresję.

**Szczególny przypadek `_language_switcher.html`:** funkcja przełączania
języka jest żywa, ale zrealizowana inline w `base.html` (L349-355, wariant
pojedynczego przełącznika). Martwy partial zawiera rozbieżną, dwuopcyjną
wersję z własnymi tłumaczeniami. Testy w `obywatele/tests/test_views.py:447`
przechodzą, bo sprawdzają tylko obecność URL-a `set_language` — maskują
problem zamiast go wykrywać. Edycja partiala nie zmienia nic w produkcie.

**Decyzje produktowe (podjęte 2026-12-12):**

Historia Gita wyjaśniła pochodzenie obu artefaktów: commit `ff393825`
(2026-09-14, „Dokumenty systemowe + publiczny blog + poprawki UI") celowo
usunął renderowanie kart modułów, zastępując je edytowalnym dokumentem
systemowym `start.text`, oraz zastąpił partial przełącznika języka wersją
inline w nowym topbarze. Pozostałości to nieporządek po świadomej przebudowie,
nie regresja.

- [x] karty modułów: **usunąć** `DASHBOARD_MODULES` + `module_card.html`
  (nie przywracać renderowania — strona publiczna pozostaje sterowana
  edytowalnym dokumentem startowym);
- [x] przełącznik języka: **usunąć martwy partial bez zmiany UX** — obecny
  inline toggle w `base.html` jest funkcjonalny dla dwóch języków;
  ewentualna zmiana na wariant dwuopcyjny to osobny temat UX, do rozważenia
  gdyby zgłaszali się zdezorientowani goście.

**Realizacja:** ✅ zrealizowano 2026-12-12

- [x] usunąć martwe szablony z listy powyżej;
- [x] usunąć `DASHBOARD_MODULES` i wstrzykiwanie `dashboard_modules`
  w `get_public_context`;
- [x] usunąć osierocone tłumaczenia przy najbliższej kompilacji tłumaczeń
  (nie ręcznie — plik generowany);
- [x] weryfikacja: testy home/obywatele, Django check;
- [x] wpis do `docs/LOG_AI.md`.

## 2. Duplikacje

### 2.1. Serializacja „chipa użytkownika" kopiowana w 4-5 miejscach

**Dowody — ten sam kształt słownika** (`user_id/username/display_name/
initials/avatar_url/citizen_color_class` + rozpakowane `presence_data`):

- `chat/serializers.py` L82-92 (payload `read_by`);
- `chat/room_repository.py` L208-220 (`get_read_by_data`);
- `tasks/views.py` L283-299 (`_serialize_user` — dodatkowo `profile_url`);
- `chat/federation.py` L466-477 (w martwym klastrze z pkt 1.1 — znika razem
  z nim);
- wariant autora wiadomości: `chat/serializers.py` L156-163.

Dryf już nastąpił: fallback awatara to raz `'/static/home/images/favicon.ico'`,
raz `""`, a wersja federowana `/anonymous.svg` z `presence_status='red'`.

Wszystkie składniki (`user_display_name`, `user_initials`,
`citizen_color_class`, `presence_data`) należą do `core`, więc naturalne
miejsce wspólnego helpera już istnieje — bez łamania warstw.

**Realizacja:**

- [ ] dodać helper `user_chip_payload(user)` w `core/utils.py`, z opcjonalnym
  `extra`/`profile_url` dla wariantu zadań;
- [ ] ujednolicić semantykę fallbacku awatara (zdecydować jedną wartość);
- [ ] podmienić w `chat/serializers.py` (oba miejsca),
  `chat/room_repository.py`, `tasks/views.py`;
- [ ] sprawdzić payloady WebSocket w testach JS/Python — kształt musi
  pozostać identyczny dla klienta;
- [ ] weryfikacja: testy czatu i zadań (pytest + Jest);
- [ ] wpis do `docs/LOG_AI.md`.

### 2.2. Boilerplate licznika nieprzeczytanych + klasy `tw-chat-room-pulse`

**Dowody — ten sam idiom w co najmniej 10 miejscach w 6 aplikacjach:**
pobierz `get_unread_message_counts_for_rooms_sync`, dopisz atrybut do
obiektów, wylicz `'tw-chat-room-pulse' if count else ''`:

- `ankiety/views.py` L160-163 i L272-273;
- `tasks/views.py` L159, L231-233, L699-700;
- `board/views.py` L143-146;
- `glosowania/views.py` L422-424, L813-826;
- `obywatele/views.py` L468, L1219;
- `chat/views.py` L161.

Dryf nazewniczy już jest faktem: board używa `chat_room_unread_count`,
pozostałe aplikacje `chat_unread_count` — szablony muszą znać konwencję
swojej aplikacji zamiast jednej wspólnej.

**Realizacja:**

- [ ] dodać `annotate_chat_unread(user, objects, room_attr='chat_room_id')`
  w `chat/services.py` (czat jest właścicielem danych pokoi — zgodne
  z architekturą), ustawiającą spójnie nazwane atrybuty licznika i klasy
  pulsu;
- [ ] ujednolicić nazwę atrybutu we wszystkich aplikacjach i szablonach
  (wybrać jedną konwencję; board wymaga dopasowania szablonów);
- [ ] podmienić mechanicznie wszystkie wywołania, w tym warianty
  jednopokojowe (lista jednoelementowa);
- [ ] nie łączyć z API liczącym nieprzeczytane wiadomości — inna semantyka
  dostępu (kontrakt z sekcji 7 AGENTS.md);
- [ ] weryfikacja: testy widoków list dotkniętych aplikacji;
- [ ] wpis do `docs/LOG_AI.md`.

## 3. Błędy architektoniczne

### 3.1. Feed czatu skaluje się jak O(cała historia wiadomości) — i jest odbudowywany przy każdej wiadomości

**Dowody — dwa współgrające defekty:**

1. `chat/feed.py` L39-53: `get_feed_items` robi
   `prefetch_related('messages', ...)` **bez filtrowania** — do pamięci
   trafia komplet wiadomości wszystkich niezarchiwizowanych pokoi, po czym
   Python odrzuca niemal wszystkie warunkiem `m.time >= since`. Koszt
   odbudowy rośnie liniowo z całkowitą liczbą wiadomości w bazie,
   niezależnie od 90-dniowego okna feedu (`FEED_DAYS`).
2. `chat/signals.py` L140-149: `_invalidate_feed_cache_on_content_change`
   unieważnia globalny cache feedu przy **każdym** zapisie/usunięciu
   wiadomości, zapisie pokoju i zmianie `Room.allowed`. Przy aktywnym
   czacie TTL 1h (`FEED_CACHE_TTL` w `core/services/feed.py`) jest fikcją
   — cache pada co kilka sekund, a każda odbudowa kosztuje O(historii
   czatu). Efekt multiplikatywny: im więcej użytkownicy czatują, tym
   częstsze i droższe odbudowy.

**Realizacja etapami:**

- [ ] **etap A (natychmiastowy, bez zmiany zachowania):** filtrowany
  `Prefetch('messages', queryset=Message.objects.filter(time__gte=since)
  .select_related('sender','sender__uzytkownik'))` w `get_feed_items` —
  redukcja kosztu odbudowy o rzędy wielkości kosztem kilku linii;
- [ ] **etap B (osobna decyzja projektowa):** polityka unieważniania cache
  — opcje: nie unieważniać na zwykłe wiadomości (polegać na TTL),
  wersjonowany klucz cache, aktualizacja przyrostowa cache zamiast pełnej
  odbudowy; uwaga na kontrakt z sekcji 7 AGENTS.md: cache globalny nie może
  zawierać danych zależnych od użytkownika, a anonimowe wiadomości nie
  ujawniają autora ani awatara;
- [ ] weryfikacja etapu A: testy feedu czatu + test integracyjny feedu;
  opcjonalnie test wydajnościowy z generowanymi wiadomościami;
- [ ] wpis do `docs/LOG_AI.md`.

### 3.2. Cykliczna zależność `chat` ↔ `obywatele` na współdzielonym strumieniu WebSocket

**Dowody:**

- `chat/consumers.py` L9 importuje `citizens_audio_room_state_group_name`
  z `obywatele.services` (użycie w L70);
- `obywatele/services.py` L13-14 importuje z powrotem `chat.models.Room`
  i `chat.services` (`ensure_system_rooms`, `send_message`).

Prawdziwy cykl importów między dwiema największymi aplikacjami. Dziś nie
wybucha wyłącznie dlatego, że `consumers.py` ładuje się leniwie przez
routing ASGI — każda zmiana kolejności importów (rejestracja sygnału,
import w `__init__`) może wywołać trudny do zdiagnozowania cykliczny
`ImportError`. Dodatkowo sama funkcja to dwie trywialne linie zależne
tylko od settings/cache (`citizens_audio_instance_number` + formatowanie
nazwy grupy), które „wciągnęły" zależność do całej aplikacji obywateli do
wnętrza singletona `/chat/stream/` — a sekcja 7 AGENTS.md wymaga, by ten
strumień pozostawał współdzielony i neutralny domenowo.

**Realizacja:**

- [ ] przenieść `citizens_audio_instance_number` i
  `citizens_audio_room_state_group_name` (czyste funkcje bez zależności
  domenowych) do `core` (np. `core/presence.py` albo `core/utils.py`);
- [ ] zaktualizować importy w `chat/consumers.py`, `obywatele/views.py`,
  `obywatele/services.py` oraz testach (`obywatele/tests/test_views.py`
  L45, L1211, L1216);
- [ ] potwierdzić brak cyklu: test importu `chat.consumers` bez wcześniejszego
  załadowania `obywatele.services` i odwrotnie;
- [ ] weryfikacja: testy czatu i obywateli (w tym audio room state);
- [ ] wpis do `docs/LOG_AI.md`.

## 4. Problemy rezerwowe (poza pierwszą dwójką — do rozważenia później)

- [ ] **`core/notifications.py` jako god-module:** ~830 linii renderowania
  treści domenowych dla 6+ aplikacji (obywatele, głosowania, wydarzenia,
  zadania, dokumenty, transakcje, ankiety) w warstwie neutralnej
  architektonicznie, plus bezpośredni import `obywatele` w
  `core/services/notifications.py`. Naturalny kierunek: rejestr providerów
  powiadomień na wzór feed/dashboard/search. Uwaga: sekcja 7 AGENTS.md
  wymaga zachowania jednorazowej rejestracji odbiorców i kolejności
  inicjalizacji `core` przed `zzz` — refaktoring kosztowny, opłacalność
  niższa, osobny projekt;
- [ ] **`obywatele/map_data.py` agreguje dane bookkeeping i resources:**
  `normalize_country` jest importowane z powrotem przez
  `bookkeeping/forms.py` (drugi cykl na poziomie aplikacji), reguły adresowe
  rozproszone między `resources.Entity.address_display` a
  `map_data._address_text`. Dodatkowo `Partner.country` pozostaje
  wolnotekstowym CharField przy normalizowanym FK w `resources.Entity`, a
  `PartnerForm.clean_country` domyślnie podstawia 'PL' dla nierozpoznanych
  wartości — ryzyko cichej korekty danych. Naprawa wymaga migracji schematu
  → **obszar chroniony sekcją 2 AGENTS.md, osobna konsultacja**;
- [ ] **`send_email_digest.py` importuje modele bookkeeping/glosowania/tasks
  bezpośrednio** zamiast przez haki rejestru — choć dotyczy to sekcji
  spersonalizowanych (składki, prośby o dołączenie, przypomnienia
  referendów), których obecne haki `prepare_digest_items` nie pokrywają.
  Rozszerzenie rejestru o haki sekcji osobistych to średni nakład,
  umiarkowany zysk;
- [ ] **`group_settings` w `home/views.py`** łączy CRUD szybkich linków
  z zarządzaniem sekretami federacji w jednym widoku. Uwaga:
  `docs/SECURITY_EXCEPTIONS.md` dokumentuje dostęp członków do ustawień
  grupy jako świadomą decyzję — nie klasyfikować jako błędu bez decyzji
  produktowej.

## 5. Sugerowana kolejność realizacji

1. **3.1 etap A** — najwyższy stosunek efektu do nakładu w całym planie
   (kilka linii, brak zmiany zachowania, duży zysk wydajnościowy);
2. **2.1** — niski nakład, przygotowuje grunt pod 2.2 (spójność payloadów);
3. **2.2** — mechaniczna podmiana w ~10 miejscach;
4. **3.2** — przeniesienie ~15 linii, zrywa cykl importów;
5. **1.1 i 1.2** — po decyzjach produktowych (federacja, karty modułów);
6. **3.1 etap B** — osobna decyzja projektowa o polityce cache;
7. problemy rezerwowe z sekcji 4 — wg uznania, każdy jako osobny projekt.
