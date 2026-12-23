# Dyskretny komunikator głosowy — prototyp w Pythonie

[English version](README.en.md)

Komunikator PTT (push-to-talk) dla osób, które **świadomie** używają mikrofonu
oraz słuchawki/wkładki — na przykład słuchawki z przewodnictwem kostnym.
Nie jest to urządzenie do nadawania dźwięku do cudzej głowy.

## Przypał

W katalogu [`przypal/`](przypal/README.md) znajduje się Przypał —
powiadomienia o zbliżaniu się użytkowników oznaczonych flagą psów
w książce adresowej (szczekanie z kierunku nadchodzącej osoby).
Szczegóły: [`przypal/README.md`](przypal/README.md).

## Definicje

- **V2K (Voice to Skull)** — termin oznaczający rzekome przekazywanie dźwięku
  bezpośrednio do głowy odbiorcy, łączony z efektem słuchowym mikrofalowym
  (efektem Freya). Sam efekt opisano naukowo głównie jako kliki/brzęczenie;
  publicznie nie udowodniono praktycznego, potajemnego komunikatora
  przekazującego zrozumiałą mowę tą metodą. Ten prototyp używa zwykłego,
  bezpiecznego toru audio.
- **Przewodnictwo kostne** — dźwięk trafia do ucha wewnętrznego przez kości
  czaszki, bez zasłaniania kanału słuchowego. Ucho pozostaje wolne, a rozmowa
  jest dyskretna.
- **PTT (Push-To-Talk)** — nadawanie tylko po włączeniu przyciskiem, jak
  w krótkofalówce. Tutaj: Enter włącza/wyłącza nadawanie.
- **VAD (Voice Activity Detection)** — wysyłanie tylko ramek, w których
  faktycznie słychać głos (próg `--vad-threshold`).
- **PCM16** — nieskompresowany dźwięk: 16 kHz, mono, 16 bitów na próbkę.
  Ramka 20 ms ma 640 bajtów, czyli ok. 256 kbit/s przed narzutem UDP.
- **AES-256-GCM** — szyfrowanie z uwierzytelnianiem. Każda ramka ma losowy
  nonce, a nagłówek pakietu jest chroniony jako dane powiązane (AAD).
- **Jitter buffer** — bufor układający pakiety UDP we właściwej kolejności
  i pomijający luki, które trwają zbyt długo.
- **Replay protection** — odrzucanie duplikatów i starych pakietów, żeby
  nagrany ruch nie dał się odtworzyć ponownie.

## Użytkownicy i książka adresowa

Każdy użytkownik jest zdefiniowany w pliku `address_book.json`
(przykład: `address_book.example.json`):

```json
{
  "self": {"id": "armani", "display_name": "Armani"},
  "users": [
    {
      "id": "jan",
      "display_name": "Jan Kowalski",
      "relation": "friend",
      "address": "192.168.1.20",
      "port": 5005,
      "enabled": true,
      "passphrase_env": "COMMUNICATOR_PASSPHRASE_JAN"
    },
    {
      "id": "ewa",
      "display_name": "Ewa Nowak",
      "relation": "acquaintance",
      "address": "192.168.1.21",
      "port": 5005,
      "enabled": true
    }
  ]
}
```

Pola użytkownika:

- `id` — unikalny identyfikator (małe litery, cyfry, `-`, `_`, maks. 16 znaków),
- `display_name` — nazwa wyświetlana,
- `relation` — `friend` (znajomy), `acquaintance` (kontakt, nie znajomy)
  albo `blocked` (zablokowany),
- `address`, `port` — adres UDP użytkownika,
- `enabled` — `false` tymczasowo wyłącza użytkownika,
- `passphrase_env` — opcjonalna nazwa zmiennej środowiskowej z hasłem wspólnym
  tylko dla tej pary użytkowników (zalecane zamiast jednego hasła dla wszystkich).

### Reguła braku połączenia user-to-user

> Połączenie jest możliwe **wyłącznie** z użytkownikiem zdefiniowanym
> w książce adresowej jako znajomy (`relation: "friend"` i `enabled: true`).

W praktyce:

- `--user ewa`, `--user spam` i `--user nieznajomy` kończą się odmową
  jeszcze przed otwarciem połączenia,
- pakiety przychodzące od osoby, która nie jest wybranym znajomym, są
  odrzucane przed odszyfrowaniem — także pakiety od innych znajomych,
  bo sesja jest rozmową 1:1 z jedną, wybraną osobą,
- identyfikator nadawcy w nagłówku pakietu jest uwierzytelniany przez
  AES-GCM, więc nie da się go podmienić bez znajomości hasła pary.

Listę użytkowników i to, z kim połączenie jest dozwolone, pokazuje:

```bash
python communicator.py --list-users
```

### Swobodne dodawanie i usuwanie użytkowników

Użytkowników można w każdej chwili dodawać, usuwać i zmieniać ich relację
bez ręcznej edycji JSON-a. Zmiany zapisują się od razu w książce adresowej:

```bash
# dodaj znajomego (tylko friend może się łączyć)
python communicator.py --add-user zofia --display-name "Zofia Żak" \
    --relation friend --address 192.168.1.30 \
    --passphrase-env COMMUNICATOR_PASSPHRASE_ZOFIA

# dodaj kontakt bez prawa połączenia (domyślna relacja: acquaintance)
python communicator.py --add-user marek --address 192.168.1.31

# awansuj kontakt na znajomego / cofnij znajomego do zablokowanych
python communicator.py --set-relation marek friend
python communicator.py --set-relation marek blocked

# nadpisz istniejącą definicję i usuń użytkownika
python communicator.py --add-user zofia --relation friend \
    --address 192.168.1.35 --replace
python communicator.py --remove-user zofia
```

Nową książkę adresową utworzysz, podając siebie przy pierwszym dodaniu:

```bash
python communicator.py --address-book address_book.json \
    --self-id armani --self-name Armani \
    --add-user jan --relation friend --address 192.168.1.20
```

Właściciela książki nie da się usunąć ani dodać jako kontaktu.

### Oznaczanie użytkownika: flaga psów Przypała

Właściciel książki może oznaczyć **dowolnego** użytkownika w swojej
książce adresowej flagą psów Przypała (`dog_flag`) — niezależnie od
relacji (`friend` / `acquaintance` / `blocked`). Gdy oznaczony zbliży
się na dystans powiadomienia (domyślnie 250 m), słychać szczekające
psy z kierunku nadejścia; szczekanie rośnie przy zbliżaniu, można je
wyciszyć w każdej chwili i ignoruje tryb „nie przeszkadzać” jak
dzwonek połączenia. Oznaczenie żyje tylko w Twojej książce — obcy nie
może ingerować w cudzą książkę ani system, a flaga nie zmienia reguły
połączenia (łączyć się może nadal tylko znajomy).

```bash
# oznacz użytkownika (dystans domyślnie 250 m) / własny dystans
python communicator.py --oznacz michal
python communicator.py --oznacz michal --alert-distance 300

# zdejmij flagę psów
python communicator.py --odznacz michal
```

W trybie książki (`ksiazka`) działają komendy `oznacz <id> [dystans]`
i `odznacz <id>`. Oznaczeni użytkownicy są widoczni na liście
(`--list-users`) z dopiskiem `🐕 psy: <dystans> m`, a w JSON-ie
książki zapisują się pola `dog_flag`, `alert_distance_m`
i `alert_sound`.

### Maskowanie adresu w pakietach (`--stealth`)

Domyślnie pakiet niesie prawdziwy `network_id` z książki, a pakiet
z innym adresem jest odrzucany. Z flagą `--stealth` prawdziwy adres
nie wychodzi w pakietach: zamiast niego idzie **pseudonim wyliczony
z hasła pary** (HMAC z id nadawcy i bieżącej epoki godzinowej, w
formacie lokalnie administrowanego MAC-a). Obie strony wyliczają ten
sam pseudonim niezależnie, zmienia się on co godzinę, a odbiorca
przyjmuje wyłącznie dokładną wyliczoną wartość (epoka bieżąca ±1 na
granicę godziny). Losowy zamaskowany MAC, który nie wynika z hasła
pary, jest odrzucany tak samo jak obcy adres — maskowanie nie osłabia
kontroli adresu i żaden test nie musi być przez nie pomijany.

## Unikalne ID: adres sieciowy i uprawnienia

Podstawowym ID identyfikacji użytkownika jest adres sieciowy
(MAC itd.), jak kiedyś na pagerach, które nie miały numeru
telefonu: konto i wpis w książce działają bez numeru telefonu,
na samym adresie sieciowym zapisanym jako `network_id`.

```bash
python communicator.py --set-network-id bakita AA:BB:CC:DD:EE:FF
python communicator.py --set-network-id bakita 192.168.1.20
python communicator.py --set-network-id bakita pager:1234567
python communicator.py --set-network-id bakita imsi:260010123456789
python communicator.py --set-network-id bakita iccid:8948001234567890120
python communicator.py --set-network-id bakita imei:356938035643809
python communicator.py --list-id-types
```

### Katalog typów ID

Podstawowe ID może być dowolnego typu z katalogu (pełna lista:
`python communicator.py --list-id-types`). Każdy typ ma walidację
formatu i zapis kanoniczny; kontakt po capcode pagera działa tak
samo jak po MAC. Numer telefonu i MSISDN są jedynymi typami
niepodstawowymi — tylko alternatywne ID.

