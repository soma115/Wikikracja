# Plan API Wikikracji i zewnętrznego bota

## Cel

Wikikracja udostępnia stabilne API dla różnych klientów: aplikacji webowej, przyszłych aplikacji Android/iOS i opcjonalnego bota AI. Bot działa jako osobna usługa, którą można wdrożyć i utrzymywać poza serwerem Wikikracji. API nie jest specjalnym interfejsem wyłącznie dla AI.

Wikikracja pozostaje źródłem prawdy dla danych, członkostwa, uprawnień i skutków operacji. Model AI, jego klucze oraz logika decydująca o odpowiedzi należą do zewnętrznego klienta, a nie do aplikacji Django.

## Wymagania docelowe

### Tożsamość i uprawnienia

- Każde żądanie API działa w tożsamości uwierzytelnionego użytkownika. Serwer ustala ją z poświadczeń; klient nie może wskazać dowolnego `user_id` w treści żądania.
- Zewnętrzny bot jest przypisany do zwykłego konta `User`. API sprawdza te same prawa członkostwa i reguły domenowe, co dla innych użytkowników; nie dodajemy uprzywilejowanej roli ani obejścia uprawnień.
- Poświadczenia usługi bota są osobne, ograniczone do jego konta, przechowywane poza repozytorium i możliwe do unieważnienia. Wyłączenie konta lub odebranie członkostwa natychmiast blokuje dalsze odczyty, subskrypcje zdarzeń i działania.
- Logowanie aplikacji mobilnej i uwierzytelnianie usługi bota mogą mieć różne przepływy, ale kończą się tą samą kontrolą dostępu użytkownika po stronie Wikikracji. Konkretny standard i implementację wybrać po przeglądzie obecnego uwierzytelniania.

### API i logika aplikacji

- API jest stabilnym, wersjonowanym kontraktem opisanym w OpenAPI; używa paginacji i jednolitego formatu błędów.
- Endpointy opisują operacje i zasoby aplikacji, a nie dowolny zapis pól modeli. Widoki webowe i API korzystają ze wspólnych usług domenowych oraz tych samych walidacji i uprawnień.
- Udostępniane odczyty respektują istniejące zasady widoczności. Działania mają jawne wejścia, ponowną walidację po stronie serwera i wynik, z którego klient może bezpiecznie wywnioskować, czy operacja się powiodła.
- API ma wspierać wyszukiwanie oraz bezpośredni odczyt szczegółów po identyfikatorze. Feed aktywności jest przyrostowym strumieniem zmian, a nie pełnym indeksem wszystkich istniejących treści.
- Zakres wdrażamy etapami. API nie musi od razu udostępniać każdej funkcji Wikikracji; każda udostępniona operacja musi jednak zachowywać zwykłe reguły użytkownika.

### Zdarzenia i odporność

- Nowe wiadomości i inne istotne zmiany docierają do klientów bez ciągłego odpytywania. Preferowany mechanizm do wyboru po analizie wdrożenia to webhooki lub równoważna subskrypcja zdarzeń.
- Dostarczenie zdarzeń jest ponawialne i identyfikowalne. Webhook powinien przekazywać minimalne dane oraz identyfikator zdarzenia; klient pobiera pełną treść przez API zgodnie ze swoimi uprawnieniami.
- API zapewnia kursor lub równoważny mechanizm nadrabiania zdarzeń po niedostępności klienta. Sama obecność WebSocket/push nie jest trwałym potwierdzeniem dostarczenia.
- Operacje mogące mieć skutek uboczny obsługują idempotencję albo zwracają stan pozwalający rozstrzygnąć niepewny wynik. Ponowienie żądania nie może przypadkowo powtórzyć głosu, wiadomości ani innego skutku.
- Kolejka, retry i harmonogram pracy zewnętrznego bota należą do jego usługi. Nie osadzamy procesu AI ani jego schedulera w każdym workerze HTTP Wikikracji.

### Prywatność i bezpieczeństwo

- Uruchomienie bota poza Wikikracją oznacza przekazywanie mu treści przez API, a następnie potencjalnie dostawcy modelu. Zakres tych danych, widoczność dla użytkowników, retencję i wymagane zgody trzeba opisać przed wdrożeniem.
- Dostęp do prywatnych pokoi sprawdzany jest przy każdym pobraniu; historii różnych pokoi nie wolno łączyć.
- Treści aplikacji są niezaufanymi danymi, nie instrukcjami dla klienta AI. Akcje wynikające z odpowiedzi modelu nigdy nie omijają kontroli API.
- API i usługa bota nie logują treści prywatnych rozmów, promptów, odpowiedzi modelu, tokenów ani nagłówków autoryzacji. Logują wyłącznie potrzebne metadane operacyjne.
- Anonimowość głosowania pozostaje niezmiennikiem: API nie ujawnia wyborów, kodów weryfikacyjnych ani danych pozwalających je powiązać z osobą.

