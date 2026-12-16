# Plan opcji „Wstrzymuję się” w głosowaniach, akceptacji obywateli i ankietach

## Status

**Wstrzymany — do przemyślenia przez użytkownika.** Zadanie dotkniętych obszarów (schemat bazy, logika głosowań, zasady członkostwa) jest objęte zakazem modyfikacji bez konsultacji (AGENTS.md §2), a kilka decyzji biznesowych pozostaje otwartych. Poniższy opis stanu obecnego i zakres prac powstał na podstawie analizy kodu z 2026-11-27; kod nie był zmieniany.

## Cel

Dodać jawny, zapisywany wybór „Wstrzymuję się” do:

1. referendum w `glosowania`,
2. oceny osoby w `obywatele` (stosunek do obywatela / kandydata),
3. ankiet w `ankiety`.

Celem jest rozróżnienie **świadomej decyzji** (użytkownik celowo się wstrzymał) od **braku działania / zaniechania** (użytkownik w ogóle nie zagłosował). Zasada ma zostać dodana do fundamentalnych zasad Wikikracji.

## Stan obecny

### Obywatele — jak ustawiany jest stosunek neutralny

- Relację zapisuje model `Rate` dla pary `obywatel`–`kandydat` (`unique_together`). Pole `rate` (SmallIntegerField, domyślnie `0`, nullable) przyjmuje: `1` = „I accept this person”, `-1` = „I do not accept”, `0` = „Indifferent” — `obywatele/views.py` `szczegoly` (POST `action` = `accept` / `reject` / `reset`).
- Samo otwarcie profilu kandydata **nie tworzy** rekordu `Rate`; rekord powstaje dopiero przy jawnym kliknięciu. Licznik `ratings_neutral` (`rate=0`) jest więc już dziś „świadomą” neutralnością.
- W widoku listy obywateli brak rekordu i zapisane `0` oba dają `personal_acceptance = 0` (`(rating > 0) - (rating < 0)`), więc lista **nie rozróżnia** „nie oceniono” od „obojętny”.
- Reputacja to `Sum('rate')` — każda nowa wartość pola wpływa na sumę reputacji i próg akceptacji.

### Głosowania — dlaczego referendum ma tylko tak/nie

- `VoteCode.vote` to `BooleanField` — kod weryfikacyjny + wartość tak/nie (`glosowania/models.py`).
- `KtoJuzGlosowal` odnotowuje tylko fakt głosowania (kto), bez treści.
- Treść głosu jest buforowana w Redis (`vote_buffer.push_pending_vote` → JSON `{'code': ..., 'vote': bool}`), żeby nie powstawała w tej samej transakcji co `KtoJuzGlosowal` (anonimowość przez brak korelacji czasowej).
- Po zamknięciu referendum komenda `vote` tasuje bufor i robi `bulk_create` do `VoteCode`, a następnie liczy `i.za` / `i.przeciw`. Wynik: `za > przeciw` → zatwierdzone.
- UI: dwa przyciski `tak` / `nie` w `glosowania/templates/glosowania/szczegoly.html`; wyniki pokazują „For / Against” i protokół kodów ✓/✗.

### Ankiety

- `SurveyVote(survey, user, option)` z `UniqueConstraint(survey, user, option)`; ankiety jedno- i wielokrotnego wyboru (`allow_multiple_choice`).
- Brak zaznaczenia w POST **usuwa** dotychczasowy głos („Your vote has been withdrawn”) — brak głosu jest już obsługiwany jako odwołanie, nie jako stan.

## Zakres prac (po podjęciu decyzji)

### Referendum (`glosowania`)

Zmiana jest najgłębsza, bo dotyka trójwartościowości w całym torze anonimizacji:

1. **Schemat:** `VoteCode.vote` (BooleanField) trzeba rozszerzyć do trzech stanów — np. `SmallIntegerField` z choices (`yes`/`no`/`abstain`) albo dodatkowe pole. To wymaga migracji (obszar objęty konsultacją).
2. **Bufor:** `push_pending_vote` serializuje `bool(vote)` — payload musi przenosić trzy wartości; wersjowanie klucza bufora (`_BUFFER_VERSION`) prawdopodobnie do podbicia, bo stary format nie byłby rozróżnialny.
3. **Zapis i liczenie:** `KtoJuzGlosowal` bez zmian (fakt głosowania obejmuje też wstrzymanie); komenda `vote` liczy trzeci licznik (np. `Decyzja.wstrzymalo` — nowa kolumna, migracja) i zapisuje trzeci wariant w protokole.
4. **UI:** trzeci przycisk w formularzu (jest już zarezerwowana ikona `fa-ban` = „głos wstrzymany” w `docs/UI_STANDARDS.html`), trzeci licznik w wynikach, trzeci symbol w protokole kodów.
5. **Reguła wyniku:** obecnie `za > przeciw` — wstrzymania są widoczne, ale czy nie zmieniają progu, to decyzja (patrz niżej).