| Typ | Przykład | Opis |
|---|---|---|
| mac | `AA:BB:CC:DD:EE:FF` | adres MAC chipa |
| ip | `192.168.1.50` | stały adres IP |
| pager | `pager:1234567` | CAP code/RIC pagera POCSAG, 1-7 cyfr (alias `capcode:`) |
| flex | `flex:1234567` | adres pagera FLEX, 7-10 cyfr |
| twotone | `twotone:871-1050` | sekwencja two-tone Quick Call II, 250-3500 Hz |
| aprs | `aprs:SP3ABC-9` | znak wywoławczy APRS z opcjonalnym SSID 0-15 |
| meshtastic | `meshtastic:!a1b2c3d4` | node ID Meshtastic, 8 hex |
| lora | `lora:0011223344556677` | DevEUI LoRaWAN, 16 hex (alias `deveui:`) |
| bluetooth | `bluetooth:AA:BB:CC:DD:EE:FF` | adres MAC Bluetooth/BLE (alias `ble:`) |
| zigbee | `zigbee:00124B0001ABCDEF` | EUI-64 Zigbee, 16 hex |
| thread | `thread:00124B0001ABCDEF` | EUI-64 Thread, 16 hex |
| nfc | `nfc:04A1B2C3D4E5F6` | UID NFC, 4/7/10 bajtów |
| rfid | `rfid:3014257BF7194E4000000001` | EPC RFID, 96 bitów |
| imsi / iccid / imei | `imsi:260010123456789` | dane komórkowe SIM/urządzenia (ICCID/IMEI z Luhn) |
| satphone / iridium / globalstar / inmarsat / thuraya / isn / esn / meid | `iridium:+881612345678` | telefonia satelitarna |
| sip | `sip:armani@pbx.local` | adres SIP/PBX |
| xcap | `xcap:armani@example.org` | adres użytkownika XCAP (RFC 4825) |
| p25 / mdc1200 / fleetsync / nxdn / dmr | `dmr:2601234` | ID radiowe dispatch |
| mqtt / coap / rtsp / onvif / modbus / bacnet / upnp / telnet | `mqtt:broker.local` | własne urządzenia IoT właściciela |
| phone / msisdn | `phone:+48600100200` | **tylko alternatywne ID**, nie podstawowe |

### Numer telefonu jako alternatywne ID

Zawsze alternatywnie można wpisać numer telefonu użytkownika jako
ID dla niego i w książce innego użytkownika: własny numer komendą
`id telefon +48600100200` (czyszczenie: `id telefon usun`), numer
kontaktu w książce komendą `dodaj telefon bakita +48600100200`
(czyszczenie: `usun telefon bakita`), z CLI
`--set-phone bakita +48600100200`. Numer jest normalizowany do
E.164 (polski 9-cyfrowy dostaje +48), nieprawidłowy jest
odrzucany, a ten sam numer nie może należeć do dwóch osób
w książce. Kontakt można rozpoznać i wybrać po numerze tak samo
jak po adresie sieciowym (`zadzwon do +48 600 100 200`), ale sam
numer nie daje prawa połączenia obcemu: nadal liczy się tylko
friend+enabled i akceptacja odbiorcy. Numer nigdy nie jest
wymagany i nie zastępuje adresu sieciowego jako podstawowego ID:
znajomy mający tylko numer, bez adresu sieciowego, jest
znajdowany po numerze, ale połączenie nadal wymaga adresu
sieciowego. Stare książki z `network_id` typu `phone:`/`msisdn:`
wczytują się z migracją numeru do pola telefonu. Numer telefonu
to dane osobowe: nie trafia do telemetrii, nie jest wysyłany
obcym, a w książce widzi go tylko jej właściciel (kontakt
wypisywany jest w masce).

W książce działa tak samo: `dodaj adres bakita imei:...`. Same cyfry bez
prefiksu są odrzucane jako niejednoznaczne (IMSI/ICCID/IMEI wyglądają
podobnie), ICCID i IMEI muszą mieć poprawną cyfrę kontrolną Luhn,
a telefon/MSISDN format E.164 (polski numer 9-cyfrowy dostaje +48).
Uwaga: IMSI/ICCID/IMEI/MSISDN to wrażliwe identyfikatory — trzymaj je
tylko we własnej książce, a z `--stealth` prawdziwe ID nie wychodzi
w pakietach (idzie pseudonim z hasła pary).

### Telefonia satelitarna (`sat_telephony.py`)

Obsługiwane sieci i ich zakresy numerów: **Iridium** +8816/+8817
(globalny, LEO), **Globalstar** +8818/+8819 (LEO), **Inmarsat** +870
(GEO, bez biegunów), **Thuraya** +88216 (GEO, Europa/Afryka/Azja/
Australia). Jako ID użytkownika można wprowadzić numer satelitarny
(`satphone:+8816...` albo z nazwą sieci: `iridium:`, `globalstar:`,
`inmarsat:`, `thuraya:` — numer z innej sieci jest odrzucany) oraz
identyfikatory terminali: `isn:` (Inmarsat Serial Number), `esn:`
(8 znaków hex) i `meid:` (14 znaków hex). Terminale satelitarne mają
też zwykłe IMEI/IMSI/ICCID/MSISDN, obsługiwane jak wyżej.

`SatelliteLink` jest żywym łączem do heartbeata Offline Protocol 0.35:
jedna próba wysyłki, bez kolejki i ponawiania, backend modemu (np.
komendy AT) wstrzykiwany z zewnątrz. Pamiętaj o opóźnieniach (GEO
ok. 0,5 s w obie strony, LEO znacznie mniej) i niskiej przepustowości
głosu satelitarnego — sens ma sygnalizacja/heartbeat i mocno
skompresowany głos (Opus), nie surowe PCM.

### Mindshare CSS — dispatch VoIP/radiowy offline (`mindshare_dispatch.py`)

Wzorzec: CSS-Mindshare (css-mindshare.com) — rozproszona konsola
dyspozytorska VoIP/P25. Tu jako tryb **offline**: czysta logika
konsoli bez serwera i sieci; sprzęt radiowy (interfejs MRI, radio
P25 CSSI/DFSI, centrala SIP/PBX) podpina się jako backend.

- Kanały/linie: **Select/Unselect/Mute**, PTT globalny (wszystkie
  wybrane kanały = simulcast) i PTT per linia, tony alarmowe.
- **Cross-Patch**: audio z jednego kanału idzie też na drugi.
- **ANI** (MDC1200, Fleetsync, P25, NXDN, DMR) i dekodowanie
  **Emergency** — przyjmowane tylko od znajomych z książki; obce ANI,
  także alarmowe, jest odrzucane. Kanał może zawierać tylko
  znajomych — dispatch nie omija zgody ani reguły friend-only.
- **Instant Recall**: bufor ostatnich 60 s audio kanałów.
- **Voter**: wybór odbiornika/site o najsilniejszym sygnale,
  uszkodzone site'y pomijane.
- Identyfikatory jako `network_id`: `sip:uzytkownik@domena`
  (telefonia SIP/PBX, goły `uzytkownik@domena` też działa),
  `p25:1234567` (P25 Unit ID), `mdc1200:1A2B`, `fleetsync:100-1234`,
  `nxdn:1234`, `dmr:2601234`.

### Lista IoT (`iot_catalog.py`)

Katalog typów urządzeń IoT w stylu kategorii/protokołów
indeksowanych przez Shodan: kamery IP i rejestratory, routery,
NAS, drukarki, sterowniki PLC i panele SCADA/HMI, automatyka
budynkowa, brokery MQTT, czujniki, centralki smart home, telefony
VoIP, odtwarzacze/TV i przełączniki — każdy z typowymi protokołami
i portami (MQTT 1883/8883, CoAP 5683/UDP, Modbus 502,
BACnet 47808/UDP, RTSP 554, ONVIF 80 + 3702/UDP, UPnP 1900/UDP,
Telnet 23, HTTP/HTTPS, SSH, SNMP, SMB, OPC UA, S7, EtherNet/IP,
DNP3, KNX, IPP itd.).

**Granice:** lista służy identyfikacji **własnych** urządzeń
właściciela książki i nazywaniu ich w komunikatorze. Nie ma
integracji z API Shodan, wyszukiwania cudzych urządzeń ani
skanowania. Zasady bez zmian: wpisanie urządzenia do książki nie
daje prawa połączenia — łączyć mogą się tylko znajomi
(`relation="friend"`, `enabled=true`) i tylko po akceptacji.

Identyfikatory własnych urządzeń jako `network_id` (format
`rodzaj:host[:port][/sciezka]`, domyślny port pomijany,
poświadczenia `uzytkownik:haslo@host` odrzucane):

```bash
python communicator.py --set-network-id kamera rtsp:kamera.local/stream1
python communicator.py --set-network-id kamera onvif:kamera.local
python communicator.py --set-network-id broker mqtt:broker.local
python communicator.py --set-network-id czujnik coap:czujnik.local
python communicator.py --set-network-id plc modbus:plc.local/1
python communicator.py --set-network-id hvac bacnet:sterownik.local/1234
python communicator.py --set-network-id router upnp:router.local
```

W kodzie: `list_iot_device_types()`, `list_iot_protocols()`,
`protocols_for_port()`, `device_types_for_port()` oraz
`identify_own_device(open_ports)` — podpowiedź, czym może być
własne urządzenie po jego otwartych portach (np. z panelu routera).

### Obrona własnych urządzeń IoT (`iot_defense.py`)

Moduł czysto obronny, do użycia na **własnych** urządzeniach
i we własnej sieci:

- `assess_password(hasło)` — ocena siły hasła podanego przez
  właściciela dla własnego urządzenia: długość, klasy znaków
  i wykrycie typowych słabych/domyślnych haseł IoT (admin,
  123456 itd.), z zaleceniami. To nie jest łamanie haseł ani
  atak słownikowy — hasło jest tylko sprawdzane, czy nie jest
  znanym złym wyborem, i nigdzie nie jest wysyłane.
- `audit_own_device(host)` — dla **jednego** adresu IP/hostu
  własnego urządzenia sprawdza typowe porty IoT z katalogu
  (tylko TCP connect, krótki timeout, bez prób logowania)
  i raportuje ryzyka z zaleceniami: wyłącz Telnet/UPnP, zmień
  domyślne hasło, aktualizuj firmware, segmentuj sieć, wyłącz
  zdalny dostęp z internetu. Zakresy adresów są odrzucane —
  audyt dotyczy wyłącznie własnego sprzętu.
- `security_checklist()` — checklista zabezpieczeń IoT
  (hasła, firmware, UPnP, segmentacja, Wi-Fi, 2FA, backup).
- `network_self_check()` / CLI `--siec` — autotest własnego
  połączenia, np. w Termuxie na telefonie: adres urządzenia,
  klasyfikacja NAT/CGNAT (100.64.0.0/10 = normalny NAT operatora
  komórkowego, nie dowód sandboxa/intranetu), DNS, osiągalność
  internetu i publiczne IP. `--offline` pomija połączenia
  wychodzące.

Na telefonie (Termux, czysty Python, bez dodatkowych bibliotek):

```bash
python iot_defense.py --siec
python iot_defense.py --checklista
python iot_defense.py --haslo          # hasło wpisywane ukryte
python iot_defense.py --audyt 192.168.1.1   # tylko własne urządzenie
```

