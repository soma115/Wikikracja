# Udokumentowane wyjątki i założenia bezpieczeństwa

Ten dokument opisuje świadomie zaakceptowane zachowania, które mogą wyglądać na zbyt liberalne podczas audytu. Nie znosi obowiązku ochrony kont, sekretów, sesji ani granic sieciowych. Zmiany wymienione niżej należy traktować jako decyzje produktowe, a nie jako ogólną zgodę na pomijanie walidacji.

## Zaufani członkowie i edycja dokumentów

Członkowie działają w modelu wzajemnego zaufania i współdecydowania; aplikacja nie ma wbudowanej hierarchii administratorów/redaktorów. Zalogowani członkowie mogą wspólnie edytować oraz archiwizować dokumenty, w tym dokumenty utworzone przez innych członków. To zachowanie jest celowe i pozostaje bez zmian.

Treści dokumentów korzystają z HTML i stylów tworzonych w TinyMCE. Nadmierne ograniczenie dozwolonych tagów i atrybutów powoduje utratę formatowania i nieprawidłowe wyświetlanie dokumentów. Obecna szeroka obsługa HTML jest świadomym kompromisem opartym na założeniu, że zalogowani członkowie są zaufani. Nie należy zawężać jej ani odbierać członkom wspólnej edycji bez decyzji produktowej i migracji/naprawy istniejących treści.

Sanitizer zachowuje również elementy aktywne, takie jak `iframe`, `form` i `meta refresh`, jeśli są częścią treści. W tym modelu zaufania członkowie mogą więc osadzać zewnętrzną zawartość lub przekierowywać odwiedzających publiczne dokumenty. Jest to zaakceptowany skutek wspólnej edycji, a nie gwarancja bezpiecznego renderowania niezaufanego HTML.

Stopka systemowa jest wspólną treścią edytowaną w tym samym modelu i renderowaną jako surowy HTML. Członek może umieścić w niej również skrypt wykonywany na stronach serwisu. To świadomie zaakceptowane ryzyko modelu zaufania członków; zmiana wymaga decyzji produktowej i zachowania dotychczasowego formatowania.

To założenie dotyczy wyłącznie członków dopuszczonych do aplikacji. Nie stanowi podstawy do logowania haseł, przyjmowania nieuwierzytelnionych żądań federacyjnych ani omijania walidacji przekierowań, sesji czy formularzy.

## Zakres edycji pozostałych zasobów

Domyślnie wspólne zasoby grupy (wydarzenia, ankiety, aktywa, kategorie i partnerzy) mogą edytować zalogowani członkowie; te modele nie mają wspólnej blokady właściciela. Jawne wyjątki są domenowe:

- transakcję edytuje wyłącznie jej autor;
- propozycję głosowania, w tym propozycję parametrów, edytuje jej autor tylko w statusie propozycji;
- argument edytuje jego autor, dopóki głosowanie się nie zakończyło;
- `TaskEditView` edytuje wyłącznie aktywne zadanie, w którym bieżący użytkownik jest wskazany przez `assigned_to`;
- `candidate_edit` pozostaje dostępne każdemu zalogowanemu członkowi jako część onboardingu.
- Oferty i potrzeby są rekordami `resources.Entity`. Widoczność aktywnych, zamkniętych i wspólnotowych wpisów pozostaje ograniczona przez reguły katalogu; edycję, zamykanie, przywracanie i usuwanie może wykonać autor, przypisany członek albo aktywny członek w przypadku zasobu wspólnotowego. Stare URL-e nadal rozwiązuje `LegacyEntityReference`.

## Wspólny model zasobów i prywatność

`resources.Entity` jest jedynym modelem runtime dla jednostek finansowych (`financial_asset`) i ofert/potrzeb (`resource`). Stare modele `bookkeeping.Asset`, `PhysicalAsset` i `ResourceListing` zostały usunięte po preflightach migracji `bookkeeping.0040`/`0041`; encje `physical_asset` zostały następnie trwale usunięte w migracji `resources.0008`. `LegacyEntityReference` zachowuje stare identyfikatory URL-i dla nadal istniejących typów; `source_profile_id` jest historycznym snapshotem używanym wyłącznie przy rollbacku, nie bieżącym przypisaniem.

Autor encji i jej bieżące przypisanie są odrębne. Nieznanego autora ani właściciela danych historycznych nie uzupełniamy domysłem. Katalog ofert i potrzeb nie pokazuje autora ani telefonu. Gdy zasób ma własny adres, katalog pokazuje go w całości; bez własnego adresu pozostaje lokalizacja przypisanego członka.