### Obywatele

- Trzeba rozstrzygnąć relację „wstrzymuję się” do istniejącego „Indifferent” (`rate=0`). Jeśli to osobny stan — potrzebna nowa wartość pola (np. `null` semantycznie, albo nowa stała) + migracja i rozdzielenie liczników; jeśli to to samo — wystarczy przebudować prezentację tak, by „nie oceniono” i „obojętny/wstrzymany” nie wyglądały identycznie na liście.
- Każda nowa wartość `rate` musi być wyłączona z `Sum('rate')` reputacji, żeby nie zmieniać wyników akceptacji.
- Warto też rozważyć pokazanie na liście obywateli stanu „nie oceniono” inaczej niż „obojętnie” — to jest właśnie sedno zadania (rozróżnienie zaniechania od decyzji).

### Ankiety

- Jawne wstrzymanie wymaga osobnego stanu zapisanego per użytkownik — np. rekord `SurveyVote` z `option=NULL` (relaksacja FK/constraints, migracja) albo osobny model/flaga. Nie wolno modelować tego jako „opcji ankietowej”, bo mieszałoby się z opcjami dodawanymi przez uczestników i z wynikami procentowymi.
- W ankietach wielokrotnego wyboru trzeba ustalić, czy „wstrzymuję się” wyklucza zaznaczenie opcji (najprościej: tak — wzajemnie wyłączne).
- Wyniki: osobny licznik wstrzymań poza procentami opcji.

### Zasada fundamentalna

Dopisać zasadę „brak działania ≠ decyzja; wstrzymanie jest pełnoprawnym, zapisywanym głosem”. **Uwaga:** w repozytorium nie znaleziono dokumentu „fundamentalnych zasad Wikikracji” — lokalizacja docelowa wymaga wskazania (kandydaci: `AGENTS.md` §7, nowy dokument w `docs/`, strona w aplikacji).

## Otwarte decyzje do podjęcia

1. **Referendum — reguła wyniku:** czy wstrzymania tylko wyświetlamy (zachowane `za > przeciw`), czy mają wpływ np. na wymagane kworum/próg przyjęcia?
2. **Obywatele:** czy „wstrzymuję się” to nowy, czwarty stan obok accept/indifferent/reject, czy nowa etykieta i prezentacja istniejącego „Indifferent”? Jeśli nowy stan — czy na liście ma być widoczny inaczej niż „nie oceniono”?
3. **Ankiety:** czy wstrzymanie wyklucza wybór opcji (w ankiecie wielokrotnego wyboru)? Czy wynik ankiety ma pokazywać liczbę wstrzymujących się osobno?
4. **Głosowania historyczne:** co z istniejącymi referendum — brak wstrzymań traktować jako `0`, czy oznaczać starsze wyniki jako „przed wprowadzeniem opcji”?
5. **Dokument zasad:** gdzie fizycznie zapisać fundamentalną zasadę?
6. **Nazwa/etykieta:** jednolity label „Wstrzymuję się” we wszystkich trzech modułach? (W obywatelach jest dziś „Indifferent”.)

## Powiązane pliki

- `obywatele/models.py` (`Rate`), `obywatele/views.py` (`szczegoly`, lista), `obywatele/templates/obywatele/szczegoly.html`, `_citizens_list_content.html`, `poczekalnia.html`
- `glosowania/models.py` (`Decyzja.za/przeciw`, `KtoJuzGlosowal`, `VoteCode`), `glosowania/views.py` (cast), `glosowania/vote_buffer.py`, `glosowania/management/commands/vote.py`, `glosowania/templates/glosowania/szczegoly.html`
- `ankiety/models.py` (`SurveyVote` + constraint), `ankiety/views.py` (`_cast_vote`, `_compute_vote_results`), `ankiety/templates/ankiety/*`
- Testy: `obywatele/tests/test_poczekalnia.py` (liczniki neutralne), `glosowania/tests/test_views.py` (protokół, restarty bufora), `ankiety/tests/test_views.py`
- `docs/UI_STANDARDS.html` (ikona `fa-ban` dla głosu wstrzymanego)
