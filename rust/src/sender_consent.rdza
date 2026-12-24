//! Bramka zgody nadawcy: żadna transmisja wychodząca od
//! użytkownika bez jego zgody.
//!
//! Zasada:
//! - Jawna komenda użytkownika (`zadzwon`, `mysl`,
//!   `wiadomosc`, `chatbot <tekst>`, `powiedz`, `odbierz`,
//!   `odrzuc`, `rozlacz`)
//!   jest zgodą na tę jedną transmisję. Jawne włączenie
//!   strumienia (`rtt wlacz`, uruchomienie WebRTC) jest
//!   zgodą na ten strumień do wyłączenia, rozłączenia albo
//!   `zgoda wylacz`; automatyczny RTT/WebRTC w tle nie
//!   istnieje. Taka transmisja
//!   przechodzi bramkę także wtedy, gdy transmisje
//!   automatyczne są wyłączone. Myśl zgłoszona jawną komendą
//!   `mysl` niesie tę jednorazową zgodę w kolejce: jej
//!   wypowiedzenie po akceptacji odbiorcy jest dokończeniem
//!   tej samej jawnej transmisji, a nie nową transmisją
//!   automatyczną.
//! - Transmisja automatyczna / w tle — opróżnianie kolejki
//!   myśli przez mechanizm w tle (po czasie, nie przy
//!   akceptacji), ponowna wysyłka, automatyczna odpowiedź
//!   kontrolna (dzwonienie/zajęte), telemetria i XCAP —
//!   wymaga osobnego, świadomego włączenia. Domyślnie jest
//!   WYŁĄCZONA. Włącza i wyłącza ją właściciel lokalnego
//!   systemu komendą CLI rdzenia `zgoda wlacz` /
//!   `zgoda wylacz` (stan: `zgoda status`).
//! - Samo włączenie nic nie wysyła. Wyłączenie (`zgoda
//!   wylacz`) czyści kolejkę myśli i zapamiętaną transmisję
//!   do ponownej wysyłki, więc po ponownym włączeniu nic
//!   nie wraca po cichu (brak cichego wznowienia) —
//!   czyszczenie robi sesja, patrz
//!   `Session::disable_automatic_transmissions`.
//!
//! Właściciel/root jest zawsze lokalny: każdy użytkownik
//! u siebie jest „Armanim” swojego systemu i tylko on
//! włącza/wyłącza tę bramkę u siebie. Nie ma globalnego
//! administratora i nikt z zewnątrz nie ma ROOT_PERMISSION
//! w cudzym systemie; przykłady z imieniem Armani w kodzie
//! i testach to tylko przykładowy lokalny użytkownik.
//!
//! Telemetria i XCAP mają dodatkowo własne świadome
//! włączenie (telemetria domyślnie wyłączona, XCAP bez
//! konfiguracji serwera/użytkownika nieaktywny). Automatyczny
//! eksport telemetrii i automatyczna synchronizacja XCAP
//! mają iść przez funkcje `send_telemetry_record`,
//! `send_xcap_resource_lists`, `send_xcap_pres_rules`
//! i `fetch_xcap_resource_lists` z tego modułu: bez zgody
//! na transmisje automatyczne nic nie wysyłają, nawet gdy
//! sama telemetria/XCAP są skonfigurowane.

use std::fmt;

use crate::telemetry::{Telemetry, TelemetryValue};
use crate::xcap::{ResourceList, XcapClient, XcapTransport};

/// Rodzaj transmisji wychodzącej sprawdzanej przez bramkę.
///
/// Warianty `Explicit*` to jedna transmisja z jawnej komendy
/// użytkownika; pozostałe to transmisje automatyczne / w tle.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum TransmissionKind {
    /// `zadzwon`: zaproszenie do połączenia z jawnej komendy.
    ExplicitCall,
    /// `mysl` / `powiedz`: tekst myśli z jawnej komendy, też
    /// jej dokończenie z kolejki po akceptacji odbiorcy.
    ExplicitThought,
    /// `wiadomosc`: wiadomość tekstowa z jawnej komendy.
    ExplicitMessage,
    /// `chatbot <tekst>`: pytanie do chatbota (bota) z jawnej
    /// komendy, dodatkowo z tokenem zgody na dokładnie tę
    /// treść do odbiorcy "chatbot" (patrz `chatbot.rs`).
    ExplicitChatbot,
    /// `odbierz` / `odrzuc` / `rozlacz`: odpowiedź kontrolna
    /// z jawnej komendy użytkownika.
    ExplicitControl,
    /// `rtt wlacz`: jawne włączenie RTT (tekstu na żywo) jest
    /// zgodą nadawcy na ten strumień do `rtt wylacz`,
    /// rozłączenia albo `zgoda wylacz`. Ramki RTT i stan
    /// `rtt_state` idą tylko w zaakceptowanym połączeniu ze
    /// znajomym i tylko, gdy oba końce włączyły RTT.
    ExplicitRtt,
    /// Jawne uruchomienie WebRTC przez użytkownika jest
    /// zgodą nadawcy na ten strumień (sygnalizacja SDP/ICE
    /// tylko do znajomego po akceptacji) do zamknięcia,
    /// rozłączenia albo `zgoda wylacz`.
    ExplicitWebRtc,
    /// Opróżnianie kolejki myśli przez mechanizm w tle
    /// (po czasie), nie przy akceptacji odbiorcy.
    QueuedThought,
    /// Ponowna wysyłka wcześniej wysłanej transmisji.
    Retry,
    /// Eksport rekordu telemetrii.
    Telemetry,
    /// Synchronizacja dokumentu XCAP z serwerem.
    Xcap,
    /// Automatyczna odpowiedź kontrolna na zaproszenie
    /// (dzwonienie / zajęte / ponowna akceptacja).
    AutomaticControl,
}

