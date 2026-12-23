// Dyskretny komunikator głosowy — port rdzenia z Pythona na Node.js.
// Tylko moduły node:, zero zależności zewnętrznych (Node >= 18).
//
// Reguły bez zmian: połączenie tylko ze znajomym z książki adresowej
// (friend+enabled, domyślnie każdy disabled), audio dopiero po
// akceptacji odbiorcy. Właściciel/root jest zawsze lokalny: każdy
// użytkownik u siebie jest „Armanim” (owner/root własnego systemu),
// brak globalnego administratora i nikt z zewnątrz nie ma
// ROOT_PERMISSION w cudzym systemie. Bramka zgody nadawcy
// (sender-consent.js): jawna komenda zadzwon/mysl/wiadomosc to
// zgoda na tę jedną transmisję, automatyczne/w tle (kolejka myśli,
// ponowna wysyłka, telemetria, XCAP) wymagają osobnego włączenia
// (zgoda wlacz), domyślnie wyłączone, wyłączenie czyści kolejkę
// myśli bez cichego wznowienia. Podstawowe ID to adres sieciowy (MAC/IP/
// pager/satelitarne/IoT/...), numer telefonu to tylko opcjonalne
// alternatywne ID. Telemetria opcjonalna, domyślnie wyłączona,
// z białą listą atrybutów (bez treści, nazw, IP i ID).
// Myśl jako tekst jest wypowiadana głosem nadawcy i dociera kanałem
// słuchawki/V2K; odbiorca może kanał wyłączyć w każdej chwili.
// Prototyp nie czyta myśli i nie zawiera nadajnika V2K — to
// interfejsy pod przyszłe backendy (patrz README.md).
// Chatbot (chatbot.js) to wyraźnie oznaczony bot, nie człowiek
// i nie znajomy: domyślnie wyłączony, włącza go tylko lokalny
// właściciel, odpowiada tylko na jawną komendę użytkownika
// z tokenem zgody na dokładnie tę treść, bez dostępu do książki,
// lokalizacji i innych rozmów; backend DeepSeek (klucz tylko
// z DEEPSEEK_API_KEY) albo lokalna Ollama, odpowiedź głosem
// systemowym, nigdy sklonowanym. RTT (rtt.js): tekst na żywo
// znak po znaku tylko w zaakceptowanym połączeniu ze znajomym,
// domyślnie wyłączony u obu stron, jawne włączenie jest zgodą
// na strumień, historia tylko w sesji; własna implementacja
// wzorowana na RFC 4103, nie zgodność z operatorem, chatbot
// RTT nie dotyczy. WebRTC (webrtc.js): Node nie ma wbudowanego
// RTCPeerConnection, więc interfejs z wstrzykiwanym backendem
// (przeglądarkowy albo pakiet użytkownika, fake do testów),
// STUN/TURN tylko z konfiguracji użytkownika, sygnalizacja
// SDP/ICE tylko do znajomego po akceptacji, zgoda wylacz zamyka.

export {
  ALTERNATIVE_ID_TYPES,
  ID_TYPE_CATALOG,
  IOT_DEFAULT_PORTS,
  IOT_ID_TYPES,
  NETWORK_ID_TYPES,
  SATELLITE_ID_TYPES,
  SATELLITE_NETWORKS,
  detectSatelliteNetwork,
  isPrimaryNetworkId,
  listNetworkIdTypes,
  networkIdType,
  normalizeIotId,
  normalizeNetworkId,
  normalizePhoneNumber,
  normalizeSatelliteId,
} from './network-id.js';
export {
  ALLOWED_ATTRIBUTE_KEYS,
  ENV_ENABLED as TELEMETRY_ENV_ENABLED,
  KNOWN_EVENTS,
  SERVICE_NAME as TELEMETRY_SERVICE_NAME,
  Telemetry,
  configureTelemetry,
  getTelemetry,
  lengthBucket,
  sanitizeAttributes,
  setTelemetry,
  telemetryEnabledFromEnv,
} from './telemetry.js';
export {
  AddressBook,
  RESERVED_USER_IDS,
  Relation,
  USER_ALL,
  USER_CHATBOT,
  USER_NOONE,
  User,
  relationLabelPl,
} from './address-book.js';
export {
  CHATBOT_ID,
  CHATBOT_LABEL,
  CHATBOT_SYSTEM_PROMPT,
  CHATBOT_VOICE,
  Chatbot,
  DEEPSEEK_DEFAULT_ENDPOINT,
  DEEPSEEK_DEFAULT_MODEL,
  FakeChatbotBackend,
  MAX_CHATBOT_CHARS,
  MAX_CHATBOT_HISTORY_MESSAGES,
  OLLAMA_DEFAULT_ENDPOINT,
  OLLAMA_DEFAULT_MODEL,
  OllamaChatbotBackend,
  OpenAICompatibleChatbotBackend,
  DeepSeekChatbotBackend,
  UnavailableChatbotBackend,
  createChatbotBackendFromEnv,
} from './chatbot.js';
export { CallManager, CallState } from './call.js';
export { InMemoryTransport } from './transport.js';
export {
  FakeSynthesizer,
  NoSynthesizer,
  SenderVoiceProfile,
} from './voice.js';
export {
  CHANNEL_HEADPHONES,
  CHANNEL_V2K,
  HeadphoneChannel,
  V2KChannel,
  VoiceDeliveryRouter,
  normalizeChannelName,
} from './voice-delivery.js';
export {
  ExternalThoughtSource,
  FileThoughtSource,
  MAX_THOUGHT_CHARS,
  THOUGHT_QUEUE_LIMIT,
  THOUGHT_QUEUE_TIMEOUT_SECONDS,
  ThoughtQueue,
  TypedThoughtSource,
  validateThoughtText,
} from './thought.js';
export {
  AUTOMATIC_KINDS,
  EXPLICIT_KINDS,
  SenderConsent,
  normalizeConsentKind,
} from './sender-consent.js';
export { MAX_TEXT_MESSAGE_CHARS, Session } from './session.js';
export {
  RTT_MAX_CHARS_PER_SECOND,
  RTT_MAX_CHUNK_CHARS,
  RTT_MAX_HISTORY_LINES,
  RTT_MAX_LINE_CHARS,
  RTT_OPS,
  RTT_OP_BACKSPACE,
  RTT_OP_CLEAR,
  RTT_OP_INSERT,
  RTT_OP_NEWLINE,
  RTT_REORDER_WINDOW,
  RttChannel,
  RttError,
  normalizeRttFrame,
} from './rtt.js';
export {
  FakeRtcBackend,
  FakeRtcPeerConnection,
  WEBRTC_ENV_ICE_SERVERS,
  WebRtcError,
  WebRtcTransport,
  iceServersFromEnv,
  normalizeIceServers,
  rtcBackendFromGlobal,
} from './webrtc.js';
export { helpText, normalizeCommandWord, parseCommand } from './commands.js';
export {
  HttpXcapTransport,
  InMemoryXcapTransport,
  XCAP_PRES_RULES_AUID,
  XCAP_PRES_RULES_CONTENT_TYPE,
  XCAP_RESOURCE_LISTS_AUID,
  XCAP_RESOURCE_LISTS_CONTENT_TYPE,
  XcapClient,
  buildPresRulesFromAddressBook,
  buildPresRulesXml,
  buildResourceListsXml,
  contactsFromAddressBook,
  evaluatePresRules,
  parsePresRulesXml,
  parseResourceListsXml,
  presRulesAllow,
  presRulesFromAddressBook,
} from './xcap.js';
