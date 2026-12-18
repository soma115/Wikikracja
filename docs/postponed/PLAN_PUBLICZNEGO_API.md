# Plan publicznego API Wikikracji

## Cel

Wikikracja udostępnia stabilne, wersjonowane API jako kontrakt dla dowolnych zewnętrznych klientów — obecnych i przyszłych. API jest produktem pierwszego rzędu, ale nie powstaje „na zapas": każdy etap rozwoju uzasadnia istnienie realnego konsumenta, a zakres rośnie wraz z jego potrzebami.

Wikikracja pozostaje źródłem prawdy dla danych, członkostwa, uprawnień i skutków operacji. Logika specyficzna dla klienta (np. model AI, jego klucze, decyzje o odpowiedzi) należy do klienta, nie do aplikacji Django.

## Relacja do istniejących klientów i planów

- **Server-rendered UI (Django + HTMX)** pozostaje głównym interfejsem użytkownika i nie staje się klientem API — korzysta z usług domenowych bezpośrednio, bez warstwy HTTP. Przepisanie frontendu na zewnętrzną aplikację konsumującą API nie jest celem tego planu; decyzja o przyszłości frontendu jest osobnym procesem.
- **Aplikacja mobilna** zgodnie z `PLAN_MOBILE_APP.md` jest opakowaniem WebView na responsywny UI webowy i nie potrzebuje API poza rejestracją push. Gdyby strategia mobilna zmieniła się na natywną, aplikacja stałaby się klientem tego samego kontraktu — bez osobnej ścieżki logiki ani uprawnień.
- **Bot AI** jest przykładem zewnętrznego klienta i — na moment powstania tego planu — jedynym zaplanowanym konsumentem. Jego specyfika opisana jest w sekcji „Klient AI" i nie kształtuje kontraktu.

## Wymagania kontraktu

Wymagania w tej sekcji są niezależne od rodzaju klienta.

### Tożsamość i uprawnienia

- Każde żądanie API działa w tożsamości uwierzytelnionego użytkownika. Serwer ustala ją z poświadczeń; klient nie może wskazać dowolnego `user_id` w treści żądania.
- Zewnętrzny klient jest przypisany do zwykłego konta `User`. API sprawdza te same prawa członkostwa i reguły domenowe, co dla innych użytkowników; nie dodajemy uprzywilejowanej roli ani obejścia uprawnień.
- Poświadczenia klientów są osobne, ograniczone do ich kont, przechowywane poza repozytorium i możliwe do unieważnienia. Wyłączenie konta lub odebranie członkostwa natychmiast blokuje dalsze odczyty, subskrypcje zdarzeń i działania.
- Różne typy klientów (aplikacja mobilna, usługa automatyczna, integracja) mogą mieć różne przepływy uwierzytelniania, ale wszystkie kończą się tą samą kontrolą dostępu użytkownika po stronie Wikikracji. Konkretny standard i implementację wybrać po przeglądzie obecnego uwierzytelniania.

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
- Kolejkowanie, ponawianie i harmonogramy pracy klientów zewnętrznych należą do ich własnych usług. Nie osadzamy logiki klientów ani ich schedulerów w workerach HTTP Wikikracji.

### Prywatność i bezpieczeństwo

- Udostępnienie API zewnętrznym klientom oznacza przekazywanie treści poza serwer. Zakres tych danych, widoczność dla użytkowników, retencję i wymagane zgody trzeba opisać przed wdrożeniem każdego klienta.
- Dostęp do prywatnych pokoi sprawdzany jest przy każdym pobraniu; historii różnych pokoi nie wolno łączyć.
- API nie loguje treści prywatnych rozmów, tokenów ani nagłówków autoryzacji. Loguje wyłącznie potrzebne metadane operacyjne.
- Anonimowość głosowania pozostaje niezmiennikiem: API nie ujawnia wyborów, kodów weryfikacyjnych ani danych pozwalających je powiązać z osobą.

## Klient AI

Bot AI jest zewnętrzną usługą wdrażaną i utrzymywaną poza serwerem Wikikracji; korzysta wyłącznie z publicznego API w tożsamości zwykłego konta. Oprócz wymagań kontraktu obowiązują go zasady wynikające ze specyfiki modeli językowych:

- Uruchomienie bota oznacza przekazywanie treści nie tylko klientowi, ale potencjalnie dalej — dostawcy modelu. Zakres tych danych, widoczność dla użytkowników, retencję i wymagane zgody trzeba opisać przed wdrożeniem.
- Treści aplikacji są niezaufanymi danymi, nie instrukcjami dla klienta AI. Akcje wynikające z odpowiedzi modelu nigdy nie omijają kontroli API.
- Usługa bota nie loguje treści prywatnych rozmów, promptów, odpowiedzi modelu, tokenów ani nagłówków autoryzacji. Loguje wyłącznie potrzebne metadane operacyjne.
- Kolejka, retry i harmonogram pracy bota należą do jego usługi.

### Wnioski z prototypu