```json
{
  "admin_id": "armani",
  "self": {
    "id": "armani",
    "display_name": "Armani",
    "network_id": "02:00:00:00:00:01",
    "permissions": ["ROOT_PERMISSION", "WRITE_EXTERNAL_STORAGE"]
  },
  "users": [
    {"id": "bakita", "relation": "friend",
     "network_id": "02:00:00:00:00:02"}
  ]
}
```

Zasady:

- adres sieciowy musi być **unikalny** w całej książce adresowej,
- **każdy użytkownik swobodnie dodaje adresy w swoim systemie**, we
  własnej książce adresowej,
- **właściciel/root jest zawsze lokalny**: każdy użytkownik, który ma
  ten komunikator, jest u siebie tym „Armanim” i ma prawdziwe
  `ROOT_PERMISSION` (+ `WRITE_EXTERNAL_STORAGE`) tylko we własnym
  systemie. Nie ma globalnego Armaniego ani administratora nad innymi
  użytkownikami; nikt z zewnątrz nie ma `ROOT_PERMISSION` w cudzym
  systemie, a wpis innego użytkownika w cudzej książce nie daje mu
  żadnej władzy. Nie ma przekazywania administracji. `FAKEROOT_PERMISSION`
  to historyczna nazwa z dawnego modelu, przy wczytaniu starej książki
  mapowana na root właściciela lokalnego. Przykłady z imieniem Armani
  w tej dokumentacji pokazują przykładowego lokalnego użytkownika —
  u każdego użytkownika to on sam jest właścicielem,
- **obcy użytkownik nie może ingerować w ustawienia książki ani systemu
  innego użytkownika**: protokół przyjmuje wyłącznie komunikaty
  połączenia i wiadomości, żadnych zdalnych komend ustawień,
- pakiet zawiera adres sieciowy nadawcy uwierzytelniony przez AES-GCM;
  pakiet ze znajomym id, ale innym adresem sieciowym niż w książce,
  jest odrzucany,
- połączenie wymaga adresu sieciowego po obu stronach.

```bash
# każdy użytkownik, w swoim systemie:
python communicator.py --set-network-id bakita 02:00:00:00:00:02
python communicator.py --set-network-id armani 192.168.1.10
python communicator.py --add-user zofia --relation friend \
    --address 192.168.1.30 --network-id 02:00:00:00:00:07

```

## Bramka zgody nadawcy

Zasada jest symetryczna: **nikt nieznajomy nie może mówić do
użytkownika i żadna transmisja nie wychodzi od użytkownika bez jego
zgody**. Każdy użytkownik zarządza tylko własną książką, zgodami
i transmisjami u siebie; nie ma zdalnej komendy zgody.

- Jawna komenda użytkownika (`zadzwon`, `mysl`, `powiedz`,
  `wiadomosc`, `odbierz`, `rozlacz`, PTT) jest zgodą na tę jedną
  transmisję — bramka wiąże ją z rodzajem, odbiorcą i treścią,
  więc inna treść, inny odbiorca albo ponowne użycie są blokowane.
  Myśl z jawnej komendy `mysl` może czekać w kolejce na akceptację
  odbiorcy; to nadal ta jedna nakazana transmisja.
- Wszystko automatyczne albo w tle — retransmisja zaproszenia,
  kolejka myśli ze źródła w tle, ponowna wysyłka, prezencja
  i heartbeat, telemetria, XCAP, lokalizacja Przypała, Mindshare,
  hostowane ASR — wymaga osobnego, świadomego włączenia i domyślnie
  jest wyłączone. Świadoma konfiguracja (np. `--telemetry`,
  `--redis-url`, własny serwer XCAP) włącza tylko swoją kategorię
  i tylko na endpoint/serwer użytkownika.
- Komendy: `zgoda wlacz`, `zgoda wylacz`, `zgoda status`
  (aliasy `transmisja wlacz|wylacz`, `consent on|off`) w terminalu,
  komendach głosowych i polu Komenda w GUI; w GUI jest też przycisk
  „Zgoda na transmisje w tle”. Startowe włączenie tła:
  `--zgoda-automatyczna`.
- `zgoda wylacz` działa natychmiast: czyści kolejkę myśli i ramek
  audio, gasi PTT, unieważnia tokeny i zatrzymuje automatyczne
  wysyłki. Ponowne `zgoda wlacz` niczego nie odsyła ani nie
  odtwarza po cichu — wznawia tylko przyszłe transmisje.
- Ta sama bramka jest w rdzeniach Rust (`zgoda wlacz|wylacz|status`),
  Node i Kotlin (`zgoda wlacz|wylacz [kanał]`), z testami w każdym
  języku. Uczciwy wyjątek protokołu Pythona: minimalne odpowiedzi bez
  treści (`ringing`/`busy`/`text_ack`, kick antyspam) działają
  w sesji uruchomionej przez właściciela do chwili `zgoda wylacz`;
  nie niosą treści ani lokalizacji, ale potwierdzają znajomemu
  obecność/odbiór.

## Chatbot (bot, nie człowiek; domyślnie wyłączony)

Jak się komuś nudzi, może porozmawiać z chatbotem, np. DeepSeek,
innym endpointem zgodnym z OpenAI albo lokalnym Ollama. Chatbot to
osobny kontakt-bot w książce adresowej (`relation="bot"`, id
`chatbot`), wyraźnie oznaczony jako **bot, nie człowiek i nie
znajomy**: nie daje prawa połączenia user-to-user, nie ma dostępu
do książki, lokalizacji ani innych rozmów i nigdy nie dzwoni ani
nie pisze pierwszy.

- Domyślnie wyłączony. Włącza go tylko właściciel lokalny komendą
  `chatbot wlacz` (też przycisk w GUI albo `zadzwon do chatbota`);
  wyłączenie `chatbot wylacz`, stan `chatbot status`. Rozmowa tylko
  z inicjatywy użytkownika: `wiadomosc do chatbota <tekst>`,
  `mysl do chatbota <tekst>` albo `chatbot <tekst>`.
- Odpowiedź jest zawsze oznaczona „Chatbot (bot, nie człowiek)”
  i wypowiadana głosem systemowym, nigdy sklonowanym głosem
  użytkownika. Historia rozmowy z botem żyje tylko w sesji
  (limit 20 wiadomości) i jest czyszczona przy `chatbot wylacz`,
  `rozlacz` i `zgoda wylacz`; limit jednej wiadomości 1000 znaków.
- Wysyłka do bota to transmisja wychodząca: obowiązuje bramka zgody
  nadawcy, jawna komenda do bota jest zgodą na dokładnie tę jedną
  wiadomość. Telemetria widzi co najwyżej zdarzenie
  `chatbot.message` i przedział długości, bez treści i bez klucza.
- **Prywatność:** treść wysłana do DeepSeek albo innego API idzie
  do zewnętrznego dostawcy i podlega jego zasadom. Lokalny Ollama
  zostaje na urządzeniu. Przy włączeniu komunikator pokazuje to
  ostrzeżenie wprost.
- Konfiguracja, klucz tylko ze zmiennej środowiskowej, nigdy
  w repo ani paczkach:
  - DeepSeek: `DEEPSEEK_API_KEY`, model domyślnie `deepseek-chat`
    (`DEEPSEEK_MODEL`), endpoint `https://api.deepseek.com`
    (`DEEPSEEK_BASE_URL`).
  - Inny endpoint zgodny z OpenAI: `OPENAI_API_KEY`,
    `OPENAI_MODEL`, `OPENAI_BASE_URL`.
  - Ollama lokalnie (offline):
    `COMMUNICATOR_CHATBOT_PROVIDER=ollama`, `OLLAMA_HOST`
    (domyślnie `http://127.0.0.1:11434`), `OLLAMA_MODEL`
    (domyślnie `llama3.2:3b`).
  - Wybór: `--chatbot-provider deepseek|openai|ollama`,
    `--chatbot-model <model>` albo
    `COMMUNICATOR_CHATBOT_PROVIDER` / `COMMUNICATOR_CHATBOT_MODEL`.
  Bez klucza/endpointu chatbot jest niedostępny z jasnym powodem,
  a komunikator działa jak dotychczas. Bez nowych zależności
  (HTTP przez urllib). Rdzenie Rust/Node/Kotlin mają interfejs
  chatbota z tą samą regułą oznaczenia i zgody; szczegóły
  w ich README.

## RTT — tekst na żywo (Real-Time Text)

Jak opcja połączeń RTT w telefonie: w zaakceptowanym połączeniu
ze znajomym znaki pojawiają się u odbiorcy **w trakcie pisania**,
nie dopiero po wysłaniu całej wiadomości. Wzorcem jest RFC 4103,
ale to własna implementacja w protokole komunikatora (ramki
kontrolne szyfrowanego kanału sesji, moduł `rtt.py`), nie
zgodność z operatorem komórkowym ani z systemowym RTT telefonu.

- Domyślnie **wyłączony u obu stron**. Włączenie tylko w
  zaakceptowanym połączeniu: `rtt wlacz` u Ciebie i u rozmówcy;
  jawne włączenie jest zgodą nadawcy na ten strumień (bramka
  zgody nadawcy), automatyczny RTT w tle nie istnieje.
- Pisanie: w GUI pole „RTT — tekst na żywo” wysyła znaki podczas
  pisania (Enter zamyka linię), w terminalu `rtt <tekst>` pisze
  na żywo i zamyka linię. Stan: `rtt status`.
- Odbiorca i nadawca wyłączają w każdej chwili komendą
  `rtt wylacz` (też przycisk w GUI); wyłączenie zatrzymuje
  strumień natychmiast i czyści bieżący tekst. Nic nie idzie
  przed akceptacją połączenia ani do obcego — tylko
  friend+enabled z książki.
- Ramki mają numer sekwencji; odbiorca odtwarza kolejność
  i odrzuca duplikaty. Limity: chunk 32 znaki, linia 1000
  znaków, tempo 100 znaków/s. Historia RTT żyje tylko w sesji
  (maks. 100 linii) i znika przy rozłączeniu oraz `zgoda wylacz`.
  Telemetria widzi co najwyżej zdarzenie `rtt.frame`
  i przedział długości, bez treści. Awaria RTT nie zrywa
  rozmowy głosowej. Chatbot RTT nie dotyczy: bot odpowiada
  całościowo i zawsze jest oznaczony jako bot.
- Rdzenie Rust/Node/Kotlin mają ten sam interfejs RTT
  (`rtt.rs` / `rtt.js` / `Rtt.kt`) z tymi regułami; Android ma
  pole RTT w aplikacji i notatkę o systemowym RTT (nieprzetestowane
  na urządzeniu).