Mapa społeczności (`/obywatele/mapa/`) pokazuje aktywnych obywateli z lokalizacją, partnerów z lokalizacją oraz aktywne oferty i potrzeby z własnym krajem i miastem, jeśli są wspólnotowe lub przypisane do aktywnego członka. Jednostki finansowe, wpisy zamknięte i zasoby bez własnej lokalizacji nie są markerami. Zasoby używają wyłącznie własnej lokalizacji — nie stosujemy adresu właściciela jako fallbacku — a ich ulica i numer mogą być użyte do geokodowania oraz pokazane zalogowanym, aktywnym obywatelom. Goście otrzymują wyłącznie unikalne współrzędne — bez typów, nazw, adresów, liczników, identyfikatorów, linków ani interakcji. Zalogowani, aktywni obywatele widzą kwalifikujące się typy, nazwy, dozwolone adresy i linki, ale nie transakcje, kwoty ani dane kontaktowe.

Kraj i miasto wyznaczają lokalizację orientacyjną; brak któregoś z nich wyklucza punkt. Dokładny punkt adresowy jest używany tylko po potwierdzeniu dopasowania ulicy i numeru domu przez geokoder. Jeżeli numer nie zostanie potwierdzony, ale geokoder potwierdzi samą ulicę w tym mieście, mapa używa orientacyjnego punktu ulicy; dopiero brak takiego dopasowania degraduje lokalizację do miasta. Numer mieszkania nie wpływa na współrzędne i nie jest wysyłany do geokodera. Kraju nie wywodzimy z nazwy miasta ani numeru telefonu. Szczegółowy adres profilu można wykorzystać i pokazać na mapie wyłącznie w widoku zalogowanym, zgodnie z jej regułami dostępu; katalog zasobów nie traktuje go jako zasięgu oferty.

Nie wprowadzamy w tym zakresie uogólnionej własności ani mechanizmu przejmowania treści. Temat pozostaje odłożony w [`PLAN_PRZEJMOWANIE_WŁASNOŚCI_TREŚCI.md`](ongoing/PLAN_PRZEJMOWANIE_WŁASNOŚCI_TREŚCI.md).

`PostCategoryEditAPI` i `TaskCategoryEditAPI` wymagają zalogowania, ale nie stosują ograniczeń właściciela ani roli. Ustawienia grupy i quick linki również wymagają logowania.

Przekierowanie z parametru `next` musi być walidowane przez `url_has_allowed_host_and_scheme`; nie przekierowuj bezpośrednio na wartość z żądania. URL quick linku może być ścieżką względną (bez `//`) albo bezwzględnym `http`/`https`.

## Kody weryfikacyjne głosów

Kod weryfikacyjny głosu ma pięć losowanych znaków i nie jest wymuszony jako unikalny w ramach referendum. Kolizja może sprawić, że ten sam kod będzie przypisany do więcej niż jednego wyniku i utrudni indywidualną weryfikację. To zaakceptowany kompromis dla obecnego formatu kodu; nie traktować samej możliwości kolizji jako regresji bez zmiany wymagania produktowego.

## Publiczna skrzynka kontaktowa

Publiczna skrzynka kontaktowa może przyjmować wiadomości od osób niezalogowanych również wtedy, gdy `group_is_public` jest wyłączone. Ustawienie to nie ma wyłączać kanału kontaktowego; wiadomość gościa jest przeznaczona do kontaktu z grupą, a nie do uzyskania członkostwa lub przeglądania jej zawartości. Link kontaktowy i endpoint gościnny pozostają dostępne. Ochrona przed spamem i nadużyciami powinna być oceniana osobno, bez zmiany tej funkcji.

## Zmiany wymagające ponownego przeglądu

- Jeśli zmieni się model zaufania, pojawi się rejestracja otwarta bez akceptacji społeczności albo treści będą importowane od niezaufanych nadawców, należy ponownie ocenić sanitizację HTML i uprawnienia dokumentów.
- Jeśli dokumenty zaczną zawierać treści federowane od niezależnych instancji, założenie zaufania członków lokalnych nie może być automatycznie rozszerzone na treści zdalne.
- Każda nowa kategoria HTML/atrybutów powinna zachować bezpieczne zachowanie przeglądarki i zostać sprawdzona pod kątem aktywnej zawartości; zachowanie formatowania nie oznacza akceptacji skryptów wykonywalnych.
