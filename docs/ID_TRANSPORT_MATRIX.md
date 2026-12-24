# Katalog ID i automatyczny dobór transportu

## Zasada działania

Wybór typu ID w formularzu kontaktu lub danych własnych dobiera profil systemu i pokazuje go pod listą. Profil rozróżnia:
- **wbudowany** — istniejący transport aplikacji;
- **odkrywanie** — identyfikator pomaga znaleźć urządzenie, ale sam nie kieruje wiadomości;
- **adapter Android** — istnieje API systemowe, ale adapter aplikacji wymaga implementacji;
- **bramka/sprzęt** — potrzebny jest zewnętrzny serwer, gateway, radio lub czytnik;
- **tylko metadane / ograniczony** — ID nie jest adresem do wysyłania wiadomości;
- **sterowanie** — protokół do konfiguracji lub mediów, nie do czatu;
- **zablokowany** — niebezpieczny protokół legacy.

Katalog nie deklaruje dostępności sprzętu ani konta. Wysyłka jest dostępna dopiero po skonfigurowaniu adaptera, endpointu i uwierzytelnienia.

## Zachowane typy ID i ich systemy

| Typ ID | Dobierany system / adapter | Status i uwagi |
|---|---|---|
| MAC | LAN Ethernet/Wi-Fi, ARP/NDP → obecny UDP | Odkrywanie w tej samej sieci; MAC nie jest routowalny. |
| IP | Dyskretny Komunikator UDP | Wbudowany transport; wymagany host, port i sekret pary. |
| POCSAG RIC/CAPCODE (`pager`) | Dekoder/koder POCSAG + bramka radiowa | Wymaga sprzętu; RIC identyfikuje pager, nie zapewnia łącza. |
| FLEX | Bramka/decoder FLEX | Wymaga kompatybilnego modemu/radia. |
| Two-tone | Dekoder tonów + bramka radiowa | Wywołanie/alert, nie zwykły czat tekstowy. |
| APRS | AX.25/KISS TNC, Dire Wolf lub APRS-IS | Wymaga radia/TNC lub bramki internetowej. |
| Meshtastic | Client API Protobuf: BLE/USB/TCP/WebSocket | Wymaga węzła Meshtastic; dedykowany adapter do dodania. |
| LoRaWAN DevEUI | Network Server, np. ChirpStack / The Things Stack, MQTT/Webhook | DevEUI identyfikuje urządzenie; potrzebny gateway i LNS. |
| Bluetooth/BLE | Android BluetoothGatt/GATT | Wymaga adaptera Android i urządzenia w zasięgu; adres może być prywatny/losowy. |
| Zigbee EUI-64 | Zigbee2MQTT lub ZHA | Wymaga koordynatora i bramki. |
| Thread EUI-64 | Thread Border Router + Matter controller | Wymaga sieci Thread i urządzenia włączonego do fabric. |
| NFC UID | Android NFC Reader Mode | Lokalny odczyt tagu; UID nie jest zdalnym adresem ani dowodem autentyczności. |
| RFID EPC | Czytnik UHF RFID i jego SDK/bramka | Wymaga zewnętrznego czytnika. |
| IMSI / ICCID / IMEI | Brak transportu wiadomości | Identyfikatory abonenta/SIM/sprzętu; nie są adresami komunikatora. Odczyt ogranicza Android. |
| Telefon satelitarny / Iridium / Globalstar / Inmarsat / Thuraya | Bramka/API konkretnego operatora | Wymaga terminala, aktywnej usługi i interfejsu dostawcy. |
| ISN / ESN / MEID | Brak uniwersalnego adaptera wiadomości | Identyfikatory terminala/sprzętu, wyłącznie metadane. |
| SIP | Klient SIP/PJSIP ↔ registrar/PBX | Wymaga konta i serwera; SIP MESSAGE zależy od wsparcia serwera. |
| XCAP | Serwer XCAP/IMS | Konfiguracja dokumentów, nie transport czatu. |
| P25 | Bramka radiowa/konsoleta dyspozytorska P25 | Wymaga zgodnej i autoryzowanej infrastruktury radiowej. |
| MDC-1200 | Dekoder/koder MDC-1200 + bramka radiowa | Wymaga zgodnego radia i bramki. |
| FleetSync | Bramka radiowa kompatybilna z FleetSync | Wymaga zgodnego radia/konsolety. |
| NXDN | Bramka IP/radio NXDN | Wymaga zgodnej infrastruktury radiowej. |
| DMR | Bramka DMR / IP Site Connect / interfejs dyspozytorski | Wymaga zgodnej sieci i autoryzacji. |
| MQTT | Klient MQTT 5 ↔ broker TLS | Host brokera to endpoint; odbiorcę określa topic i ACL. |
| CoAP | Klient/serwer CoAP, DTLS lub OSCORE | Protokół IoT, nie typowy czat. |
| RTSP | Klient/odtwarzacz RTSP | Strumień audio/wideo, nie tekstowe wiadomości. |
| ONVIF | Odkrywanie i sterowanie urządzeniem ONVIF | Kamera/rejestrator; media zwykle przez RTSP. |
| Modbus | Klient Modbus TCP przez bramkę OT | Automatyka przemysłowa; domyślnie tylko odczyt. |
| BACnet | Klient BACnet/IP przez bramkę BMS | Automatyka budynkowa; domyślnie tylko odczyt. |
| UPnP | SSDP discovery + klient UPnP | Odkrywanie/sterowanie w LAN, nie czat. |
| Telnet | Brak aktywnego adaptera | Zablokowany domyślnie, bo przesyła dane bez szyfrowania; preferuj SSH/TLS. |
| Telefon / MSISDN | Android dialer/SMS | Numer alternatywny; użycie zależy od domyślnej aplikacji/roli i zgody użytkownika. |