## Reguła swobodnego zarządzania połączeniem

Każdy użytkownik może sam **inicjować** połączenie i sam je **zakończyć**
w dowolnym momencie. Obowiązują stany:

| Stan | Znaczenie |
|---|---|
| `disabled` (domyślnie) | brak połączenia audio, mikrofon wyłączony |
| dzwonienie wychodzące | inicjator czeka na akceptację drugiej strony |
| dzwonienie przychodzące | słychać dzwoneczek, czekamy na decyzję |
| połączony | połączenie zaakceptowane, audio dozwolone (PTT) |
| `nie przeszkadzać` (DND) | jak `disabled`, ale przy połączeniu od znajomego nadal słychać dzwoneczek — ciszej i rzadziej |

Zasady:

- **Default = disabled** u wszystkich użytkowników: nikt nie jest połączony
  automatycznie i żadne audio nie płynie przed akceptacją.
- Wyjątek dzwoneczka: gdy znajomy inicjuje połączenie, osoba wywoływana
  słyszy dzwoneczek także w trybie „nie przeszkadzać” — i tylko dzwoneczek,
  bez głosu rozmówcy. Do dzwonka dołączona jest krótka informacja, kto
  próbuje się połączyć, np. „Połączenie przychodzące od: Jan Kowalski
  (jan). odbierz albo odrzuć.” Komunikat jest wypisywany w terminalu
  i — jeśli system ma syntezator mowy (`espeak-ng`/`espeak`, `say` albo
  Windows SAPI) — wypowiadany głosem przed dzwonkiem. Nazwa pochodzi
  wyłącznie z lokalnej książki adresowej. Wyłączenie głosu:
  `--no-voice-announcement`.
- Osoba wywoływana ma zawsze opcję **akceptacji** albo **odrzucenia**.
- Każda strona może zakończyć połączenie w każdym stanie; po zakończeniu,
  odrzuceniu albo 30 sekundach dzwonienia bez odpowiedzi obie strony
  wracają do stanu `disabled`.
- Reguła książki adresowej nadal obowiązuje: dzwonić może tylko znajomy.

Sterowanie w terminalu — litera albo krótka komenda-alias
(wypowiadana w myślach, wpisywana i potwierdzana Enterem; te same frazy
są gotowe pod przyszłe rozpoznawanie mowy z mikrofonu):

```text
c + Enter  /  polacz2user   inicjuj połączenie ze znajomym
a + Enter  /  odbierz       akceptuj połączenie przychodzące
r + Enter  /  odrzuć        odrzuć połączenie przychodzące
e + Enter  /  rozlacz       zakończ połączenie
d + Enter  /  dnd           włącz/wyłącz tryb "nie przeszkadzać"
Enter      /  nadaj         nadawanie PTT (tylko po akceptacji połączenia)
q + Enter  /  koniec        koniec programu
```

Aliasy działają też w wariantach: `polacz`, `zadzwon`, `akceptuj`,
`nie przeszkadzac`, `cisza`, `mow`, `ptt`. Komenda `wyjdz`
wychodzi z książki adresowej, a program kończy `koniec`. Wielkość liter,
polskie znaki i spacje nie mają znaczenia (`połącz 2 user` też zadziała).
Program nie czyta myśli — alias to nazwa komendy, którą wpisujesz albo
w przyszłości wypowiesz do mikrofonu.

Start od razu w DND albo z inicjacją połączenia:

```bash
python communicator.py --user jan --dnd
python communicator.py --user jan --call
```

## Profile głosu użytkowników (immutable default)

Komendy krótkie (`polacz2user`, `odbierz`, `odrzuć`, `rozlacz`, `dnd`,
`nadaj`, `koniec`) są przeznaczone do wypowiadania — docelowo rozpoznaje
je ASR (speech-to-text), a profil głosu pomaga ustalić, **kto** je
wypowiedział. TTS (text-to-speech) to odwrotny kierunek: program mówi
zapowiedź dzwonka głosem systemowym, nie sklonowanym głosem użytkownika.

Dla każdego użytkownika definiujemy niezmienny profil domyślny głosu,
np. dla Adama:

```text
set Adam.voice == {domyślny głos Adama}
```

W praktyce to plik `voice_profiles/adam.voice.json` z wektorem cech głosu
(embedding widmowy), hashem próbki i metadanymi, oznaczony
`immutable: true`. Próbkę pobieramy wyłącznie od samego użytkownika,
za jego zgodą — nagraną mikrofonem albo przekazaną jako własny plik WAV.
Nie pobieramy próbek głosu innych osób z sieci i nie klonujemy głosów.

```bash
# Adam musi istnieć w książce adresowej; nagraj jego próbkę (5 s komend)
python communicator.py --enroll-voice adam --record-voice-sample

# albo użyj własnego pliku WAV PCM16 przekazanego przez Adama
python communicator.py --enroll-voice adam --voice-sample probki/adam.wav

# lista profili i weryfikacja nowej próbki względem profilu domyślnego
python communicator.py --list-voice-profiles
python communicator.py --verify-voice adam --voice-sample probki/adam2.wav
```

Po enrollment w książce adresowej przy użytkowniku pojawia się
`"voice_profile": "adam.voice"`. Istniejącego profilu nie da się nadpisać
przypadkiem — wymaga to świadomej flagi `--replace-voice-profile`.
To prototyp identyfikacji mówcy, nie uwierzytelnianie biometryczne
o sile hasła: wynik weryfikacji traktuj jako wskazówkę, nie dowód.

## Docelowy przepływ rozmowy

1. **Nikt nieznajomy nie może do Ciebie mówić** w tym komunikatorze:
   połączenie tylko ze znajomym z książki adresowej, domyślnie `disabled`,
   audio dopiero po Twojej akceptacji. Pakiety od innych są odrzucane.
2. Przed połączeniem wypowiadasz komendę **`ksiazka`** — wchodzisz do
   książki adresowej i dopiero tam masz dostęp do komend `polacz`,
   `dodaj` (add_user), `usun` (remove_user) i `dodaj adres`
   (add_USER_network_id). Wyjście z książki komendą **`wyjdz`**.
   W książce myślisz/wypowiadasz/wpisujesz **`polacz bakita`**
   (działa też `zadzwon do bakita`) — Bakita
   dostaje powiadomienie w formie dzwoneczka z informacją, kto próbuje się
   połączyć, i wybiera: `odbierz` albo `odrzuć`.
3. Po akceptacji rozmawiacie: głosem przez mikrofon i słuchawkę (PTT)
   albo tekstem komendą **`powiedz <tekst>`** — rozmówca zobaczy tekst
   i usłyszy go przez TTS głosem systemowym albo domyślnym głosem
   nadawcy. Myśl jako tekst (`mysl <tekst>`) dzwoni do znajomego,
   czeka w kolejce na akceptację i po odebraniu rozmówca słyszy ją
   sklonowanym głosem nadawcy, kanałem V2K albo słuchawkami
   (sekcja „Myśli jako tekst i kanał głosu odbiorcy”).
4. Kończycie komendą **`rozlacz`** — obie strony wracają do `disabled`
   i tyle Was słyszeli.

Uczciwe ograniczenie: program nie czyta myśli i nie wyłącza głosów
słyszanych poza nim. Komendy wpisujesz w terminalu, a docelowo wypowiadasz
do mikrofonu (ASR). Blokada nieznajomych dotyczy połączeń w komunikatorze.

## Architektura

```text
Sygnalizacja: invite -> ringing (dzwoneczek) -> accept / reject / busy / end
Mikrofon -> PCM16 16 kHz -> (VAD) -> AES-256-GCM -> UDP   [tylko po akceptacji]
UDP -> kontrola książki adresowej -> AES-256-GCM -> replay protection
    -> jitter buffer -> słuchawka
```

## Instalacja

Wymagany Python 3.10+.

```bash
cd dyskretny-komunikator
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Na Linuksie może być też potrzebna biblioteka PortAudio, np. w Debianie/Ubuntu:

```bash
sudo apt install libportaudio2
```

## Sprawdzenie bez mikrofonu

```bash
python communicator.py --self-test
python -m unittest discover -s tests -v
```

## Rozmowa między dwoma komputerami

Najpierw skopiuj przykładową książkę adresową i wpisz w niej siebie oraz
znajomych (po obu stronach — każdy ma własną książkę, w której druga osoba
musi być oznaczona jako `friend`):

```bash
cp address_book.example.json address_book.json
python communicator.py --list-users
```

Obie osoby używają tego samego, długiego hasła dla swojej pary (min. 12 znaków;
lepiej zdanie z kilku słów). Jeśli w książce adresowej ustawisz
`passphrase_env`, hasło podajesz przez tę zmienną środowiskową:

```bash
export COMMUNICATOR_PASSPHRASE_JAN="dlugie haslo tylko dla mnie i Jana"
```

Komputer Armaniego, rozmowa ze znajomym Janem z książki adresowej:

```bash
python communicator.py --user jan --port 5005
```

Komputer Jana (w jego książce adresowej Armani też jest `friend`):

```bash
python communicator.py --user armani --port 5005
```

Próba połączenia z osobą spoza listy znajomych:

```bash
$ python communicator.py --user ewa
Brak połączenia: użytkownik 'ewa' nie jest oznaczony jako znajomy (relation=acquaintance).
```

Po uruchomieniu obie strony są w stanie `disabled`. Jedna osoba naciska
`c` + `Enter`, u drugiej gra dzwoneczek i decyduje: `a` + `Enter`
(akceptacja) albo `r` + `Enter` (odrzucenie). Po akceptacji `Enter`
włącza/wyłącza nadawanie PTT, a `e` + `Enter` kończy połączenie
z dowolnej strony.

Opcje przydatne przy słuchawce kostnej Bluetooth:

```bash
python communicator.py --list-devices
python communicator.py --user jan \
    --input-device 2 --output-device 5 --vad-threshold 600