impl TransmissionKind {
    /// Czy transmisja pochodzi z jawnej komendy użytkownika
    /// (zgoda na tę jedną transmisję).
    pub fn is_explicit(self) -> bool {
        matches!(
            self,
            TransmissionKind::ExplicitCall
                | TransmissionKind::ExplicitThought
                | TransmissionKind::ExplicitMessage
                | TransmissionKind::ExplicitChatbot
                | TransmissionKind::ExplicitControl
                | TransmissionKind::ExplicitRtt
                | TransmissionKind::ExplicitWebRtc
        )
    }

    /// Czy transmisja jest automatyczna / w tle i wymaga
    /// osobnego świadomego włączenia (`zgoda wlacz`).
    pub fn is_automatic(self) -> bool {
        !self.is_explicit()
    }

    /// Krótka polska nazwa do komunikatów i logów lokalnych.
    pub fn label_pl(self) -> &'static str {
        match self {
            TransmissionKind::ExplicitCall => {
                "połączenie z jawnej komendy (zadzwon)"
            }
            TransmissionKind::ExplicitThought => {
                "myśl z jawnej komendy (mysl)"
            }
            TransmissionKind::ExplicitMessage => {
                "wiadomość z jawnej komendy (wiadomosc)"
            }
            TransmissionKind::ExplicitChatbot => {
                "pytanie do chatbota z jawnej komendy (chatbot)"
            }
            TransmissionKind::ExplicitControl => {
                "odpowiedź z jawnej komendy (odbierz/odrzuc/rozlacz)"
            }
            TransmissionKind::ExplicitRtt => {
                "RTT z jawnego włączenia (rtt wlacz)"
            }
            TransmissionKind::ExplicitWebRtc => {
                "WebRTC z jawnego uruchomienia użytkownika"
            }
            TransmissionKind::QueuedThought => {
                "automatyczne opróżnianie kolejki myśli"
            }
            TransmissionKind::Retry => "ponowna wysyłka",
            TransmissionKind::Telemetry => "telemetria",
            TransmissionKind::Xcap => "XCAP",
            TransmissionKind::AutomaticControl => {
                "automatyczna odpowiedź kontrolna"
            }
        }
    }
}

impl fmt::Display for TransmissionKind {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}", self.label_pl())
    }
}

/// Odmowa bramki: transmisja automatyczna bez świadomego
/// włączenia zgody. Nic nie zostało wysłane.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct ConsentError {
    pub kind: TransmissionKind,
}

impl fmt::Display for ConsentError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(
            f,
            "Brak zgody nadawcy na transmisję automatyczną \
             ({}): nic nie wysłano. Włącz świadomie komendą \
             zgoda wlacz.",
            self.kind.label_pl()
        )
    }
}

impl std::error::Error for ConsentError {}

/// Bramka zgody nadawcy dla lokalnego systemu użytkownika.
///
/// Domyślnie transmisje automatyczne są wyłączone
/// ([`SenderConsentGate::new`]). Jawna komenda użytkownika
/// zawsze przechodzi jako zgoda na tę jedną transmisję;
/// transmisja automatyczna przechodzi tylko po świadomym
/// włączeniu przez lokalnego właściciela (`zgoda wlacz`).
/// Bramka sama nic nie wysyła i nie ma żadnego zdalnego
/// ani globalnego administratora: stan zmienia tylko kod
/// lokalnego użytkownika.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub struct SenderConsentGate {
    automatic_enabled: bool,
}

impl SenderConsentGate {
    /// Bramka w stanie domyślnym: automatyka wyłączona.
    pub fn new() -> Self {
        SenderConsentGate {
            automatic_enabled: false,
        }
    }

    /// Bramka z automatyką wyłączoną (stan domyślny).
    pub fn disabled() -> Self {
        SenderConsentGate::new()
    }