## Zasady bezpieczeństwa i prawidłowego routingu

1. **Nie utożsamiaj ID z trasą.** MAC, RIC, DevEUI, IMSI, IMEI, EPC czy Unit ID nie oznaczają, że aplikacja może bezpośrednio wysłać wiadomość do tego urządzenia.
2. **MAC/IP:** MAC jest użyteczny do lokalnego odkrywania. Do komunikacji IP potrzebny jest osiągalny adres IP i port. Android może ukrywać fabryczne MAC i stosować randomizację.
3. **RIC/POCSAG:** odbiór i nadawanie wymagają zgodnego toru radiowego i bramki. Nadawanie wolno włączać wyłącznie dla uprawnionego operatora i zgodnie z lokalnymi przepisami.
4. **Identyfikatory komórkowe:** aplikacja nie próbuje obchodzić ograniczeń Androida ani pozyskiwać IMSI/IMEI innych urządzeń. Używa konta aplikacji lub jawnie podanego numeru.
5. **Automatyczny wybór jest deterministyczny:** typ ID → profil systemu → adapter → wymagania/status. Brak adaptera lub endpointu oznacza stan „niedostępny”, a nie ciche przełączenie na inny protokół.
6. **Sterowanie OT:** Modbus/BACnet/UPnP nie dostają automatycznie prawa do zapisu lub sterowania. Operacje zmieniające stan wymagają osobnej zgody.
7. **Telnet:** pozostaje wyłączony. Nie przechowujemy haseł Telnet ani nie wysyłamy przez niego wiadomości.

## Status implementacji

Ta zmiana dodaje katalog profili i prezentację dobranego systemu po wybraniu ID. Nie oznacza jeszcze, że wszystkie bramki radiowe, BLE, NFC, SIP, MQTT, LoRaWAN i protokoły automatyki mają gotowe adaptery produkcyjne. Każdy z nich będzie wdrażany jako osobny moduł z testami i jawnie oznaczonym stanem.

## Referencje techniczne

- Android: ograniczenia identyfikatorów urządzeń — https://source.android.com/docs/core/permissions/immutable-device-ids
- Android NFC — https://developer.android.com/develop/connectivity/nfc
- Meshtastic Client API — https://meshtastic.org/docs/development/device/client-api/
- Dire Wolf / AX.25 / APRS — https://github.com/wb2osz/direwolf
- Matrix Client-Server API (kandydat na osobny kanał wiadomości) — https://spec.matrix.org/latest/client-server-api/