```

Pamiętaj o zezwoleniu w zaporze systemowej na ruch UDP na wybranym porcie.
Prototyp jest przeznaczony do sieci lokalnej; nie wystawiaj portu bezpośrednio
do internetu.

## GUI na telefon (Termux + przeglądarka)

`gui.py` to lokalny serwer HTTP tylko ze stdlib (bez nowych zależności),
serwujący jedną stronę zoptymalizowaną pod telefon: lista książki
adresowej (nazwa, relacja, enabled, 🐕 dog_flag), przyciski
Połącz/Odbierz/Odrzuć/Rozłącz/DND, nadawanie PTT, status połączenia
i pole komendy tekstowej działające przez ten sam parser co terminal
(`parse_thought_command` + `BookMode`, więc np. najpierw `ksiazka`,
potem `polacz bakita`). Zasady bez zmian: łączyć się może tylko
friend+enabled, audio płynie dopiero po akceptacji, obcy nie ma wstępu.

W Termuxie, w katalogu repo:

```bash
python gui.py
```

Potem w przeglądarce telefonu otwórz `http://127.0.0.1:8765`.
Serwer słucha tylko na 127.0.0.1 — nie wystawiaj go na zewnątrz.
Opcje: `--port` (port GUI, domyślnie 8765), `--listen-port`
(port UDP sesji, domyślnie 5005), `--address-book`, `--passphrase`,
`--dnd` oraz `--user ID` — sesja ze znajomym tworzona od razu,
np. żeby odbierać połączenia przychodzące; bez `--user` sesja
powstaje przy pierwszym naciśnięciu Połącz.

## Wiadomości tekstowe

Prawdziwy czat tekstowy między znajomymi przez ten sam szyfrowany
kanał kontrolny (AES-256-GCM, pakiety `text`/`text_ack`). Wiadomość
nie wymaga połączenia głosowego i go nie otwiera — audio dalej płynie
tylko po akceptacji. Pisać może tylko friend+enabled z książki;
pakiety od obcych/wyłączonych są odrzucane jak przy połączeniach.
Odbiorca odsyła potwierdzenie dostarczenia, więc własna wiadomość
zmienia status z `wyslana` na `dostarczona`. Historia rozmowy jest
tylko w pamięci sesji (maks. 1000 znaków na wiadomość), antyspam
działa tak samo jak przy `powiedz`.

W GUI: przy znajomym w książce przycisk **💬 Napisz**, potem pole
wiadomości w sekcji „Wiadomości” (historia z nadawcą, czasem
i statusem). Komendą: `wiadomosc <tekst>` albo `napisz <tekst>`
do wybranego znajomego, ewentualnie `wiadomosc do bakita <tekst>`.
`powiedz <tekst>` bez zmian znaczy tekst mówiony (TTS/głos domyślny)
podczas zaakceptowanego połączenia.

Audio: jeśli dostępny jest `sounddevice`, GUI otwiera mikrofon
i głośnik tak jak `Communicator.run()`; bez niego działa
sygnalizacja i komendy, a status na stronie mówi wprost, że
dźwięku nie ma. Ctrl+C w Termuxie kończy GUI.

## WebRTC — rozmowy poza LAN (NAT, STUN/TURN użytkownika)

Transport `--transport webrtc` (`webrtc_transport.py`) do rozmów
poza siecią lokalną: ICE przechodzi przez NAT, a przy
symetrycznym NAT pomaga TURN. Zasady bez zmian: tylko znajomy
friend+enabled, sygnalizacja SDP/ICE istniejącym szyfrowanym
kanałem sesji tylko do tego znajomego i dopiero po akceptacji
połączenia, bramka zgody nadawcy i kanał odbiorcy obowiązują,
`zgoda wylacz` zamyka transport.

- **Żaden obcy serwer domyślnie.** STUN/TURN tylko takie, jakie
  użytkownik sam poda: `--stun-url stun:...`, `--turn-url turn:...`
  albo zmienne `COMMUNICATOR_STUN_URL`, `COMMUNICATOR_TURN_URL`,
  `COMMUNICATOR_TURN_USERNAME`, hasło tylko
  `COMMUNICATOR_TURN_CREDENTIAL`. Bez konfiguracji lista ICE jest
  pusta (tylko kandydaci host, czyli LAN). Sygnalizacja nie idzie
  przez żaden serwer domyślnie; własny serwer sygnalizacyjny
  użytkownika można zapisać w `COMMUNICATOR_SIGNALING_URL`.
- Prawdziwy stos to opcjonalna zależność **aiortc**
  (`pip install -r requirements-webrtc.txt`): kanał danych do
  tekstu/RTT i ścieżka audio PCM16 16 kHz. Bez aiortc transport
  zgłasza niedostępność z jasnym powodem, a komunikator działa
  jak dotychczas (UDP/Tor/Redis). Audio WebRTC idzie tylko przy
  połączonym peerze, bez cichego fallbacku na UDP.
- Rdzenie Rust/Node/Kotlin mają interfejs WebRTC z tymi regułami
  i fałszywym backendem do testów; prawdziwy stos tam wymaga
  zewnętrznej biblioteki (Node: przeglądarkowy
  `RTCPeerConnection` albo pakiet użytkownika, Kotlin:
  `org.webrtc`, Rust: crate) i jest uczciwie oznaczony jako
  niedostępny w rdzeniu. Szczegóły w README rdzeni.
- Nieprzetestowane: prawdziwe przejście przez NAT i TURN bez
  serwera użytkownika oraz rozmowa WebRTC dwóch urządzeń.

## Android (aplikacja na rdzeniu Kotlin)

Aplikacja `android/` na wspólnym rdzeniu Kotlin: książka
adresowa z zapisem lokalnym, dzwonek z akceptacją/odrzuceniem
(audio dopiero po akceptacji, domyślnie disabled), fizyczny
przycisk PTT (klawisz głośności i przycisk Bluetooth), audio
Bluetooth, Opus przez MediaCodec z fallbackiem PCM, pole RTT
na żywo, przełączniki zgody nadawcy i chatbota (bot oznaczony)
w UI. Budowa i szczegóły: `android/README.md`. APK debug zostało zbudowane ręcznie bez Gradle (962 KB,
  podpis debug, szczegóły w `android/README.md`), ale nie było
  instalowane ani testowane na urządzeniu; systemowe
RTT Androida (Telecom) jest tylko notatką/interfejsem na
przyszłość.

## Ograniczenia prototypu

- Kodek Opus jest zrobiony i domyślny (`--codec opus`, ok.
  24 kbit/s zamiast 256 kbit/s PCM), ale wymaga `opuslib` +
  libopus; bez biblioteki działa fallback PCM, a test kompresji
  Opusa jest wtedy pomijany (skip), nie zaliczony.
- Poza siecią lokalną działają: transport Tor (`--transport tor`,
  adres `.onion` znajomego; wymaga działającego Tora i usługi
  onion po stronie odbiorcy), WebRTC (`--transport webrtc`,
  opcjonalny aiortc, STUN/TURN tylko użytkownika; prawdziwe
  przejście przez NAT/TURN nieprzetestowane bez serwera
  użytkownika), a Redis daje prezencję i skrzynkę zaproszeń —
  Redis nie jest przekaźnikiem audio. Bezpośrednie UDP samo
  nie przechodzi przez NAT.
- Tożsamość nadawcy potwierdza sekret pary z parowania QR/X25519
  albo osobne `passphrase_env` dla pary; brak forward secrecy.
  Przy jednym haśle ogólnym dla wszystkich znajomych każdy z nich
  mógłby podszyć się pod innego — dlatego zalecany jest sekret
  pary z parowania QR albo osobne `passphrase_env`.
- Metadane (adresy IP, czasy i rozmiary pakietów) są widoczne dla
  sieci; transport Tor ukrywa adresy IP obu stron.
- Android `android/` na rdzeniu Kotlin ma w kodzie książkę,
  dzwonek z akceptacją, fizyczny PTT, audio Bluetooth, Opus
  i RTT, APK debug zbudowane ręcznie, ale nietestowane na urządzeniu;
  systemowe
  RTT Androida to tylko notatka na przyszłość.

## Następne kroki

Lista planów jest pusta w kodzie: Opus, parowanie QR/X25519,
RTT, WebRTC i Android są wdrożone. Zostają tylko weryfikacje
na prawdziwym sprzęcie i serwerach użytkownika, których nie da
się zrobić w tym środowisku: rozmowa WebRTC przez prawdziwy
NAT/TURN użytkownika, zbudowane APK przetestowane na telefonie
i systemowe RTT Androida.

## Domyślny głos użytkownika (Fish Audio)

Biblioteka `voice_clone.py` dodaje domyślny głos każdego użytkownika:

- Komenda **`nagraj probke glosu`** jednorazowo aktywuje nagranie próbki
  (ok. 20 s, program pokazuje tekst do przeczytania). Próbka staje się
  domyślnym głosem użytkownika, np.
  `set Armani.voice == {domyślny głos: Armani}`.
- **Domyślnego głosu nie można zmienić.** Drugie nagranie dla tego
  samego użytkownika jest odrzucane jeszcze przed nagraniem.
- Każdy użytkownik nagrywa próbkę sam, na własnym urządzeniu i za
  własną zgodą. Program nie pobiera próbek od innych użytkowników
  i nie wysyła próbki do rozmówcy.
- Komenda `powiedz <tekst>` syntezuje zdanie domyślnym głosem nadawcy
  przez Fish Audio (model `s3-pro-free`) i nadaje audio zaszyfrowanym
  kanałem; rozmówca słyszy głos nadawcy, a nie głos systemowy.
  Bez próbki albo bez klucza działa dawny tryb: tekst + TTS systemowy.
- Klucz API: zmienna środowiskowa `FISH_API_KEY` (konto fish.audio,
  sekcja API Keys). Do dekodowania audio na PCM potrzebny jest `ffmpeg`.
- Próbki leżą w `voice_samples/` i są wykluczone z gita oraz paczek
  jako dane biometryczne. Lista: `--list-default-voices`,
  nagranie z CLI: `--record-default-voice`.

### Alternatywa offline: phoonnx

Pakiet **phoonnx** w wersji alfa **13.4.1a1** klonuje mówcę
z nagrania referencyjnego i działa bez sieci (po pobraniu głosów/modeli),
więc jest kandydatem na lokalny zamiennik Fish Audio dla domyślnego
głosu użytkownika. Instalacja wersji alfa:

```bash
pip install --pre phoonnx
```

Zasady zgody bez zmian: klonujemy wyłącznie własną próbkę użytkownika,
nagraną przez niego samego na jego urządzeniu. phoonnx nie jest jeszcze
podpięty pod komunikator — to notatka do ewentualnej integracji.

## Piper TTS: model sklonowanego głosu, synteza lokalna

