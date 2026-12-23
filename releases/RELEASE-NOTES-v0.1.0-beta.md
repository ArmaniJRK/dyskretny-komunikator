# v0.1.0-beta — Prerelease

> Build typu `release` (zoptymalizowany), wersja aplikacji: **beta**. Nie jest to jeszcze stabilne 1.0.

## Co nowego w tym buildzie
- **Naprawione rozwijane menu typu ID** — wcześniej spinner był niewidoczny (zły layout `simple_spinner_dropdown_item`)
- Teraz widać spinner `mac — MAC chipa` między polem `adres sieciowy` a `telefon E.164`
- Lista **41 typów ID**: MAC, IP, Pager POCSAG / FLEX, Two-tone, APRS, Meshtastic, LoRaWAN, Bluetooth / BLE, Zigbee, Thread, NFC, RFID, IMSI, ICCID, IMEI, telefon satelitarny, Iridium, Globalstar, Inmarsat, Thuraya, ISN, ESN, MEID, SIP / PBX, XCAP, P25, MDC1200, FleetSync, NXDN, DMR, MQTT, CoAP, RTSP, ONVIF, Modbus, BACnet, UPnP, Telnet, [ALT] Telefon, [ALT] MSISDN
- Naprawione też spinnery: relacja (`friend / acquaintance / blocked`) i trasa audio
- Typ ID zapisywany jako prefix w `networkId`, np. `pager:1234567`, `nxdn:1234`, `ip: 192.168.1.50`
- Poprawka `saveContact`: `networkId String? -> String`

## Instalacja
1. **Odinstaluj starą wersję debug** z telefonu — ten release ma nowy podpis, inaczej będzie `Konflikt z istniejącym pakietem`
2. Zainstaluj `app-release.apk` (887K)
3. Książka adresowa jest tylko na telefonie — odinstalowanie ją usuwa

## Znane ograniczenia (beta)
- Każde zbudowanie release w Actions generuje nowy keystore — kolejna beta może wymagać ponownego odinstalowania, dopóki nie zapiszemy keystore na stałe w Secrets
- Lokalizacja nie jest wymagana — komunikat `Brak dostępu do lokalizacji` można zamknąć

## Pliki
- `app-release.apk` — release APK, podpisany
