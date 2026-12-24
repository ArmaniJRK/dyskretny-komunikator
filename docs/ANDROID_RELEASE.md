# Procedura publikacji wydań Android

Ta procedura obowiązuje dla każdego wydania APK. Wydanie jest kompletne dopiero wtedy, gdy identyczne artefakty i informacje są opublikowane w GitLab Releases oraz GitHub Releases.

## Wymagane artefakty

Dla każdego pliku APK pipeline generuje plik sumy kontrolnej o tej samej nazwie bazowej:
- `komunikator-<wersja>.apk`
- `komunikator-<wersja>.apk.sha256`

Plik `.apk.sha256` zawiera SHA-256 dokładnie tego APK, który jest dołączony do release. Sumę wylicza się po zakończeniu budowania i przed publikacją, np. `sha256sum komunikator-<wersja>.apk > komunikator-<wersja>.apk.sha256`. Nie wolno generować sumy z innego wariantu ani przepisywać jej ręcznie.

## Dwujęzyczne release notes

Każde wydanie zawiera oba pliki:
- `release-notes.pl.md` — polski opis zmian;
- `release-notes.en.md` — angielski opis tych samych zmian.

Oba pliki są załączane do wydania, a ich treść jest również uwzględniana w opisie Release (PL i EN). Opisy muszą odpowiadać faktycznie zawartym zmianom i znanym ograniczeniom.

## Publikacja i synchronizacja

1. Zbuduj APK dla ustalonej wersji i wariantów.
2. Zweryfikuj istnienie i rozmiar artefaktów; uruchom dostępne testy.
3. Wygeneruj osobny `.apk.sha256` dla każdego APK.
4. Zweryfikuj sumy przez ponowne obliczenie i porównanie.
5. Przygotuj polskie i angielskie release notes.
6. Opublikuj ten sam tag, wersję, APK, pliki SHA-256 i release notes w GitLab Releases.
7. Opublikuj te same pliki i treść wydania w GitHub Releases.
8. Porównaj listy załączników i SHA-256 w obu serwisach. W razie niepowodzenia synchronizacji oznacz wydanie jako niekompletne; nie ogłaszaj sukcesu tylko na podstawie publikacji w jednym serwisie.

## Bezpieczeństwo

Tokeny publikacyjne przechowuj wyłącznie w chronionych sekretach CI. Nie umieszczaj ich w repozytorium, logach ani artefaktach. Nie podpisuj ani nie publikuj APK, jeśli wymagane testy lub weryfikacja sum nie przeszły.
