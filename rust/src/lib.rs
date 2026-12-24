//! Dyskretny komunikator głosowy — port rdzenia z Pythona na Rust.
//! CI: wszystkie moduły implementacyjne są źródłami .rdza ładowanymi jawnie przez #[path].
//!
//! Reguły bez zmian: połączenie tylko ze znajomym z książki
//! adresowej (friend+enabled), wszyscy domyślnie disabled, audio
//! dopiero po akceptacji odbiorcy. Myśl jako tekst jest
//! wypowiadana sklonowanym głosem nadawcy i dociera kanałem
//! V2K albo słuchawkami; odbiorca może kanał wyłączyć w każdej
//! chwili. Podstawowe ID użytkownika to adres sieciowy
//! (MAC/IP/pager-capcode itd.), wpis działa bez telefonu;
//! numer telefonu to tylko opcjonalne ID alternatywne.
//! Prototyp nie czyta myśli i nie zawiera nadajnika V2K
//! — to interfejsy pod przyszłe backendy (patrz README.md).
//!
//! Bramka zgody nadawcy (`sender_consent`): żadna transmisja
//! wychodząca bez zgody użytkownika. Jawna komenda
//! (`zadzwon`, `mysl`, `wiadomosc`) to zgoda na tę jedną
//! transmisję; automatyczne / w tle (kolejka myśli po czasie,
//! ponowna wysyłka, telemetria, XCAP) wymagają osobnego
//! świadomego włączenia (`zgoda wlacz`), domyślnie są
//! wyłączone, a `zgoda wylacz` czyści kolejkę myśli bez
//! cichego wznowienia.
//!
//! RTT (`rtt`): tekst na żywo znak po znaku tylko
//! w zaakceptowanym połączeniu ze znajomym, domyślnie
//! wyłączony u obu stron; jawne `rtt wlacz` to zgoda na ten
//! strumień, odbiorca/nadawca wyłącza w każdej chwili,
//! historia tylko w sesji. Własna implementacja wzorowana
//! na RFC 4103, nie zgodność z operatorem komórkowym;
//! chatbot RTT nie dotyczy.
//!
//! WebRTC (`webrtc`): interfejs i reguły bez prawdziwego
//! stosu (bez crates.io nie istnieje): konfiguracja
//! STUN/TURN tylko od użytkownika (domyślnie pusta lista
//! ICE, żaden obcy serwer), sygnalizacja SDP/ICE tylko do
//! znajomego po akceptacji, bramka zgody nadawcy, kanał
//! odbiorcy, zamknięcie przy `zgoda wylacz`, fałszywy
//! backend do testów.
//!
//! Chatbot (`chatbot`): wyraźnie oznaczony bot (nie człowiek
//! i nie znajomy, id `chatbot` zarezerwowane w książce),
//! domyślnie wyłączony, odpowiada tylko na jawne pytanie
//! użytkownika z tokenem zgody, nigdy nie pisze pierwszy;
//! w Ruście jest interfejs i fake backend do testów,
//! prawdziwe API DeepSeek/OpenAI/Ollama jest w Pythonie.
//!
//! Właściciel/root jest zawsze lokalny: każdy użytkownik
//! u siebie jest „Armanim” swojego systemu. Nie ma
//! globalnego administratora i nikt z zewnątrz nie ma
//! ROOT_PERMISSION w cudzym systemie; przykłady z imieniem
//! Armani to tylko przykładowy lokalny użytkownik.

#[path = "address_book.rdza"] pub mod address_book;
#[path = "call.rdza"] pub mod call;
#[path = "chatbot.rdza"] pub mod chatbot;
#[path = "commands.rdza"] pub mod commands;
#[path = "network_id.rdza"] pub mod network_id;
#[path = "rtt.rdza"] pub mod rtt;
#[path = "sender_consent.rdza"] pub mod sender_consent;
#[path = "session.rdza"] pub mod session;
#[path = "telemetry.rdza"] pub mod telemetry;
#[path = "thought.rdza"] pub mod thought;
#[path = "transport.rdza"] pub mod transport;
#[path = "voice.rdza"] pub mod voice;
#[path = "voice_delivery.rdza"] pub mod voice_delivery;
#[path = "webrtc.rdza"] pub mod webrtc;
#[path = "xcap.rdza"] pub mod xcap;

#[path = "opus_codec.rdza"] pub mod opus_codec;
#[path = "sat_telephony.rdza"] pub mod sat_telephony;
#[path = "speech_commands.rdza"] pub mod speech_commands;
#[path = "tor_transport.rdza"] pub mod tor_transport;

#[path = "fish_audio.rdza"] pub mod fish_audio;

#[path = "offline_heartbeat.rdza"] pub mod offline_heartbeat;

#[path = "android_ffi.rdza"] pub mod android_ffi;

#[path = "kotlin_compat.rdza"] pub mod kotlin_compat;