Tak, Piper przydaje się do tego kodu — jako **pierwszy tor
syntezy myśli i `powiedz`**, bo modelem Pipera jest
**sklonowany głos nadawcy**: prywatny plik `.onnx` +
`.onnx.json` wytrenowany z własnej próbki/nagrań użytkownika,
za jego zgodą, zgodnie z zasadą niezmiennej domyślnej próbki.
Synteza odbywa się lokalnie u nadawcy, offline i prywatnie,
bez chmury i bez klucza API; do odbiorcy leci gotowe audio
zaszyfrowanym kanałem, jak przy Fish Audio. Moduł:
`piper_tts.py`.

Kolejność syntezy (`--tts`, domyślnie `auto`, też zmienna
`COMMUNICATOR_TTS`):

1. **Piper-klon** — lokalny Piper z modelem sklonowanego
   głosu nadawcy (offline).
2. **Fish Audio** — klon w chmurze z jednorazowej próbki.
3. **TTS systemowy** — tekst, który odbiorca usłyszy głosem
   systemowym (espeak-ng/say/SAPI).
4. **Sam tekst**, gdy nie ma żadnego TTS.

`--tts piper` pomija chmurę (Piper, potem system/tekst),
`--tts system` pomija Piper i Fish. Błąd albo timeout Pipera
kończy się fallbackiem, nie wywrotką połączenia. Reguły bez
zmian: tylko znajomy z książki, audio dopiero po akceptacji,
kanał odbiorcy wyłączalny. Telemetria widzi tryb
`piper_cloned_voice`, bez treści tekstu.

Model głosu jest **prywatny** (dane biometryczne jak próbka):
nigdy w repo, zipie ani paczkach, ścieżka tylko
w konfiguracji użytkownika. `.gitignore` obejmuje `*.onnx`,
`*.onnx.json` i katalogi `voice_models/`, `piper_models/`,
`models/`. Każdy użytkownik ma własny model ze swojej
próbki; model innego użytkownika nie jest pobierany ani
używany. Kod niczego nie pobiera z sieci.

Konfiguracja (flagi albo zmienne środowiskowe):

```sh
pip install -r requirements-piper.txt   # opcjonalnie: piper-tts
export COMMUNICATOR_PIPER_MODEL=$HOME/voice_models/armani-klon.onnx
python communicator.py --user bakita --tts auto
# albo: --piper-model ~/voice_models/armani-klon.onnx
# binarka spoza PATH: --piper-bin /sciezka/piper
#                     albo COMMUNICATOR_PIPER_BIN
```

Bez binarki albo bez modelu backend jest niedostępny
i komunikator działa jak dotychczas (Fish/system/tekst).

Uczciwe ograniczenie — **trening modelu**: ten kod przyjmuje
gotowy model Pipera i syntetyzuje nim lokalnie. Samo
wytrenowanie modelu (piper-train) nie dzieje się w tym kodzie
i **nie jest jedną próbką 20 s** jak instant cloning
w Fish Audio. Realnie trzeba: własnych nagrań głosu
z transkrypcjami (zestaw treningowy, nie jedna próbka),
treningu poza telefonem (komputer/GPU, projekt
OHF-Voice/piper1-gpl, dawniej rhasspy/piper) i wgrania wyniku
`.onnx` + `.onnx.json` lokalnie na urządzenie. Nie obiecujemy
jakości klonu ani treningu na telefonie (G54). Gotowy polski
model z katalogu (np. `pl_PL-gosia-medium` albo
`pl_PL-darkman-medium` z repozytorium `rhasspy/piper-voices`
na Hugging Face) nadaje się tylko do **testów toru**
i wyraźnie **nie jest sklonowanym głosem użytkownika**.

Instalacja Pipera: pakiet PyPI `piper-tts`
(`requirements-piper.txt`, wersja 1.9.2; koła na
Windows/macOS/Linux glibc, brak koła na Androida/Termuxa)
albo binarka z projektu Piper.

**Backend binarny pod Androida/Termuxa (sherpa-onnx).**
Oryginalna binarka piper nie istnieje pod Androida, a
binarka Linux glibc arm64 nie ruszy na Androidzie. Gotowe
binaria pod Termuxa aarch64 ma sherpa-onnx (k2-fsa,
Apache-2.0): pakiet
`sherpa-onnx-v1.13.8-android-aarch64-termux-static.tar.bz2`
z oficjalnych wydań GitHub zawiera
`bin/sherpa-onnx-offline-tts`, który syntetyzuje modele
Piper VITS offline z `tokens.txt` i katalogiem
`espeak-ng-data`. Wersja v1.13.8 jest celowa: sherpa-onnx
v2.x usunął espeak-ng, a model Pipera potrzebuje jego
fonemizacji. Instalator `scripts/piper-android.py`
pobiera pakiet i `espeak-ng-data.tar.bz2` z oficjalnych
wydań k2-fsa do katalogu użytkownika poza repo
(`~/.local/share/komunikator/sherpa-onnx`), przygotowuje
kopię prywatnego modelu dla sherpa-onnx (metadane w kopii
`.sherpa.onnx` + `tokens.txt` z `.onnx.json`, oryginał bez
zmian) i testuje syntezę do WAV. Żadnych modeli głosu nie
pobiera. Na G54 w Termuxie:

```sh
python3 scripts/piper-android.py --dry-run
python3 scripts/piper-android.py --model $HOME/voice_models/armani-klon.onnx
export COMMUNICATOR_PIPER_BACKEND=sherpa
export COMMUNICATOR_SHERPA_BIN=$HOME/.local/share/komunikator/sherpa-onnx/bin/sherpa-onnx-offline-tts
export COMMUNICATOR_ESPEAK_DATA_DIR=$HOME/.local/share/komunikator/sherpa-onnx/espeak-ng-data
export COMMUNICATOR_PIPER_MODEL=$HOME/voice_models/armani-klon.sherpa.onnx
export COMMUNICATOR_PIPER_TOKENS=$HOME/voice_models/tokens.txt
python communicator.py --user bakita --tts piper
```

Backend wybiera się flagą `--piper-backend auto|piper|sherpa`
albo zmienną `COMMUNICATOR_PIPER_BACKEND`; w trybie `auto`
bez binarki piper komunikator sam bierze sherpa-onnx z PATH
albo katalogu instalatora. Kolejność syntezy i reguły bez
zmian. Uczciwie: tutaj przetestowano fałszywą binarkę
sherpa-onnx, przygotowanie modelu i dry-run instalatora;
prawdziwa binarka na G54 i jakość klonu nie są jeszcze
przetestowane. Bez binarki tor spada na Fish/system/tekst.

## Myśli jako tekst i kanał głosu odbiorcy (V2K / słuchawki)

Przepływ opisany przez Armaniego: użytkownik coś myśli, komunikator
odbiera myśli w formie tekstowej, w TTS zostaje podłożony profil
głosu (sklonowany, ustalony dla każdego użytkownika) i w takiej
formie zostaje nawiązana komunikacja z użytkownikiem, który
odbierze połączenie. Komunikacja z innym użytkownikiem też
następuje w sposób V2K lub podobnie działającym systemie.

Jak to działa w kodzie (`thought_voice.py`, `voice_delivery.py`):

1. **Źródło myśli** (`ThoughtSource`) oddaje gotowy tekst myśli.
   Implementacje: wpisywana ręcznie (komenda `mysl <tekst>`, też
   `thought`, działa w terminalu i w polu komendy GUI), z pliku
   (`FileThoughtSource`, jedna myśl na linię, dopisywane linie)
   oraz miejsce na przyszłe zewnętrzne źródło, np. BCI
   (`ExternalThoughtSource`, backend podłączany jako callback).
2. **Walidacja i antyspam**: pusty tekst i tekst dłuższy niż
   1000 znaków (jak wiadomości tekstowe) są odrzucane.
3. **Połączenie**: myśl idzie tylko do friend+enabled z książki.
   Bez aktywnego połączenia myśl sama inicjuje dzwonienie do
   wybranego znajomego i czeka w kolejce (limit 20 myśli, timeout
   120 s) na odebranie połączenia przez odbiorcę. Przed
   akceptacją nie płynie żadne audio; odrzucenie, rozłączenie
   albo timeout czyszczą kolejkę i myśli nie są wysyłane.
4. **Głos nadawcy**: po akceptacji tekst jest syntezowany
   sklonowanym głosem nadawcy, w kolejności: lokalny Piper
   z modelem sklonowanego głosu (offline, patrz sekcja Piper
   TTS) -> Fish Audio (tylko własna próbka za zgodą; próbka
   nigdy nie leci do odbiorcy) -> tekst, który odbiorca
   usłyszy systemowym TTS, a bez TTS zobaczy jako tekst.
   Błąd syntezy też kończy się tekstem.
5. **Kanał odbiorcy** (`VoiceDeliveryChannel`): głos dociera do
   odbiorcy kanałem V2K (voice-to-skull) lub podobnie działającym
   systemem albo słuchawkami/głośnikiem. Wybór kanału to
   konfiguracja użytkownika (`--voice-delivery headphones|v2k`,
   domyślnie słuchawki; w trakcie rozmowy komenda
   `kanal sluchawki` / `kanal v2k`). Odbiorca może kanał wyłączyć
   lub wyciszyć w każdej chwili komendą `kanal wycisz`
   (ponownie: `kanal wlacz`) — wyłączony kanał blokuje
   dostarczenie głosu, bez cichego fallbacku.

Uczciwe ograniczenia: prototyp **nie czyta myśli** — odbiera tekst
z podłączonego źródła, a prawdziwe źródło myśli nie istnieje w tym
kodzie. Kod **nie zawiera prawdziwego nadajnika V2K** i nie
twierdzi, że taki istnieje w prototypie: kanał `v2k` to interfejs
pod przyszły zewnętrzny backend, a bez podłączonego backendu głos
automatycznie wraca na słuchawki/głośnik, które działają już dziś
przez odtwarzanie audio. Reguły bez zmian także dla kanału V2K:
tylko znajomy z książki, dostarczenie dopiero po akceptacji
połączenia przez odbiorcę, odbiorca może kanał wyłączyć w każdej
chwili.

## Port Rust (katalog rust/)

Rdzeń komunikatora przeportowany z Pythona na Rust w osobnym
katalogu [`rust/`](rust/README.md): książka adresowa
(friend+enabled), maszyna stanów sesji z audio dopiero po
akceptacji, wiadomości tekstowe tylko do znajomych, przepływ
myśli (tekst → głos nadawcy → kanał V2K/słuchawki wyłączalny
przez odbiorcę) i komendy CLI (`zadzwon`, `rozlacz`, `mysl`,
`wiadomosc`, `ksiazka`, `kanal`). Tylko biblioteka standardowa,
zero zależności — `cd rust && cargo test --offline`. Kryptografia
sieciowa (AES-GCM, X25519), transport UDP/Tor/Redis, audio
sprzętowe, GUI i Android nie są jeszcze przeportowane; lista
przeportowane/nieprzeportowane jest w
[`rust/README.md`](rust/README.md).