    /// Czy lokalny właściciel świadomie włączył transmisje
    /// automatyczne (`zgoda wlacz`).
    pub fn automatic_enabled(&self) -> bool {
        self.automatic_enabled
    }

    /// Świadome włączenie transmisji automatycznych przez
    /// lokalnego właściciela. Samo włączenie nic nie wysyła
    /// i niczego nie wznawia po cichu.
    pub fn enable_automatic(&mut self) {
        self.automatic_enabled = true;
    }

    /// Wyłączenie transmisji automatycznych (`zgoda
    /// wylacz`). Czyszczenie kolejki myśli i zapamiętanej
    /// ponownej wysyłki robi sesja
    /// (`Session::disable_automatic_transmissions`), żeby
    /// po ponownym włączeniu nic nie wróciło po cichu.
    pub fn disable_automatic(&mut self) {
        self.automatic_enabled = false;
    }

    /// Ustawienie stanu automatyki przez lokalnego
    /// właściciela; przy wyłączaniu używaj metody sesji,
    /// która dodatkowo czyści kolejkę myśli.
    pub fn set_automatic(&mut self, enabled: bool) {
        self.automatic_enabled = enabled;
    }

    /// Czy bramka przepuszcza transmisję danego rodzaju.
    pub fn allows(&self, kind: TransmissionKind) -> bool {
        kind.is_explicit() || self.automatic_enabled
    }

    /// Sprawdzenie przed wysyłką: `Ok(())` znaczy, że
    /// transmisja ma zgodę nadawcy (jawna komenda albo
    /// świadomie włączona automatyka); `Err` znaczy, że
    /// nic nie wolno wysłać.
    pub fn authorize(
        &self,
        kind: TransmissionKind,
    ) -> Result<(), ConsentError> {
        if self.allows(kind) {
            Ok(())
        } else {
            Err(ConsentError { kind })
        }
    }
}

/// Automatyczny eksport rekordu telemetrii przez bramkę
/// zgody nadawcy.
///
/// Bez świadomego włączenia transmisji automatycznych
/// (`zgoda wlacz`) nic nie zapisuje i zwraca `false`, nawet
/// gdy sama telemetria jest włączona. Wyłączona telemetria
/// też nic nie zapisuje (podwójne świadome włączenie).
/// Atrybuty nadal przechodzą przez białą listę telemetrii.
pub fn send_telemetry_record(
    gate: &SenderConsentGate,
    telemetry: &mut Telemetry,
    event: &str,
    outcome: &str,
    attributes: &[(&str, TelemetryValue)],
) -> bool {
    if gate.authorize(TransmissionKind::Telemetry).is_err() {
        return false;
    }
    telemetry.record(event, outcome, attributes)
}

/// Automatyczna synchronizacja resource-lists XCAP przez
/// bramkę zgody nadawcy.
///
/// Bez świadomego włączenia transmisji automatycznych
/// (`zgoda wlacz`) transport XCAP nie jest wołany i nic
/// nie wychodzi na serwer, nawet gdy klient XCAP jest
/// skonfigurowany. Nieskonfigurowany (wyłączony) klient
/// XCAP też nic nie wysyła (podwójne świadome włączenie).
pub fn send_xcap_resource_lists<T: XcapTransport>(
    gate: &SenderConsentGate,
    client: &mut XcapClient<T>,
    lists: &[ResourceList],
) -> Result<Option<String>, String> {
    gate.authorize(TransmissionKind::Xcap)
        .map_err(|error| error.to_string())?;
    client
        .put_resource_lists(lists)
        .map_err(|error| error.to_string())
}

/// Automatyczna synchronizacja pres-rules XCAP przez bramkę
/// zgody nadawcy; reguły jak przy
/// [`send_xcap_resource_lists`].
pub fn send_xcap_pres_rules<T: XcapTransport>(
    gate: &SenderConsentGate,
    client: &mut XcapClient<T>,
    allow_uris: &[String],
    block_uris: &[String],
) -> Result<Option<String>, String> {
    gate.authorize(TransmissionKind::Xcap)
        .map_err(|error| error.to_string())?;
    client
        .put_pres_rules(allow_uris, block_uris)
        .map_err(|error| error.to_string())
}

/// Automatyczne pobranie resource-lists XCAP (żądanie
/// wychodzące do serwera) przez bramkę zgody nadawcy;
/// reguły jak przy [`send_xcap_resource_lists`].
pub fn fetch_xcap_resource_lists<T: XcapTransport>(
    gate: &SenderConsentGate,
    client: &mut XcapClient<T>,
) -> Result<Option<Vec<ResourceList>>, String> {
    gate.authorize(TransmissionKind::Xcap)
        .map_err(|error| error.to_string())?;
    client
        .get_resource_lists()
        .map_err(|error| error.to_string())
}
