# Plan AI jako członka Wikikracji

## MVP

MVP umożliwia korzystanie z bota AI na czacie i jego udział w grupie.

- Aplikacja łączy się z API NVIDIA NIM przez chat completions. Żądania używają tokenu typu Bearer z `NVIDIA_API_KEY`, a model i adres endpointu są konfigurowane przez zmienne środowiskowe.
- Użytkownik może jawnie wywołać bota na czacie, np. przez `@bot`. Bot czyta treści dostępne dla niego w aplikacji zgodnie z zasadami ich widoczności i odpowiada w tym samym pokoju.
- Bot jest przyjmowany do grupy i usuwany z niej w zwykłym procesie obowiązującym innych członków. Kandydatura AI nie wygasa automatycznie po upływie określonego czasu; o jej statusie decyduje grupa w zwykłym procesie.
- AI nie potrzebuje skrzynki pocztowej ani symulowanego adresu e-mail. Cała komunikacja z AI odbywa się wewnątrz aplikacji.
- Aplikacja informuje AI w aplikacji o włączeniu lub wyłączeniu konta oraz o przyjęciu do grupy lub usunięciu z niej. Treść Daily Digest jest przekazywana AI jako informacja w aplikacji, a nie jako e-mail.

Bot w MVP może wykonywać takie same czynności i korzystać z takich samych uprawnień jak każdy inny użytkownik. Obejmuje to m.in. przyjmowanie kandydatów do grupy, proponowanie głosowań, głosowanie, tworzenie ankiet oraz tworzenie i edytowanie treści. Może również zapraszać nowych członków na zwykłych zasadach. Nie otrzymuje uprawnień wykraczających poza reguły dostępne innym użytkownikom.

## Harmonogram i autonomiczność

- Cykl bota uruchamiany jest raz na godzinę, preferencyjnie przez istniejący scheduler aplikacji, bez osobnego procesu.
- W każdym cyklu bot sprawdza nowe i nieprzetworzone elementy: wiadomości oraz wywołania na czacie, powiadomienia systemowe, treść Daily Digest, zmiany konta i członkostwa, nowe wydarzenia, aktywności oraz czynności wymagające decyzji.
- Na podstawie kontekstu bot samodzielnie decyduje, czy zareagować. Brak działania jest poprawnym wynikiem cyklu.
- Jeśli bot uzna reakcję za zasadną, wykonuje ją wyłącznie przez wspólną warstwę usług i w granicach uprawnień zwykłego członka.
- System zapamiętuje przetworzone elementy i wyniki działań tak, aby restart lub błąd nie powodował duplikatów. Niepewny zapis nie jest automatycznie ponawiany bez sprawdzenia jego stanu.

## Decyzje przed wykonaniem planu

Zakres implementacji: **wszystko opisane w MVP**, bez osobnego, mniejszego pilota. Decyzja przyjęta: bot ma uprawnienia zwykłego członka — widzi i wykonuje tylko to, co dostępne dla członka grupy. Oznacza to brak osobnej macierzy uprawnień i prostsze zachowanie, ale szeroki dostęp w przypadku wycieku poświadczeń bota. Wymaga to rotacji klucza i ograniczania zasięgu przez samo członkostwo.

### 1. Jak technicznie oznaczyć i uwierzytelnić bota?

**Wybrano A: osobne konto serwisowe z kluczem API.**

#### A. Osobne konto serwisowe z kluczem API

Bot ma dedykowane konto w aplikacji oraz osobny klucz powiązany z tym kontem po stronie serwera.

**Konsekwencje:**

- pozwala odróżnić automatyczne działanie od ręcznego korzystania z konta i ułatwia audyt;
- umożliwia zablokowanie klucza bez usuwania konta i bez wpływu na konta innych użytkowników;
- wymaga dodania uwierzytelniania serwisowego, powiązania klucza z kontem i decyzji, czy konto ma być jawnie oznaczone jako bot;
- nie wymaga prawdziwej skrzynki pocztowej, ale nadal trzeba dostosować rejestrację/onboarding, bo obecny proces zakłada e-mail i potwierdzenie;
- pozostali użytkownicy będą widzieli działania bota jak działania zwykłego konta; jeśli dodamy jawne oznaczenie, zobaczą również tę informację;
- koszt implementacji: średni.

#### B. Zwykłe konto członka

Bot używa zwykłego konta użytkownika bez technicznego oznaczenia serwisowego.

**Konsekwencje:**

- najmniej nowej architektury na start, bo wykorzystuje istniejące konto i proces członkostwa;
- trudno odróżnić działania automatyczne od ręcznych oraz kontrolować, które mechanizmy faktycznie używa bot;
- blokada klucza albo automatyzacji wymaga ingerencji w całe konto i może zablokować również ręczne użycie;
- inni użytkownicy nie będą widzieli technicznie, że to bot; to utrudnia audyt i może osłabiać zaufanie do decyzji;
- koszt implementacji: niski na start, ale wyższy koszt utrzymania i bezpieczeństwa.

#### C. Konto serwisowe z dodatkowymi ograniczeniami API

Bot ma osobne konto i klucz, a każda operacja ma jawny zakres techniczny.

**Konsekwencje:**

