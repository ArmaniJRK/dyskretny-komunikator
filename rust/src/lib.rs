//! Dyskretny komunikator głosowy — port rdzenia z Pythona na Rust.
//! CI: wszystkie moduły implementacyjne są źródłami .rdza ładowanymi jawnie przez #[path].
//!
//! Reguły bezpieczeństwa i transportu opisane w README.md pozostają
//! egzekwowane przez wspólny rdzeń Kotlin/Rust.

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
