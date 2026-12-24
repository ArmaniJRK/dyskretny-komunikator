# Audyt repozytorium i plan translatorów

Data audytu: 2026-12-24
Audytowany ref: `main`
Projekt: `c4hwdp-group/dyskretny-komunikator`

## Stan potwierdzony w plikach repozytorium

### Istniejące implementacje

- Python: implementacja bazowa w plikach głównych repozytorium (m.in. `communicator.py`, `sender_consent.py`, `telemetry.py`, `xcap.py`).
- Node.js: osobny port rdzenia w `node/src/`, testowany przez `node --test`.
- Rust: osobny port rdzenia w `rust/src/`, testowany przez `cargo test --offline`.
- Kotlin: osobny port rdzenia w `kotlin/src/main/kotlin/`, własny runner testów w `kotlin/test/CoreTest.kt`.
- Android: aplikacja Kotlin w `android/app/`.

To są osobne implementacje/porty funkcjonalności. Nie są automatycznymi translatorami kodu źródłowego między językami.

### Brakujące elementy dla celu 5 języków

- W kodzie projektu nie znaleziono implementacji rdzenia w C ani własnych plików źródłowych C/C++ poza dołączonymi narzędziami/vendorowanymi plikami.
- W drzewie projektu nie znaleziono translatora, parsera, generatora kodu ani wspólnego IR dla Python/Node/Rust/Kotlin/C.
- Nie znaleziono infrastruktury, która realizuje 20 kierunków source-to-source (5 × 4).
- Testy `parity` porównują wybrane zachowania portów, ale nie tłumaczą programów między językami.

## CI — stan zaobserwowany

Plik `.gitlab-ci.yml` definiuje osobne zadania:
- Python 3.12: `unittest discover` oraz testy `przypal`;
- Node 20: `node --test`;
- Rust 1.75: `cargo test --offline`;
- Kotlin/JDK 17: Kotlin compiler 2.0.21 i `kotlin/run-tests.sh`.

Ostatnie 10 pipeline'ów widocznych dla `main` miało status `success` (najświeższy: 2026-12-23). To informacja o statusie CI, nie niezależne uruchomienie testów w ramach tego audytu. GitLab CI nie zawiera zadania budowania Android APK; takie zadanie jest w `.github/workflows/build-apk.yml`.

## Plan realizacji

1. Ustalić kanoniczny kontrakt zachowania komunikatora i format IR, niezależny od składni języków.
2. Zbudować pionowy, testowany zakres translatora dla ograniczonego podzbioru języka (parser AST, walidacja typów/operacji, IR, generator, diagnostyka). Nie udawać pełnego wsparcia języka.
3. Dodać testy round-trip/semantic equivalence i negatywne testy dla konstrukcji nieobsługiwanych.
4. Dodać C jako piąty port funkcjonalny z kontraktami zgodności, zanim zostanie oznaczony jako wspierany.
5. Rozszerzać macierz kierunków dopiero wtedy, gdy każdy generator ma testy semantyczne. Cel końcowy: 20 kierunków, bez translatorów opartych na naiwnych zamianach tekstowych.

## Kryteria „gotowe”

Kierunek tłumaczenia jest gotowy dopiero wtedy, gdy:
- ma jawnie określony obsługiwany podzbiór źródła;
- parser odrzuca nieobsługiwane konstrukcje z diagnostyką zamiast generować pozornie poprawny kod;
- wynik przechodzi kompilację/uruchomienie w języku docelowym;
- testy semantyczne potwierdzają zachowanie wejść/wyjść i przypadków brzegowych;
- ograniczenia i różnice runtime są udokumentowane.

Ten dokument jest raportem bazowym, a nie deklaracją ukończenia translatorów ani naprawy całego repozytorium.
