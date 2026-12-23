// Dyskretny komunikator głosowy — port rdzenia z Pythona na Node.js.
// Tylko moduły node:, zero zależności zewnętrznych (Node >= 18).
//
// Reguły bez zmian: połączenie tylko ze znajomym z książki adresowej
// (friend+enabled, domyślnie każdy disabled), audio dopiero po
// akceptacji odbiorcy. Podstawowe ID to adres sieciowy (MAC/IP/
// pager/satelitarne/IoT/...), numer telefonu to tylko opcjonalne
// alternatywne ID. Telemetria opcjonalna, domyślnie wyłączona,
// z białą listą atrybutów (bez treści, nazw, IP i ID).
// Myśl jako tekst jest wypowiadana głosem nadawcy i dociera kanałem
// słuchawki/V2K; odbiorca może kanał wyłączyć w każdej chwili.
// Prototyp nie czyta myśli i nie zawiera nadajnika V2K — to
// interfejsy pod przyszłe backendy (patrz README.md).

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
  USER_NOONE,
  User,
  relationLabelPl,
} from './address-book.js';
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
export { MAX_TEXT_MESSAGE_CHARS, Session } from './session.js';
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
