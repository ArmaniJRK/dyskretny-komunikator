# Telemetria GUI (opentelemetry.js)

Opcjonalna instrumentacja strony GUI komunikatora bibliotekami
OpenTelemetry JS (`@opentelemetry/api`, `@opentelemetry/sdk-trace`,
`@opentelemetry/exporter-trace-otlp-http`). Moduł: `telemetry.js`.

Zasada prywatności (bezwzględna, jak w `telemetry.py`): w
telemetrii nie ma treści myśli ani wiadomości, próbek głosu, nazw
ani identyfikatorów kontaktów, adresów IP ani identyfikatorów
urządzeń — tylko typ zdarzenia, wynik, kanał, tryb, źródło,
przedział długości, czasy i liczniki. Egzekwuje to biała lista
atrybutów w `telemetry.js`.

## Włączenie (domyślnie wyłączona, bez sieci)

Strona GUI ładuje moduł dopiero, gdy w adresie jest parametr
`telemetry=1`:

- `http://127.0.0.1:8765/?telemetry=1` — eksporter konsolowy
  (lokalny zapis w konsoli przeglądarki),
- `http://127.0.0.1:8765/?telemetry=1&telemetryExporter=otlp&telemetryEndpoint=http://127.0.0.1:4318`
  — eksporter OTLP tylko na endpoint podany przez Ciebie; bez
  endpointu nic nie jest wysyłane po sieci.

Bez parametru strona działa jak dotychczas, także offline na
telefonie; brak modułu albo pakietów nie psuje GUI.

## Pakiety

W Node (testy, narzędzia):

```sh
cd js && npm install
node --check telemetry.js
```

W przeglądarce gołe nazwy pakietów (`@opentelemetry/api`) wymagają
importmapy albo bundlera wskazanego przez Ciebie, np. własnego
hostingu modułów. Bez tego moduł spada do lokalnego zapisu
konsolowego z tą samą białą listą atrybutów i strona działa dalej.
Uwaga o wersjach: `@opentelemetry/sdk-trace-web` 2.12 wymaga
`@opentelemetry/api` < 1.10, dlatego używany jest
`@opentelemetry/sdk-trace` 3.2 zgodny z api 1.10.0.
