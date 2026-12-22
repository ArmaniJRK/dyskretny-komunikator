# Przypał

Powiadomienia o zbliżaniu się użytkowników z książki adresowej
poprzedniego projektu (dyskretny komunikator).

## Zasada

Każdy użytkownik może oznaczyć **flagą psów** (`dog_flag`) dowolnego
użytkownika w swojej książce adresowej, niezależnie od relacji.
Głos **szczekających psów** jest **ciągle słyszalny** po przekroczeniu
dystansu powiadomienia aż do 0 m, coraz głośniej im bliżej. Dźwięk
jest odtwarzany z kierunku, z którego nadchodzi ta osoba (stereo
lewo/prawo względem ustawienia odbiorcy).

Głos psów **ignoruje regułę "nie przeszkadzać"** tak jak dzwoneczek
połączenia: w trybie DND nadal jest słyszalny, tylko ciszej.
W każdej chwili można go wyciszyć komendą **`wycisz psy`**
(ponowne włączenie: `wlacz psy`; oznaczenie flagą: `oznacz <id>`).

Przykład: Armani siedzi w domu. Michał mieszka 300 m od niego.
Dystans powiadomienia ustawiony na 250 m. Od 250 m do 0 m Armani
ciągle słyszy szczekanie psów z kierunku, z którego nadchodzi Michał.

## Uruchomienie symulacji

```bash
python3 main.py
python3 -m unittest discover -s tests
```

Symulacja zapisuje dźwięk alertu jako `alert_barking_dogs.wav`.
Szczekanie jest prawdziwym nagraniem (`barking_dogs_real.wav`,
Wikimedia Commons, Amada44, CC BY-SA 3.0 — szczegóły w `CREDITS.md`)
z panoramą kierunku i głośnością zależną od dystansu; syntezator
zostaje tylko jako zapas, gdyby pliku próbki brakowało.

## Konfiguracja

`config.example.json`: odbiorca (dom, kierunek zwrócenia) i użytkownicy
z relacją, dystansem powiadomienia i dźwiękiem alertu.

## Ważne ograniczenie

Położenie użytkownika jest znane tylko wtedy, gdy sam je udostępnia
(np. aplikacja z GPS za jego zgodą, `location_sharing_consent`).
GPS działa satelitarnie, ale satelity nie śledzą ludzi — położenie
liczy urządzenie użytkownika i to ono musiałoby je wysłać.
Bez zgody i urządzenia system nie wie, gdzie jest dana osoba.
