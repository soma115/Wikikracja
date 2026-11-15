# Płatności cykliczne

## Cel i zakres

Funkcja płatności cyklicznych w `bookkeeping` automatyzuje tworzenie okresowych zobowiązań i planowanych zapisów księgowych. Nie pobiera pieniędzy z konta, nie wykonuje przelewów ani nie integruje się z operatorem płatności. Faktyczne otrzymanie lub wykonanie płatności musi zostać potwierdzone przez użytkownika w aplikacji.

## Pojęcia i model danych

- **Plan płatności (`PaymentPlan`)** przechowuje regułę: nazwę, kierunek (wpływ lub wydatek), kwotę, walutę/zasób finansowy, kategorię, kontrahenta, płatników, opcjonalnego skarbnika, częstotliwość i termin pierwszej płatności. Może być aktywny lub zakończony.
- **Termin płatności (`PaymentDue`)** to pojedyncze zobowiązanie wynikające z planu, z datą, kwotą, płatnikiem i — w odpowiednich planach — skarbnikiem.
- **Transakcja (`Transaction`)** powiązana z terminem powstaje najpierw ze statusem `planned`. Po potwierdzeniu płatności staje się `posted` i jest zwykłym zapisem księgowym. Jej szczegóły pokazują skarbnika zapisanego na terminie, a jeśli go tam nie ma — skarbnika planu.
- **Dostarczenie przypomnienia (`PaymentReminderDelivery`)** zapisuje stan wysyłki powiadomienia push dla terminu i odbiorcy, aby ponowne uruchomienie zadania nie wysłało drugi raz już dostarczonego przypomnienia.

## Tworzenie planu i płatników

Plan tworzy się w widoku płatności cyklicznych. Przy jego zapisie aplikacja ustawia pierwszy termin jako następny do wygenerowania i od razu uruchamia generowanie okresów.

Dostępne częstotliwości to jednorazowa, miesięczna i roczna. Dla planu wpływów wybiera się członków i/lub partnerów — każdemu płatnikowi powstaje osobny termin i osobna planowana transakcja. Dla planu wydatków tworzony jest jeden wspólny termin, a plan wymaga wskazania skarbnika.

W planie wpływów skarbnik jest opcjonalną informacją przypisaną do planu. Nie jest kopiowany do terminów i nie zmienia adresatów przypomnień.

Formularz wymaga co najmniej jednego płatnika dla wpływu. Na poziomie serwisu, jeśli plan wpływu nie ma jawnie wskazanych płatników, przy generowaniu uwzględniani są wszyscy aktywni członkowie. Nieaktywni członkowie nie otrzymują nowych terminów.

## Gdzie wyświetla się skarbnik

- Szczegóły planu pokazują skarbnika zapisanego na planie.
- Szczegóły terminu pokazują skarbnika terminu, jeśli termin nie ma przypisanego płatnika będącego członkiem, partnerem ani zanonimizowanego płatnika.
- Szczegóły transakcji powiązanej z terminem pokazują skarbnika terminu; jeśli nie został zapisany na terminie, pokazywany jest skarbnik planu.
- W planach wpływów skarbnik jest wyłącznie informacją planu. Nie pojawia się jako skarbnik terminu, więc nie jest dodatkowym odbiorcą przypomnień. W planach wydatków skarbnik jest kopiowany do terminu.

## Generowanie okresów

`ensure_next_payment_periods()` wykonuje generowanie wewnątrz transakcji bazodanowej i blokuje plan na czas operacji. Dla każdego okresu:

1. Tworzy termin lub pobiera już istniejący dla danego planu, daty i płatnika.
2. Tworzy dla niego transakcję `planned`, jeśli nie ma jeszcze transakcji i termin nie jest opłacony ani anulowany.
3. Aktualizuje datę ostatniego wygenerowanego okresu i wyznacza następny termin.

Unikalne ograniczenia w bazie zapobiegają utworzeniu dwóch terminów dla tego samego planu, okresu i płatnika. Przy miesięcznym i rocznym powtarzaniu zachowywany jest dzień z daty pierwszej płatności; jeśli miesiąc jest krótszy, termin przypada na jego ostatni dzień (np. 31 stycznia → 28/29 lutego).

Generowanie nadrabia zaległe okresy, a następnie tworzy również najbliższy przyszły termin. Plan jednorazowy po utworzeniu terminu zostaje dezaktywowany i nie ma kolejnej daty.

## Przypomnienia i zadania cykliczne

Zadanie `process_payment_reminders` najpierw generuje okresy dla planów, a następnie obsługuje nieanulowane i nieopłacone terminy, których data przypada dziś lub wcześniej.

- Przypomnienie push trafia do aktywnego członka wskazanego na terminie jako płatnik. Jeśli termin nie ma członka-płatnika, odbiorcą jest aktywny skarbnik zapisany bezpośrednio na terminie; gdy nie ma takiego odbiorcy, push nie jest wysyłany.
- Nieudana wysyłka pozostaje do ponowienia. Wysłane lub pominięte dostarczenie nie jest ponawiane.
- Dzienny digest e-mail również zawiera zaległe i bieżące nieopłacone terminy przypisane do odbiorcy jako członka-płatnika lub skarbnika terminu; jego zadanie jest uruchamiane osobno.

APScheduler uruchamia `process_payment_reminders` codziennie o 08:15, a digest e-mail o 08:30, w strefie czasowej aplikacji. Scheduler startuje tylko przy `SCHEDULER_ENABLED=true` i w dozwolonym procesie aplikacji; mechanizm blokady plikowej ogranicza uruchomienie zadania w wielu workerach jednocześnie.

## Potwierdzenie, anulowanie i zmiana planu

- Potwierdzenie terminu tworzy albo aktualizuje powiązaną transakcję jako `posted`. Kierunek transakcji musi być zgodny z kierunkiem terminu. Zapis jest emitowany do dalszych odbiorców sygnału `transaction_created`.
- Anulować można wyłącznie nieopłacony termin. Powiązana planowana transakcja jest usuwana, a termin otrzymuje znacznik anulowania.
- Usunięcie opublikowanej transakcji z poziomu widoku transakcji odtwarza dla terminu transakcję `planned`.
- Przy edycji planu kierunek, częstotliwość i data pierwszej płatności są zablokowane. Zmiana danych planu aktualizuje najbliższy przyszły, nieopłacony termin i planowaną transakcję; nie zmienia zapisanych transakcji opublikowanych.
- Zakończenie planu dezaktywuje go i usuwa następną datę generowania, ale pozostawia już utworzone terminy.
- Usunięcie planu usuwa jego terminy i transakcje planowane. Opublikowane transakcje są zachowywane po odłączeniu ich od terminu.

## Główne miejsca w kodzie

- Modele i ograniczenia: `bookkeeping/models.py` (`PaymentPlan`, `PaymentDue`, `PaymentReminderDelivery`, `Transaction`).
- Generowanie, potwierdzanie, anulowanie i przypomnienia: `bookkeeping/services.py`.
- Formularz planu: `bookkeeping/forms.py` (`PaymentPlanForm`).
- Widoki i akcje planu/terminu: `bookkeeping/views.py`.
- Zadanie zarządzające: `bookkeeping/management/commands/process_payment_reminders.py`.
- Rejestracja zadań APScheduler: `zzz/scheduler.py`.
- Przypomnienia e-mail w digestach: `home/management/commands/send_email_digest.py`.
