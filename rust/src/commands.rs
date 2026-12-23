//! Komendy tekstowe odpowiedniki Pythona: ksiazka, zadzwon,
//! odbierz, odrzuc, rozlacz, powiedz, mysl, wiadomosc, kanal,
//! dodaj adres, dodaj telefon, id telefon.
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
     \x20 koniec                  wyjście"
}