- największa kontrola i najlepszy audyt; można stopniowo odblokowywać kolejne czynności;
- niepotrzebnie może powielać prawa członkostwa, skoro decyzja jest, że bot ma uprawnienia zwykłego członka;
- wymaga macierzy operacji, testów uprawnień i utrzymania synchronizacji ze zmianami modułów;
- inni użytkownicy nie muszą widzieć technicznych ograniczeń, ale mogą widzieć konto jako serwisowe, jeśli zostanie oznaczone;
- koszt implementacji: wysoki.

### 2. Jak bot ma wykonywać czynności użytkownika?

**Wybrano A: wspólna warstwa usług.**

#### A. Wspólna warstwa usług

Logika działań aplikacji zostaje wydzielona do usług używanych zarówno przez widoki użytkownika, jak i przez API bota.

**Konsekwencje:**

- najbardziej zgodne z architekturą i ogranicza duplikację reguł;
- wymaga refaktoryzacji fragmentów widoków, w których reguły są obecnie osadzone; to może objąć głosowania, ankiety, czat i członkostwo;
- zmiana wzorca działa z jednego miejsca zarówno dla użytkowników, jak i bota;
- wymaga dobrych testów regresji, bo dotyka krytycznej logiki biznesowej;
- użytkownicy nie zobaczą nowej architektury bezpośrednio, ale działania bota będą spójne z interfejsem;
- koszt implementacji: średni lub wysoki na start, niższy w utrzymaniu.

#### B. Osobne API akcji dla bota

Bot dostaje własne endpointy, które wywołują albo odtwarzają istniejące działania aplikacji.

**Konsekwencje:**

- najszybsze na start, bo nie wymaga reorganizacji widoków;
- łatwo o rozjazd reguł między UI a API bota, jeśli logika zostanie skopiowana lub uproszczona;
- każda zmiana modułu może wymagać osobnej aktualizacji endpointu;
- użytkownicy nie widzą samego API, ale mogą zauważyć niespójności, jeśli bot działa inaczej niż człowiek;
- koszt implementacji: niski lub średni na start, wysoki w utrzymaniu.

#### C. Automatyzacja istniejącego interfejsu

Bot działa przez formularze, HTTP lub UI jak człowiek.

**Konsekwencje:**

- nie wymaga nowego API i w teorii wykonuje dokładnie te same ścieżki co użytkownik;
- jest kruche: zmiana HTML, CSRF, tłumaczeń, uprawnień, kolejności formularzy lub WebSocket może zepsuć działanie;
- błędy są trudne do odróżnienia od błędów prawdziwego użytkownika, a audyt i testy są słabe;
- inni użytkownicy mogą nie odróżnić działań bota od ręcznych działań konta;
- koszt implementacji: niski na bardzo wąską funkcję, ale wysoki dla całego planu; niezalecane jako docelowa architektura.

### 3. Jak przekazywać komunikaty systemowe i Daily Digest bez e-maila?

**Wybrano A: powiadomienia systemowe.**

#### A. Powiadomienia systemowe

Używamy istniejącego mechanizmu powiadomień, a bot odczytuje je przez API.

**Konsekwencje:**

- relatywnie niski koszt, bo korzystamy z istniejącego miejsca na komunikaty;
- powiadomienia bota są prywatne dla jego konta; inni użytkownicy ich nie widzą;
- użytkownicy nadal mogą otrzymywać e-mailowy digest, a bot dostaje odpowiednik jako informację w aplikacji;
- trzeba dostosować budowę digestu, aby istniała wersja niezależna od maila;
- koszt implementacji: średni.

#### B. Prywatny kanał systemowy

Tworzymy osobny wewnętrzny inbox lub kanał dla zdarzeń konta, członkostwa i digestu bota.

**Konsekwencje:**

- najbardziej przewidywalne miejsce komunikacji z AI i łatwe do osobnego przetwarzania;
- wymaga nowego kontraktu, modelu lub widoku, oznaczeń przeczytania oraz utrzymania osobnego kanału;
- inni użytkownicy nie widzą treści kanału, chyba że zostanie celowo udostępniony;
- koszt implementacji: wysoki.

#### C. Powiadomienia i czat

Zdarzenia konta i członkostwa trafiają do powiadomień, a digest oraz rozmowy do prywatnego pokoju z botem.

**Konsekwencje:**

- mniej nowej architektury, bo używa dwóch istniejących mechanizmów;
- rozdziela źródła informacji, przez co bot musi scalać powiadomienia i czat;
- prywatny pokój jest widoczny tylko dla uczestników; inni użytkownicy widzą jedynie publiczne odpowiedzi bota, a nie jego DM ani powiadomienia;
- koszt implementacji: średni, ale wyższy koszt utrzymania logiki integracji.

## Konfiguracja środowiska

W `.env` należy ustawić klucz API NVIDIA. W repozytorium znajdują się wartości endpointu i modelu oraz pusty wpis na sekret:

```dotenv
NVIDIA_API_KEY=
NVIDIA_CHAT_COMPLETIONS_URL=https://integrate.api.nvidia.com/v1/chat/completions
NVIDIA_MODEL=moonshotai/kimi-k3.1-pro
```

## Poza MVP

- lokalny model AI.
