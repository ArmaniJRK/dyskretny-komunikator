//! Komendy tekstowe odpowiedniki Pythona: ksiazka, zadzwon,
//! odbierz, odrzuc, rozlacz, powiedz, mysl, wiadomosc, kanal,
//! dodaj adres, dodaj telefon, id telefon, zgoda
//! wlacz/wylacz/status (bramka zgody nadawcy na transmisje
//! automatyczne lokalnego właściciela; jawna komenda jest
//! zgodą na tę jedną transmisję), rtt wlacz/wylacz/status
//! i rtt <tekst> (tekst na żywo znak po znaku tylko
//! w zaakceptowanym połączeniu ze znajomym, domyślnie
//! wyłączony u obu stron; jawne rtt wlacz to zgoda na ten
//! strumień) oraz chatbot
//! wlacz/wylacz/status i pytanie do chatbota (bota, nie
//! człowieka): `chatbot <tekst>` albo `wiadomosc do
//! chatbota <tekst>` — jawna komenda tworzy token zgody na
//! dokładnie tę treść do odbiorcy "chatbot".
//!
//! Reguła ID: podstawowe ID to adres sieciowy (MAC/IP/pager),
//! telefon to opcjonalne ID alternatywne. `zadzwon` przyjmuje
//! id, adres sieciowy i numer telefonu jako cel — rozpoznanie
//! po numerze działa tak samo jak po adresie, ale połączenie
//! nadal tylko ze znajomym (friend+enabled) po akceptacji.

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Command {
    Book,
    ExitBook,
    /// Cel: id, adres sieciowy (MAC/IP/pager:...) albo numer
    /// telefonu (+48... / polski 9-cyfrowy / phone:...).
    Call { target_id: String },
    Accept,
    Reject,
    End,
    Dnd,
    Say { text: String },
    Thought { text: String },
    Text { text: String },
    VoiceChannel { argument: String },
    /// `dodaj adres <id> <ID>`: podstawowy adres sieciowy
    /// właściciela albo kontaktu (telefon odrzucany).
    AddNetworkId { target_id: String, network_id: String },
    /// `dodaj telefon <id> <numer>`: opcjonalny numer telefonu
    /// (ID alternatywne) właściciela albo kontaktu.
    AddPhone { target_id: String, phone: String },
    /// `id telefon <numer>`: własny opcjonalny numer telefonu.
    SetSelfPhone { phone: String },
    /// `zgoda wlacz|wylacz|status` (gołe `zgoda` = status):
    /// bramka zgody nadawcy na transmisje automatyczne / w tle
    /// lokalnego właściciela. Argument znormalizowany:
    /// `wlacz`, `wylacz`, `status` albo inny (błąd użycia).
    SenderConsent { argument: String },
    /// `chatbot wlacz|wylacz|status` (gołe `chatbot` =
    /// status): chatbot to bot, nie człowiek ani znajomy;
    /// domyślnie wyłączony, włącza lokalny właściciel.
    ChatbotControl { argument: String },
    /// `rtt wlacz|wylacz|status` (gołe `rtt` = status):
    /// tekst na żywo znak po znaku tylko w zaakceptowanym
    /// połączeniu ze znajomym, domyślnie wyłączony u obu
    /// stron. Argument znormalizowany: `wlacz`, `wylacz`,
    /// `status` (też `on`/`off`/`enable`/`disable`).
    RttControl { argument: String },
    /// `rtt <tekst>`: tekst pisany na żywo do znajomego
    /// (ramki znak po znaku + newline na końcu linii).
    RttText { text: String },
    /// `chatbot <tekst>` albo `wiadomosc do chatbota
    /// <tekst>`: jawne pytanie użytkownika do bota; komenda
    /// jest zgodą (tokenem) na dokładnie tę treść.
    ChatbotAsk { text: String },
    Quit,
    Unknown(String),
}

fn normalize(token: &str) -> String {
    token
        .trim()
        .to_lowercase()
        .replace('ł', "l")
        .replace('ą', "a")
        .replace('ć', "c")
        .replace('ę', "e")
        .replace('ń', "n")
        .replace('ó', "o")
        .replace('ś', "s")
        .replace('ź', "z")
        .replace('ż', "z")
        .chars()
        .filter(|c| c.is_alphanumeric())
        .collect()
}