## Node.js (katalog node/) i tłumaczenia między Pythonem, Node, Rustem i Kotlinem

Rdzeń komunikatora w Node.js w osobnym katalogu
[`node/`](node/README.md): książka adresowa (friend+enabled),
reguła ID (adres sieciowy podstawowy, telefon alternatywny,
katalog typów ID z pagerem/capcode), maszyna stanów sesji
z audio dopiero po akceptacji, przepływ myśli, kanał
V2K/słuchawki wyłączalny przez odbiorcę, klient XCAP i komendy
CLI (`zadzwon`, `rozlacz`, `mysl`, `wiadomosc`, `ksiazka`,
`kanal`). Zero zależności zewnętrznych, Node >= 18:

```sh
cd node && node --test        # testy rdzenia
node src/main.js ksiazka      # CLI demo
# na telefonie w Termuxie: pkg install nodejs
```

Tabele tłumaczeń Py2node, Node2py, Rust2node i Node2rust są
w [`node/README.md`](node/README.md), a Py2rust i Rust2py
w [`rust/README.md`](rust/README.md). Kryptografia sieciowa
(AES-GCM, X25519), transport UDP/Tor/Redis, GUI, ASR, prawdziwe
backendy Fish/Piper, audio sprzętowe/Opus i Przypał nie są
przeportowane do Node. Katalog `js/` z telemetrią
OpenTelemetry GUI zostaje osobno.
## Kotlin (katalog kotlin/) i aplikacja Android

Czwarty język rdzenia: czysty Kotlin/JVM w osobnym katalogu
[`kotlin/`](kotlin/README.md), zero zależności, bez Gradle
(sama kompilacja `kotlinc`). Po co: natywna aplikacja Android
bez Termuxa — ten sam rdzeń (książka friend+enabled, reguła ID
z katalogiem 41 typów, sesja z audio po akceptacji, przepływ
myśli, kanał V2K/słuchawki wyłączalny przez odbiorcę, klient
XCAP, telemetria z białą listą, komendy CLI) działa na JVM
i jest współdzielony z aplikacją `android/` przez `sourceSets`
w `android/app/build.gradle` (wyłączone tylko CLI demo `Main.kt`
i `XcapHttp.kt`, bo `java.net.http` nie istnieje na Androidzie).
Aplikacja `android/` korzysta z książki i sesji rdzenia:
książka z zapisem lokalnym, dzwonek z akceptacją, fizyczny
przycisk PTT, obsługa audio Bluetooth, Opus, RTT, zgoda
nadawcy i chatbot w UI są w kodzie; budowa APK wymaga
Android Studio/SDK, a APK debug zbudowane ręcznie jest nietestowane na
urządzeniu (szczegóły: `android/README.md`). Rdzenie Rust/Node/Kotlin
mają też RTT i interfejs WebRTC z regułami Pythona.

```sh
cd kotlin && ./run-tests.sh   # testy rdzenia (bez JUnit)
./build.sh                    # CLI demo do build/komunikator-kotlin.jar
java -Dfile.encoding=UTF-8 -jar build/komunikator-kotlin.jar ksiazka
# na telefonie w Termuxie: pkg install kotlin openjdk-17
```

Tabele Kotlin2py, Py2kotlin, Kotlin2rust, Rust2kotlin,
Kotlin2node i Node2kotlin są w
[`kotlin/README.md`](kotlin/README.md). Kryptografia sieciowa,
transport UDP/Tor/Redis, GUI, ASR, prawdziwe backendy
Fish/Piper/sherpa, audio sprzętowe/Opus i Przypał nie są
przeportowane do rdzenia Kotlina.

### Tłumaczenia rdzenia we wszystkich kierunkach

Rdzeń komunikatora istnieje w czterech językach (Python
w roocie repo, `node/`, `rust/`, `kotlin/`) i tłumaczenia
działają w obie strony między każdą parą — dwanaście kierunków:

| Kierunek | Skąd → dokąd | Gdzie tabela | Status rdzenia |
|---|---|---|---|
| Py2node | Python → Node | [`node/README.md`](node/README.md) | książka, ID 41 typów, sesja, myśli, kanał, XCAP, telemetria, CLI |
| Node2py | Node → Python | [`node/README.md`](node/README.md) | Python ma cały rdzeń Node i więcej |
| Rust2node | Rust → Node | [`node/README.md`](node/README.md) | moduł w moduł, te same reguły |
| Node2rust | Node → Rust | [`node/README.md`](node/README.md) | moduł w moduł; XCAP w Rust bez transportu HTTP |
| Py2rust | Python → Rust | [`rust/README.md`](rust/README.md) | książka, ID 41 typów, sesja, myśli, kanał, XCAP, telemetria, CLI |
| Rust2py | Rust → Python | [`rust/README.md`](rust/README.md) | Python ma cały rdzeń Rust i więcej |
| Kotlin2py | Kotlin → Python | [`kotlin/README.md`](kotlin/README.md) | Python ma cały rdzeń Kotlina i więcej |
| Py2kotlin | Python → Kotlin | [`kotlin/README.md`](kotlin/README.md) | książka, ID 41 typów, sesja, myśli, kanał, XCAP, telemetria, CLI |
| Kotlin2rust | Kotlin → Rust | [`kotlin/README.md`](kotlin/README.md) | moduł w moduł; XCAP w Rust bez transportu HTTP |
| Rust2kotlin | Rust → Kotlin | [`kotlin/README.md`](kotlin/README.md) | moduł w moduł, te same reguły |
| Kotlin2node | Kotlin → Node | [`kotlin/README.md`](kotlin/README.md) | moduł w moduł; XCAP Node async, Kotlin synchroniczny |
| Node2kotlin | Node → Kotlin | [`kotlin/README.md`](kotlin/README.md) | moduł w moduł, te same reguły |

Parzystość rdzenia (2026-12-23): książka friend+enabled, reguła
ID (adres sieciowy podstawowy jak pager, telefon alternatywny,
katalog 41 typów z tą samą walidacją), sesja z audio po
akceptacji, przepływ myśli z kolejką i kanałem V2K/słuchawki
wyłączalnym przez odbiorcę, wiadomości tekstowe do znajomych,
komendy CLI, klient XCAP, telemetria z białą listą, bramka
zgody nadawcy i oznaczony kontakt-bot chatbota są we
wszystkich czterech językach. Poza rdzeniem i nieprzeportowane
do Node/Rust/Kotlina: kryptografia sieciowa (AES-GCM, X25519), transport
UDP/Tor/Redis, GUI, ASR, prawdziwe backendy Fish/Piper,
audio sprzętowe/Opus, Przypał oraz eksporter OTLP telemetrii
i transport HTTP XCAP w Rust (bez crates). To nie jest
parzystość 1:1 całego Pythona.



## XCAP (RFC 4825, domyślnie wyłączone)

XCAP służy w IMS/SIP do trzymania na serwerze list kontaktów
(resource-lists), reguł autoryzacji prezencji (pres-rules)
i ustawień użytkownika, edytowanych przez HTTP/XML. Moduł
`xcap.py` (odpowiednik `node/src/xcap.js`) to klient XCAP
z transportem wstrzykiwanym: implementacja pamięciowa do testów
i HTTP (urllib w Pythonie, wbudowany fetch w Node), bez nowych
zależności. Operacje: pobranie/zapis listy kontaktów
(resource-lists XML), pobranie/zapis reguł prezencji mapowanych
na friend+enabled z książki (allow tylko aktywny znajomy, obcy
odrzucany także przy serwerowym allow), ETag/If-Match
z konfliktem 412 zgłaszanym jako błąd. Adres użytkownika XCAP
jest też typem ID w katalogu: `xcap:armani@example.org`.

Domyślnie wyłączone: bez świadomej konfiguracji
(`COMMUNICATOR_XCAP_URL` + `COMMUNICATOR_XCAP_USER` albo
parametry klienta) nic nie jest wysyłane i nie ma synchronizacji
w tle; serwer XCAP to tylko ten, który użytkownik sam wskaże,
a lista kontaktów leci dopiero przy jawnym zapisie. Numer
telefonu i ID nie trafiają do telemetrii. Uczciwie: prawdziwy
serwer IMS/XCAP jest nieprzetestowany — testy działają na
transporcie pamięciowym/fałszywym. W Rust klient XCAP działa na transporcie pamięciowym
(`rust/src/xcap.rs`); transport HTTP bez crates jest
nieprzeportowany.

## Telemetria OpenTelemetry (Python i JS, domyślnie wyłączona)

Opcjonalna instrumentacja OpenTelemetry: w Pythonie moduł
`telemetry.py`, w stronie GUI moduł `js/telemetry.js`
(opentelemetry.js, katalog [`js/`](js/README.md)). Komunikator
działa bez tych bibliotek jak dotychczas — import jest opcjonalny,
a brak pakietów kończy się tylko komunikatem.

Włączenie jest świadome i domyślnie wyłączone:

```sh
pip install -r requirements-telemetry.txt   # tylko gdy włączasz
python communicator.py --telemetry          # eksporter konsolowy, lokalny
COMMUNICATOR_TELEMETRY=1 python gui.py       # albo zmienna środowiskowa
# eksporter sieciowy OTLP tylko na Twój endpoint:
python communicator.py --telemetry --telemetry-exporter otlp \
    --telemetry-endpoint http://127.0.0.1:4318
```

Strona GUI: `http://127.0.0.1:8765/?telemetry=1` (konsola
przeglądarki), a z `telemetryExporter=otlp` i
`telemetryEndpoint=...` tylko na endpoint podany przez Ciebie.
Bez parametru strona działa jak dotychczas, także offline.

