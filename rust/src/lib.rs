//! Dyskretny komunikator głosowy — port rdzenia z Pythona na Rust.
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

pub mod address_book;
pub mod call;
pub mod commands;
pub mod network_id;
pub mod session;
pub mod telemetry;
pub mod thought;
pub mod transport;
pub mod voice;
pub mod voice_delivery;
pub mod xcap;