/// Cel połączenia / wartość ID bez niszczenia znaków `+`, `:`
/// itd. (normalizacja komend je usuwa). Gołe id sprowadzamy do
/// małych liter jak dotychczas; adres/numer zostaje wprost,
/// normalizuje go książka adresowa.
fn raw_target(tokens: &[&str]) -> String {
    let joined = tokens.join(" ");
    let plain_id = tokens.len() == 1
        && joined
            .chars()
            .all(|c| c.is_alphanumeric() || c == '-' || c == '_');
    if plain_id {
        normalize(&joined)
    } else {
        joined
    }
}

pub fn parse_command(text: &str) -> Command {
    let tokens: Vec<&str> = text.trim().split_whitespace().collect();
    if tokens.is_empty() {
        return Command::Unknown(String::new());
    }
    let normalized: Vec<String> =
        tokens.iter().map(|t| normalize(t)).collect();
    let rest = tokens[1..].join(" ");
    // Komendy książki/ID najpierw: mają własne argumenty surowe
    // (adres sieciowy, numer telefonu), których nie wolno
    // normalizować jak słów komendy.
    if normalized.len() >= 4
        && normalized[0] == "dodaj"
        && normalized[1] == "adres"
    {
        return Command::AddNetworkId {
            target_id: normalized[2].clone(),
            network_id: tokens[3..].join(" "),
        };
    }
    if normalized.len() >= 4
        && normalized[0] == "dodaj"
        && normalized[1] == "telefon"
    {
        return Command::AddPhone {
            target_id: normalized[2].clone(),
            phone: tokens[3..].join(" "),
        };
    }
    if normalized.len() >= 3
        && normalized[0] == "id"
        && normalized[1] == "telefon"
    {
        return Command::SetSelfPhone {
            phone: tokens[2..].join(" "),
        };
    }
    // Pytanie do chatbota (bota) przed zwykłą wiadomością do
    // znajomego: "wiadomosc do chatbota <tekst>".
    if normalized.len() >= 4
        && normalized[0] == "wiadomosc"
        && normalized[1] == "do"
        && (normalized[2] == "chatbota" || normalized[2] == "chatbot")
    {
        return Command::ChatbotAsk {
            text: tokens[3..].join(" "),
        };
    }
    if normalized[0] == "rtt" {
        // "rtt wlacz|wylacz|status" steruje strumieniem
        // tekstu na żywo, każdy inny tekst po "rtt" jest
        // pisany na żywo do znajomego (jak w Pythonie).
        if normalized.len() == 1 {
            return Command::RttControl {
                argument: "status".to_string(),
            };
        }
        if normalized.len() == 2
            && matches!(
                normalized[1].as_str(),
                "wlacz" | "wylacz" | "status" | "on" | "off"
                    | "enable" | "disable"
            )
        {
            return Command::RttControl {
                argument: normalized[1].clone(),
            };
        }
        return Command::RttText { text: rest };
    }
    if normalized[0] == "chatbot" {
        // "chatbot wlacz|wylacz|status" steruje botem, każdy
        // inny tekst po "chatbot" to pytanie użytkownika
        // (bot nigdy nie pisze pierwszy).
        if normalized.len() == 1 {
            return Command::ChatbotControl {
                argument: "status".to_string(),
            };
        }
        if normalized.len() == 2
            && matches!(
                normalized[1].as_str(),
                "wlacz" | "wylacz" | "status" | "on" | "off"
                    | "enable" | "disable"
            )
        {
            return Command::ChatbotControl {
                argument: normalized[1].clone(),
            };
        }
        return Command::ChatbotAsk { text: rest };
    }
    match normalized[0].as_str() {
        "ksiazka" => Command::Book,
        "wyjdz" => Command::ExitBook,
        "odbierz" | "akceptuj" | "a" => Command::Accept,
        "odrzuc" | "r" => Command::Reject,
        "rozlacz" | "e" => Command::End,
        "dnd" | "d" => Command::Dnd,
        "koniec" | "q" => Command::Quit,
        "powiedz" if !rest.is_empty() => Command::Say { text: rest },
        "mysl" | "thought" if !rest.is_empty() => {
            Command::Thought { text: rest }
        }
        "wiadomosc" | "napisz" | "sms" if !rest.is_empty() => {
            Command::Text { text: rest }
        }
        "kanal" | "channel" if normalized.len() >= 2 => {
            Command::VoiceChannel {
                argument: normalized[1].clone(),
            }
        }
        "zgoda" | "consent" => Command::SenderConsent {
            argument: if normalized.len() >= 2 {
                normalized[1].clone()
            } else {
                "status".to_string()
            },
        },
        "zadzwon" | "polacz" | "polacz2user" | "dzwon" => {
            // "zadzwon do bakita", "zadzwon do 02:00:00:00:00:02",
            // "zadzwon do +48 600 100 200", "polacz pager:1234567"
            let target_tokens: &[&str] =
                if normalized.len() >= 3 && normalized[1] == "do" {
                    &tokens[2..]
                } else if normalized.len() >= 2 {
                    &tokens[1..]
                } else {
                    return Command::Unknown(text.trim().to_string());
                };
            Command::Call {
                target_id: raw_target(target_tokens),
            }
        }
        _ => Command::Unknown(text.trim().to_string()),
    }
}

