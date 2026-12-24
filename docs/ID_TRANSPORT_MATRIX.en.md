# Identifier Catalog and Automatic Transport Selection

## Behavior

Selecting an ID type in the contact or local-identity form selects a matching system profile and displays it below the selector. Profiles distinguish:
- **native** — the app's existing transport;
- **discovery** — helps locate a device but cannot route messages by itself;
- **Android adapter** — a platform API exists, but the app adapter still needs implementation;
- **gateway/hardware** — requires an external server, gateway, radio, or reader;
- **metadata-only / restricted** — the ID is not a message address;
- **control** — configuration or media protocol, not chat;
- **blocked** — insecure legacy protocol.

The catalog does not claim that equipment or accounts are available. Sending is enabled only after the adapter, endpoint, and authentication are configured.

## Preserved ID types and their systems

| ID type | Selected system / adapter | Status and notes |
|---|---|---|
| MAC | LAN Ethernet/Wi-Fi, ARP/NDP → existing UDP | Discovery on the same local network; MAC is not routable. |
| IP | Dyskretny Komunikator UDP | Native transport; requires host, port, and pairing secret. |
| POCSAG RIC/CAPCODE (`pager`) | POCSAG decoder/encoder + radio gateway | Hardware required; RIC identifies a pager but does not provide a link. |
| FLEX | FLEX radio gateway/decoder | Compatible modem/radio required. |
| Two-tone | Two-tone decoder + radio gateway | Selective call/alert, not ordinary text chat. |
| APRS | AX.25/KISS TNC, Dire Wolf, or APRS-IS | Radio/TNC or Internet gateway required. |
| Meshtastic | Protobuf Client API over BLE/USB/TCP/WebSocket | Meshtastic node required; dedicated app adapter still needed. |
| LoRaWAN DevEUI | Network Server such as ChirpStack / The Things Stack, MQTT/Webhook | DevEUI identifies a device; LoRaWAN gateway and LNS are required. |
| Bluetooth/BLE | Android BluetoothGatt/GATT | Android adapter and nearby device required; address may be private/randomized. |
| Zigbee EUI-64 | Zigbee2MQTT or ZHA | Coordinator and gateway required. |
| Thread EUI-64 | Thread Border Router + Matter controller | Thread network and commissioned device required. |
| NFC UID | Android NFC Reader Mode | Local tag reading; UID is neither a remote address nor proof of authenticity. |
| RFID EPC | UHF RFID reader and its SDK/gateway | External reader required. |
| IMSI / ICCID / IMEI | No message transport | Subscriber/SIM/equipment identifiers, not messaging addresses; Android restricts access. |
| Satellite phone / Iridium / Globalstar / Inmarsat / Thuraya | Provider-specific gateway/API | Provider terminal, active service, and integration interface required. |
| ISN / ESN / MEID | No universal messaging adapter | Terminal/equipment identifiers; metadata only. |
| SIP | SIP/PJSIP client ↔ registrar/PBX | Account and server required; SIP MESSAGE depends on server support. |
| XCAP | XCAP/IMS application server | Configuration documents, not chat transport. |
| P25 | P25 radio gateway/dispatch console | Compatible, authorized radio infrastructure required. |
| MDC-1200 | MDC-1200 decoder/encoder + radio gateway | Compatible radio and gateway required. |
| FleetSync | FleetSync-compatible radio gateway | Compatible radio/console required. |
| NXDN | NXDN IP/radio gateway | Compatible radio infrastructure required. |
| DMR | DMR gateway / IP Site Connect / dispatch interface | Compatible network and authorization required. |
| MQTT | MQTT 5 client ↔ TLS broker | Broker host is an endpoint; recipient routing uses topics and ACLs. |
| CoAP | CoAP client/server with DTLS or OSCORE | IoT protocol, not ordinary chat. |
| RTSP | RTSP client/player | Audio/video stream, not text messaging. |
| ONVIF | ONVIF device discovery/control | Camera/recorder; media is usually carried over RTSP. |
| Modbus | Modbus TCP client via OT gateway | Industrial automation; read-only by default. |
| BACnet | BACnet/IP client via BMS gateway | Building automation; read-only by default. |
| UPnP | SSDP discovery + UPnP client | LAN discovery/control, not chat. |
| Telnet | No active adapter | Disabled by default because it sends data without encryption; prefer SSH/TLS. |
| Phone / MSISDN | Android dialer/SMS | Alternative number; use depends on default app/role and user consent. |

## Safety and routing rules

1. **An ID is not a route.** MAC, RIC, DevEUI, IMSI, IMEI, EPC, and radio unit IDs do not imply that the app can directly message the device.
2. **MAC/IP:** MAC is useful for local discovery. IP communication requires a reachable IP address and port. Android may hide factory MAC addresses and use randomization.
3. **RIC/POCSAG:** receive and transmit require a compatible radio path and gateway. Transmission must be enabled only for an authorized operator and in accordance with local regulations.
4. **Cellular identifiers:** the app does not bypass Android restrictions or collect IMSI/IMEI from other devices. It uses an app account or a number explicitly entered by the user.
5. **Deterministic selection:** ID type → system profile → adapter → requirements/status. A missing adapter or endpoint is shown as unavailable; the app must not silently fall back to another protocol.
6. **OT control:** Modbus/BACnet/UPnP do not automatically receive write/control permission. State-changing operations require separate consent.
7. **Telnet:** remains disabled. No Telnet passwords are stored and no messages are sent over it.

## Implementation status

This change adds the profile catalog and displays the selected system after an ID is selected. It does not mean that all radio gateways, BLE, NFC, SIP, MQTT, LoRaWAN, and automation protocol adapters are production-ready. Each will be implemented as a separate module with tests and an explicit status.

## Technical references

- Android device ID restrictions — https://source.android.com/docs/core/permissions/immutable-device-ids
- Android NFC — https://developer.android.com/develop/connectivity/nfc
- Meshtastic Client API — https://meshtastic.org/docs/development/device/client-api/
- Dire Wolf / AX.25 / APRS — https://github.com/wb2osz/direwolf
- Matrix Client-Server API (candidate for a separate messaging channel) — https://spec.matrix.org/latest/client-server-api/
