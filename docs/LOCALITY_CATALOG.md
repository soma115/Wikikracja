# Katalog miejscowości

## Źródło danych i licencja

Katalog miejscowości pochodzi z **GeoNames** (https://www.geonames.org), udostępnianego na licencji **Creative Commons Attribution 4.0 (CC-BY 4.0)**. Licencja zezwala na lokalne przechowywanie, przetwarzanie i rozpowszechnianie danych pod warunkiem podania atrybucji. Atrybucja „© GeoNames.org" jest wyświetlana w rozwijanej liście podpowiedzi pickera miejscowości.

Używane pliki danych (https://download.geonames.org/export/dump/):

- `cities500.zip` — baza ~200 tys. miejscowości zamieszkanych o populacji > 500 lub siedzib administracyjnych, wszystkie kraje;
- `<CC>.zip` (np. `PL.zip`) — pełny zrzut miejscowości danego kraju, włącznie z małymi wsiami; importowany dla krajów, dla których potrzebujemy pełnego pokrycia;
- `alternatenames/<CC>.txt` — warianty nazw z oznaczeniem nazwy preferowanej w języku kraju (endonimy, np. „Warszawa" zamiast międzynarodowego „Warsaw");
- `admin1CodesASCII.txt`, `admin2Codes.txt` — nazwy regionów i powiatów do rozróżniania powtarzających się nazw;
- `countryInfo.txt` — języki dominujące w krajach (wybór endonimu).

Pliki nie są przechowywane w repozytorium (`data/geonames/` jest ignorowane przez git) — każde środowisko pobiera je lub aktualizuje niezależnie.

## Dlaczego katalog lokalny

Rekordy (profile, partnerzy, zasoby) wskazują miejscowość kluczem obcym do lokalnej tabeli `Locality`, nigdy zapytaniem do zewnętrznego API. Zapewnia to integralność i stabilność kluczy, autorytatywną walidację serwerową, działanie offline, prywatność (żadne naciśnięcia klawiszy nie wyciekają do zewnętrznego dostawcy) oraz czas odpowiedzi ~1 ms zamiast 100–500 ms na klawisz. Nominatim pozostaje w użyciu wyłącznie do współrzędnych na mapie — katalog nie służy do geokodowania.

## Model danych

- `Locality` — miejscowość: `geonameid` (stabilny identyfikator GeoNames), `country` (FK), `name` (nazwa kanoniczna/endonim), `search_key` (znormalizowana nazwa), `feature_code` (PPL, PPLA, PPLC…), `population`, kody i nazwy admin1/admin2, `is_active`.
- `LocalityName` — znormalizowane klucze wariantów nazw (w tym nazwa ASCII i warianty językowe, np. „Londyn") do wyszukiwania i dopasowania migracji.

Normalizacja kluczy: casefold + transliteracja liter bez dekompozycji NFKD (ł→l, ø→o, æ→ae…) + NFKD i usunięcie znaków łączonych + zwinięcie białych znaków. Dzięki temu „Lodz", „łódź" i „ŁÓDŹ" trafiają w ten sam rekord.

## Pierwszy import

```bash
python manage.py import_localities --download              # pobiera pliki i importuje
python manage.py import_localities                         # import z już pobranych plików
python manage.py import_localities --country PL            # pełne pokrycie dodatkowego kraju
```

Import trwa ~30 s i tworzy ~270 tys. rekordów (SQLite). Domyślnie importowana jest baza `cities500` dla wszystkich krajów oraz pełny zrzut `PL`. Pełne zrzuty kolejnych krajów dodaje się opcją `--country CC` — importer pobiera wtedy również `alternatenames/CC.txt` i stosuje endonimy.

## Aktualizacja katalogu

Import jest idempotentny i można go powtarzać:

- rekordy są kluczowane po `geonameid` — ponowny import aktualizuje nazwy, populację i dane administracyjne;
- miejscowości zniknięte z pełnego zrzutu kraju są **dezaktywowane** (`is_active=False`), nigdy usuwane — istniejące relacje profili/partnerów/zasobów pozostają poprawne, a dezaktywowana miejscowość nadal się wyświetla;
- miejscowość, która wróciła do zrzutu, jest reaktywowana;
- formularze i wyszukiwanie akceptują wyłącznie aktywne miejscowości.

Katalog aktualizuje się automatycznie — scheduler (`zzz/scheduler.py`) uruchamia `import_localities --download` pierwszego dnia każdego miesiąca w nocy, z rozłożeniem instancji w czasie (od 03:00, siedem minut na numer instancji). Dodatkowo przy starcie schedulera jednorazowe zadanie sprawdza, czy katalog jest pusty, i w razie potrzeby wykonuje import bootstrapowy — świeża lub odtworzona baza nie czeka do pierwszego miesiąca. Oba zadania działają pod wspólną blokadą bazy `_db_lock`, a ich przebieg jest w logach procesu `run_scheduler`.

Ręczny import pozostaje dostępny (np. po zmianach administracyjnych albo dla dodania pełnego zrzutu kolejnego kraju): `python manage.py import_localities --download`.

## Migracja danych legacy

Istniejące wartości tekstowe są zachowane w polach `city_legacy` / `country_legacy` i rozstrzygane komendą `migrate_localities`:

```bash
python manage.py migrate_localities                                  # dry-run: raport grup
python manage.py migrate_localities --write                          # zastosuj jednoznaczne dopasowania
python manage.py migrate_localities --write --resolutions res.json   # zastosuj też decyzje ręczne
```

Zasady:

1. **Jednoznaczne** dopasowanie nazwy (kanonicznej lub wariantu) w obrębie kraju rekordu jest przypisywane automatycznie; tekst legacy jest czyszczony.
2. Dopasowania niejednoznaczne i bez trafienia są raportowane grupowo — nic nie jest zgadywane ani tracone.
3. Tekst kraju partnerów (np. „Poland", „Polska") jest ujednolicany do relacji `Country` osobno, przed dopasowaniem miejscowości.
4. Korekta kraju rekordu (np. „Londyn" przy kraju PL) **nigdy nie jest automatyczna** — wymaga jawnej decyzji w pliku resolutions.

Format pliku resolutions (JSON):

```json
{
  "PL::Londyn": 2643743,
  "PL::Nieistniejące": null,
  "country::Polska": "PL"
}
```

- `"CC::tekst": geonameid` — przypisz wskazaną miejscowość; jeśli leży w innym kraju, kraj rekordu zostanie skorygowany zgodnie z miejscowością.
- `"CC::tekst": null` — tekst uznany za nierozstrzygalny, wyczyszczony świadomie.
- `"country::tekst": "CC"` — mapowanie tekstu kraju partnerów na kod ISO.

Geonameid kandydata można sprawdzić w raporcie dry-run (wypisuje kandydatów z populacją i kontekstem administracyjnym) albo wyszukiwarką GeoNames. Komendę można uruchamiać wielokrotnie — obsługuje wyłącznie rekordy z pozostałym tekstem legacy.

## Endpoint wyszukiwania

`GET /obywatele/localities/search/?country=CC&q=<min. 2 znaki>` — do 20 wyników rankowalnych: najpierw dokładne trafienia nazwy kanonicznej, potem wariantów, potem prefiksy; remisy rozstrzyga populacja. Odpowiedź zawiera `id`, `name`, `context` (powiat/region do rozróżnień) i `label`. Dostęp: zalogowani użytkownicy oraz sesja onboardingu kandydata.

## Walidacja serwerowa

Formularze nigdy nie ufają samemu identyfikatorowi z przeglądarki. `validate_locality` odrzuca: miejscowość nieistniejącą, nieaktywną, należącą do innego kraju niż przesłany oraz sam wpisany tekst bez wyboru z listy („wpisane, ale nie wybrane" nie jest wartością).

## Zakres i konwencje

- Wybieralne są wyłącznie osady zamieszkane: typy `PPL` (miejscowość), `PPLA`/`PPLA2`/`PPLA3`/`PPLA4` (siedziby administracyjne), `PPLC` (stolice), `PPLF`/`PPLG`/`PPLL`/`PPLR`/`PPLS` (wsie, osady, przysiółki). Obiekty nieosadnicze (stacje, dzielnice formalne itp.) nie trafiają do katalogu.
- Powtarzające się nazwy w obrębie kraju rozróżnia kontekst administracyjny (powiat, region) wyświetlany obok nazwy w podpowiedziach.
- Wybór z katalogu służy wyłącznie **identyfikacji** miejscowości — nie geokodowaniu adresu ani ujawnianiu dokładniejszej lokalizacji. Współrzędne na mapie nadal pochodzą z Nominatim na podstawie nazwy.
- Kraj i miejscowość numeru telefonu pozostają niezależne od kraju i miejscowości adresu.
- Pola wyszukiwania/filtrowania list po mieście (parametry GET) nie są formularzami wyboru lokalizacji i pozostają dowolnym tekstem — dopasowują zarówno nazwy katalogowe, jak i nierozstrzygnięty tekst legacy.
- Profil zachowuje wymagalność miejscowości; adres partnerów i zasobów pozostaje opcjonalny tak jak przed zmianą.