pub fn help_text() -> &'static str {
    "Komendy:\n\
     \x20 ksiazka                 książka adresowa\n\
     \x20 zadzwon do <cel>        połączenie ze znajomym: id, adres\n\
     \x20                         sieciowy (MAC/IP/pager) albo numer\n\
     \x20                         telefonu (opcjonalne ID alternatywne)\n\
     \x20 dodaj adres <id> <ID>   podstawowy adres sieciowy (MAC/IP/\n\
     \x20                         pager/imsi/iccid/imei), bez telefonu\n\
     \x20 dodaj telefon <id> <nr> opcjonalny numer telefonu kontaktu\n\
     \x20 id telefon <nr>         własny opcjonalny numer telefonu\n\
     \x20 odbierz / odrzuc        akceptacja / odrzucenie\n\
     \x20 rozlacz                 zakończenie połączenia\n\
     \x20 mysl <tekst>            myśl jako tekst, głos nadawcy\n\
     \x20 powiedz <tekst>         tekst mówiony po akceptacji\n\
     \x20 wiadomosc <tekst>       wiadomość tekstowa do znajomego\n\
     \x20 kanal sluchawki|v2k     kanał głosu odbiorcy\n\
     \x20 kanal wycisz|wlacz      wyłącz/włącz kanał głosu\n\
     \x20 zgoda wlacz             włącz transmisje automatyczne\n\
     \x20                         (kolejka myśli w tle, ponowna\n\
     \x20                         wysyłka, telemetria, XCAP)\n\
     \x20 zgoda wylacz            wyłącz je i wyczyść kolejkę myśli\n\
     \x20 zgoda status            stan bramki zgody nadawcy\n\
     \x20 rtt wlacz               włącz RTT (tekst na żywo znak po\n\
     \x20                         znaku; tylko w zaakceptowanym\n\
     \x20                         połączeniu, oba końce włączają)\n\
     \x20 rtt wylacz              wyłącz RTT i wyczyść historię\n\
     \x20 rtt status              stan RTT (gołe rtt = status)\n\
     \x20 rtt <tekst>             tekst na żywo do znajomego\n\
     \x20 chatbot wlacz           włącz chatbota (bot, nie człowiek;\n\
     \x20                         domyślnie wyłączony)\n\
     \x20 chatbot wylacz          wyłącz chatbota i wyczyść historię\n\
     \x20 chatbot status          stan chatbota i backendu\n\
     \x20 chatbot <tekst>         pytanie do chatbota (tylko z Twojej\n\
     \x20                         inicjatywy; bot nie pisze pierwszy)\n\
     \x20 wiadomosc do chatbota <tekst>\n\
     \x20                         to samo pytanie do chatbota\n\
     \x20 koniec                  wyjście"
}