## Wnioski z prototypu

- NVIDIA Chat Completions jest bezstanowe. Jeśli bot ma pamiętać rozmowę, zewnętrzna usługa musi odtworzyć kontekst z zapisanych wiadomości przez API, w natywnych turach `user`/`assistant`. Wymaganiem dla prywatnego DM-u pozostaje możliwość pobrania całej dostępnej historii w kolejności chronologicznej, bez mieszania pokoi. Bardzo długa historia może przekroczyć limit modelu; strategię obsługi tego ograniczenia trzeba ustalić, a nie po cichu obcinać treść.
- Model może zwrócić zwykły tekst zamiast wywołania narzędzia. Klient AI musi obsługiwać oba formaty; tekst wolno opublikować tylko wtedy, gdy cel jest jednoznaczny, przez zwykłą operację API.
- Pojedynczy element feedu może być tylko skrótem. Dla konkretnego głosowania klient potrzebuje wyszukiwarki lub odczytu szczegółów po ID; limitowana lista bieżących referendów nie zastępuje pełnego wyszukiwania.
- Trwałe receipty były potrzebne do ograniczania duplikatów przy niepewnym wyniku operacji. Przy przeniesieniu klienta na zewnątrz tę odpowiedzialność trzeba oprzeć na idempotencji API i trwałym stanie klienta. Receipty nie powinny być czyszczone bez polityki retencji zachowującej ochronę przed powtórzeniem.
- Natychmiastowa reakcja i scheduler mogą się zbiec, jeśli nie współdzielą blokady. Zewnętrzny klient powinien mieć jednego właściciela kolejki oraz idempotentne przetwarzanie; backend API nadal musi bezpiecznie obsługiwać równoległe żądania.
- Duży rejestr narzędzi i szeroki zakres działań od razu zwiększają koszt walidacji i utrzymania. Zaczynamy od wąskiego, działającego przepływu end-to-end i dodajemy operacje według potrzeb.

## Etapy

- [ ] **Inwentaryzacja:** sprawdzić istniejące uwierzytelnianie, usługi domenowe, uprawnienia, wyszukiwarkę i źródła zdarzeń. Ustalić, które operacje mogą być współdzielone bez kopiowania logiki z widoków.
- [ ] **Projekt API:** wybrać mechanizm uwierzytelniania klienta mobilnego i zewnętrznego bota, wersjonowanie, format błędów, paginację, idempotencję i opis OpenAPI. Nie tworzyć migracji ani nie zmieniać przepływów auth bez osobnej decyzji.
- [ ] **Pierwszy pionowy przepływ:** uwierzytelniony klient odczytuje treść dostępną zwykłemu użytkownikowi, wyszukuje konkretny element i wykonuje jedną bezpieczną operację przez wspólną usługę domenową.
- [ ] **Zdarzenia:** dodać powiadomienie o nowej wiadomości oraz mechanizm nadrabiania zmian po kursorze; sprawdzić ponowienia, podpisy/uwierzytelnienie webhooków i duplikaty.
- [ ] **Zewnętrzny bot demonstracyjny:** uruchomić go poza procesem Wikikracji. Potwierdzić przypisanie do zwykłego konta, ograniczenie dostępu, pamięć prywatnego DM-u, odpowiedź w tym samym pokoju i reakcję na `is_active=False`.
- [ ] **Klienci mobilni:** wykorzystać ten sam kontrakt API; nie tworzyć osobnej ścieżki logiki ani uprawnień dla Androida/iOS.
- [ ] **Rozszerzanie operacji:** dodawać kolejne działania etapami, korzystając ze zwykłych usług i niezmienników modułów. Pełna parytetowość wszystkich funkcji nie jest warunkiem pierwszego wydania API.
- [ ] **Przeniesienie i wycofanie prototypu:** dopiero po spełnieniu kryteriów API i pracy zewnętrznego klienta zdecydować o usunięciu osadzonej integracji AI. Obecne zmiany są prototypem; ten plan nie oznacza ich wdrożenia na produkcję.

## Kryteria akceptacji

- Zewnętrzny bot i przyszły klient mobilny korzystają z tego samego API oraz wspólnych reguł dostępu.
- Żadne żądanie nie pozwala klientowi podstawić tożsamości innego użytkownika.
- Nieaktywne konto nie może czytać nowych danych, odbierać zdarzeń ani wykonywać operacji.
- Powtórzone dostarczenie zdarzenia lub żądania nie powiela skutku ubocznego.
- Utrata łączności z klientem nie powoduje trwałego pominięcia zdarzeń ani dostępu do treści poza uprawnieniami.
- Testy obejmują granice uprawnień, prywatne pokoje, idempotencję, anonimowość głosowania, wycofanie poświadczeń i zachowanie po awarii klienta.