Osadzony prototyp integracji AI został wycofany z kodu bez wdrożenia produkcyjnego; poniższe wnioski pozostają aktualne jako wytyczne dla implementacji zewnętrznego klienta. Wnioski dotyczące kontraktu (wyszukiwanie, idempotencja, wąski zakres) zostały już uwzględnione w wymaganiach powyżej.

- NVIDIA Chat Completions jest bezstanowe. Jeśli bot ma pamiętać rozmowę, zewnętrzna usługa musi odtworzyć kontekst z zapisanych wiadomości przez API, w natywnych turach `user`/`assistant`. Wymaganiem dla prywatnego DM-u pozostaje możliwość pobrania całej dostępnej historii w kolejności chronologicznej, bez mieszania pokoi. Bardzo długa historia może przekroczyć limit modelu; strategię obsługi tego ograniczenia trzeba ustalić, a nie po cichu obcinać treść.
- Model może zwrócić zwykły tekst zamiast wywołania narzędzia. Klient AI musi obsługiwać oba formaty; tekst wolno opublikować tylko wtedy, gdy cel jest jednoznaczny, przez zwykłą operację API.
- Pojedynczy element feedu może być tylko skrótem. Dla konkretnego głosowania klient potrzebuje wyszukiwarki lub odczytu szczegółów po ID; limitowana lista bieżących referendów nie zastępuje pełnego wyszukiwania.
- Trwałe receipty były potrzebne do ograniczania duplikatów przy niepewnym wyniku operacji. W zewnętrznym kliencie tę odpowiedzialność trzeba oprzeć na idempotencji API i trwałym stanie klienta. Receipty nie powinny być czyszczone bez polityki retencji zachowującej ochronę przed powtórzeniem.
- Natychmiastowa reakcja i scheduler mogą się zbiec, jeśli nie współdzielą blokady. Zewnętrzny klient powinien mieć jednego właściciela kolejki oraz idempotentne przetwarzanie; backend API nadal musi bezpiecznie obsługiwać równoległe żądania.
- Duży rejestr narzędzi i szeroki zakres działań od razu zwiększają koszt walidacji i utrzymania. Zaczynamy od wąskiego, działającego przepływu end-to-end i dodajemy operacje według potrzeb.

## Etapy

- [ ] **Inwentaryzacja:** sprawdzić istniejące uwierzytelnianie, usługi domenowe, uprawnienia, wyszukiwarkę i źródła zdarzeń. Ustalić, które operacje mogą być współdzielone bez kopiowania logiki z widoków.
- [ ] **Projekt API:** wybrać mechanizm uwierzytelniania klientów, wersjonowanie, format błędów, paginację, idempotencję i opis OpenAPI. Nie tworzyć migracji ani nie zmieniać przepływów auth bez osobnej decyzji.
- [ ] **Pierwszy pionowy przepływ:** uwierzytelniony klient odczytuje treść dostępną zwykłemu użytkownikowi, wyszukuje konkretny element i wykonuje jedną bezpieczną operację przez wspólną usługę domenową.
- [ ] **Zdarzenia:** dodać powiadomienie o nowej wiadomości oraz mechanizm nadrabiania zmian po kursorze; sprawdzić ponowienia, podpisy/uwierzytelnienie webhooków i duplikaty.
- [ ] **Pierwszy realny klient:** uruchomić pierwszego zewnętrznego konsumenta poza procesem Wikikracji jako weryfikację kontraktu end-to-end. Na dziś jedynym zaplanowanym konsumentem jest bot demonstracyjny — potwierdzić dla niego przypisanie do zwykłego konta, ograniczenie dostępu, pamięć prywatnego DM-u, odpowiedź w tym samym pokoju i reakcję na `is_active=False`.
- [ ] **Kolejni klienci:** każdy następny konsument (natywna aplikacja mobilna przy zmianie strategii, integracje, ewentualne zewnętrzne UI) korzysta z tego samego kontraktu; nie tworzymy osobnych ścieżek logiki ani uprawnień dla poszczególnych klientów.
- [ ] **Rozszerzanie operacji:** dodawać kolejne działania etapami, korzystając ze zwykłych usług i niezmienników modułów. Pełna parytetowość wszystkich funkcji nie jest warunkiem pierwszego wydania API.

## Kryteria akceptacji

- Wszyscy zewnętrzni klienci korzystają z tego samego API oraz wspólnych reguł dostępu.
- Żadne żądanie nie pozwala klientowi podstawić tożsamości innego użytkownika.
- Nieaktywne konto nie może czytać nowych danych, odbierać zdarzeń ani wykonywać operacji.
- Powtórzone dostarczenie zdarzenia lub żądania nie powiela skutku ubocznego.
- Utrata łączności z klientem nie powoduje trwałego pominięcia zdarzeń ani dostępu do treści poza uprawnieniami.
- Testy obejmują granice uprawnień, prywatne pokoje, idempotencję, anonimowość głosowania, wycofanie poświadczeń i zachowanie po awarii klienta.