Zbierane są tylko typy zdarzeń i wyniki jako spany oraz licznik
`communicator.events`: dzwonienie, akceptacja/odrzucenie,
rozłączenie, myśl od kolejki do dostarczenia, synteza głosu,
kanał dostarczenia (sluchawki/v2k/wyciszony), wiadomość
tekstowa. Zasada prywatności jest bezwzględna: w telemetrii
**nie ma treści myśli ani wiadomości, próbek głosu, nazw ani
identyfikatorów kontaktów, adresów IP ani identyfikatorów
urządzeń** — tylko typ zdarzenia, wynik (ok/odrzucone/timeout),
kanał, tryb syntezy, źródło myśli, przedział długości tekstu,
czasy i liczniki. Egzekwuje to biała lista atrybutów w
`telemetry.py` i `js/telemetry.js`: nieznany klucz albo wartość
spoza dozwolonego zbioru jest odrzucana, więc treść nie ma jak
trafić do spana. Sam endpoint bez włączenia niczego nie wysyła.

## Antyspam: kick za powtarzanie słowa

Program analizuje napisane słowa z wiadomości `powiedz` (oraz słowa
powiedziane na głos, gdy przyszłe rozpoznawanie mowy przekaże je przez
`feed_spoken_words()`):

- Jeśli ten sam użytkownik powie/napisze **to samo słowo 3 razy
  w ciągu 3 minut**, jest **kickowany z połączenia**: połączenie się
  kończy, a przez kolejne 3 minuty jego próby połączenia są odrzucane
  (busy) bez dzwonka.
- Słowa są normalizowane (wielkość liter, polskie znaki i interpunkcja
  nie mają znaczenia), licznik każdego użytkownika jest osobny,
  a powtórzenia starsze niż okno czasu nie sumują się.
- Własne wiadomości też są analizowane: spamująca wiadomość jest
  blokowana przed wysłaniem.
- Ustawienia: `--spam-limit` (domyślnie 3, `0` wyłącza antyspam),
  `--spam-window-seconds` (domyślnie 180), `--spam-kick-seconds`
  (domyślnie 180). Uwaga: limit 3 jest ostry — w normalnej rozmowie
  słowo takie jak „nie” łatwo powtórzyć 3 razy w 3 minuty.
- Frazy szczególnie uwzględnione w antyspamie (`WATCHED_PHRASES`):
  `dokładnie`, `skurwysyn`, `*paweł*`, `*nie ma pieniędzy*`,
  `*nie wierzę*`, `przypał*`, `*dziwk*`. Gwiazdka to wildcard
  (`*paweł*` = słowo zawierające „pawel”, `przypał*` = słowo
  zaczynające się od „przypal”, `*dziwk*` = słowo zawierające
  „dziwk”), a frazy wielowyrazowe są wykrywane jako całość.
  Każde wystąpienie takiej frazy liczy się do limitu tak samo jak
  powtórzenie słowa: 3 wystąpienia w ciągu 3 minut = kick.

## Definicje zbiorcze: wszyscy i nikt

- **`all` = wszyscy**: wszyscy aktywni znajomi z książki adresowej
  (`relation="friend"`, `enabled=true`). Kontakty i zablokowani nie
  są uwzględniani — reguła połączeń tylko ze znajomymi obowiązuje dalej.
- **`noone` = nikt**: pusty zbiór, brak połączenia z kimkolwiek.
- Użycie: `--user all`, `--user noone` oraz komendy `polacz all`
  i `polacz noone` (także `zadzwon do all`).
- `polacz all` dzwoni **kolejno** do każdego znajomego: po odrzuceniu,
  zajętości, braku odpowiedzi albo zakończeniu rozmowy przez drugą
  stronę program przechodzi do następnego. Komenda `rozlacz`
  przerywa całą kolejkę.
- `all` i `noone` to zarezerwowane identyfikatory: nie można dodać
  użytkownika o takim id.

## Kodek Opus, komendy głosowe, parowanie QR, Android

- **Opus** (`--codec opus`, domyślnie): ramka 640 B PCM kompresowana do
  ok. 46 B (~24 kbit/s); wymaga `opuslib` + libopus, bez niego działa PCM.
- **Komendy głosowe** (`--asr`): rozpoznawanie mowy Vosk offline (model
  polski w `VOSK_MODEL_DIR`); rozpoznany tekst idzie do tego samego
  parsera co komendy wpisywane, a głos mówcy jest weryfikowany względem
  profilu domyślnego głosu właściciela.
- **Parowanie QR/X25519**: `--pairing-code` pokazuje własny kod QR,
  `--pair KOD` dodaje znajomego i wylicza wspólny sekret pary zamiast
  ręcznego hasła. Klucz prywatny: `pairing_key.json` (poza gitem).
- **Android**: aplikacja w `android/` (książka, dzwonek
  z akceptacją, fizyczny PTT, audio Bluetooth, Opus, RTT, zgoda
  i chatbot w UI), budowa w Android Studio; APK nieprzetestowane
  na urządzeniu.

## Reguła transport-tor

Przy `--transport tor` ruch komunikatora idzie przez sieć **Tor**
zamiast bezpośredniego UDP:

- UDP nie przechodzi przez Tor, więc pakiety idą połączeniem TCP przez
  lokalny proxy SOCKS5 Tora (`127.0.0.1:9050`) do adresu `.onion`
  znajomego, z prefiksem długości ramki (`tor_transport.py`),
- szyfrowanie AES-256-GCM, reguła tylko-znajomy, dzwonek i akceptacja
  działają tak samo; Tor dokłada ukrycie adresów IP obu stron,
- wymaga działającego Tora (Tor Browser albo usługa `tor`) i usługi
  onion po stronie odbiorcy wskazującej na port komunikatora,
- `--transport tor` jest podpięty pod sesję: wysyłka idzie przez
  SOCKS5 do adresu `.onion` znajomego z książki, odbiór nasłuchuje
  na lokalnym porcie TCP usługi onion.

> **Uwaga o Stem:** biblioteka Stem do sterowania Torem jest w większości
> bez opieki („mostly unmaintained”), a jej najnowsza wersja 1.8.1 wyszła
> we wrześniu 2022 roku. Przy nowej funkcji sterowania Torem w komunikatorze
> traktuj więc Stem jako zależność do wymiany, nie fundament. Obecny
> transport-tor nie używa Stem — łączy się bezpośrednio przez SOCKS5.

## Sygnalizacja Redis (presence + skrzynka zaproszeń)

`redis_signaling.py` dokłada do komunikatora pomysły z Redisa/PSYNC:

- **presence z TTL** (`presence:<user>`, 30 s): przed dzwonieniem widać,
  czy znajomy jest online; klucz sam wygasa po rozłączeniu,
- **skrzynka zaproszeń na Streamach** (`invite:<user>`) z potwierdzeniem
  odbioru ACK: zaproszenie czeka na odbiorcę także offline, jak backlog
  w częściowej resynchronizacji PSYNC, i znika dopiero po ACK,
- włączenie: `--redis-url redis://127.0.0.1:6379/0` (pakiet `redis`,
  `pip install redis`); sesja co 10 s odświeża presence, przy
  dzwonieniu pokazuje, czy znajomy jest online, i zostawia zaproszenie
  w jego skrzynce, a co 2 s sprawdza własną skrzynkę — zaproszenie
  dzwoni tylko od wybranego znajomego z książki (obcy jest odrzucany
  i potwierdzany ACK), audio dalej dopiero po akceptacji; gdy Redis
  jest niedostępny, sesja działa dalej bez sygnalizacji,
- bez serwera moduł działa na odpowiedniku w pamięci (testy/jeden proces),
- Redis widzi tylko metadane sygnalizacji; audio i treść dalej szyfruje
  AES-256-GCM, więc najlepiej stawiać własny Redis.

## Wprowadzone technologie

### Offline Protocol 0.35 — pozycja bez kolejki (`offline_heartbeat.py`)

Wprowadzone. Heartbeat lokalizacji jest wysyłany **raz** po żywym łączu
Bluetooth LE albo Wi-Fi Direct (`ephemeral: true`): bez outboxa,
ponawiania i kopii u relaya, więc stara pozycja nie zalega za nowszą,
a bez żywego łącza wysyłka po prostu się nie udaje (`LinkUnavailable`
po dokładnie jednej próbie) i nic nie czeka w kolejce. Pozycję
udostępnia tylko sam użytkownik, za jego zgodą (`consent=True`), i tylko
znajomemu z książki adresowej. Odbiorca przyjmuje heartbeat tylko od
znajomego, nie zapisuje pozycji (ulotna, świeżość 30 s) i od razu ocenia
alert Przypała: psy szczekają dla oznaczonego flagą psów od jego
dystansu powiadomienia do 0 m, głośniej przy zbliżaniu, z kierunku
nadejścia (panorama stereo); wyciszenie działa zawsze, DND tylko ścisza.

### livekit-plugins-moses 0.2.0 — rozpoznawanie mowy po polsku (`moses_stt.py`)

Wprowadzone jako silnik ASR do wyboru: `--asr-engine moses`
(domyślnie `--asr` = Vosk offline). Rozpoznawanie ustawione na polski
parametrem `language="pl"`; krótkie wypowiedzi rozpoznane najpierw jako
angielskie są dekodowane ponownie po polsku — przydatne przy krótkich
komendach typu „rozlacz”. Rozpoznany tekst trafia do tego samego parsera
komend co wpisywany i wykonuje się tak samo (ksiazka, polacz, rozlacz,
oznacz...). Uwaga: to usługa hostowana (w Niemczech, wymaga klucza API
`MOSES_API_KEY`, pakietu `livekit-plugins-moses` i sieci), w
przeciwieństwie do offline'owego Voska; bez pakietu/klucza program
zgłasza niedostępność i działa dalej na komendach wpisywanych.

### HarmoChrono — izolacja głosu na żywo (`harmochrono_isolator.py`)

Wprowadzone: `--voice-isolator`. Strumieniowy izolator głosu 16/48 kHz
działający lokalnie na CPU (czysty ONNX, bez PyTorcha i bez chmury),
tłumiący głosy osób postronnych, pogłos i hałas ulicy. Czyści dźwięk
z mikrofonu przed rozpoznawaniem komend (STT), VAD i nadawaniem PTT.
Instalacja: `pip install harmochrono` (albo wtyczka
`livekit-plugins-harmochrono`); bez pakietu dźwięk przechodzi bez zmian
i program o tym informuje. Uwaga: model wybiera mowę na pierwszym
planie na podstawie wskazówek akustycznych — nie uwierzytelnia mówcy
i nie gwarantuje, że zachowa konkretny głos, więc weryfikacja profilu
głosu właściciela nadal jest potrzebna. Kod/wtyczka Apache-2.0, wagi
modelu CC-BY-NC-SA-4.0 (badania/użytek niekomercyjny).
