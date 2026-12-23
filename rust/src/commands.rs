//! Komendy tekstowe odpowiedniki Pythona: ksiazka, zadzwon,
//! odbierz, odrzuc, rozlacz, powiedz, mysl, wiadomosc, kanal.

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Command {
    Book,
    ExitBook,
    Call { target_id: String },
    Accept,
    Reject,
    End,
    Dnd,
    Say { text: String },
    Thought { text: String },
    Text { text: String },
    VoiceChannel { argument: String },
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

pub fn parse_command(text: &str) -> Command {
    let tokens: Vec<&str> = text.trim().split_whitespace().collect();
    if tokens.is_empty() {
        return Command::Unknown(String::new());
    }
    let normalized: Vec<String> =
        tokens.iter().map(|t| normalize(t)).collect();
    let rest = tokens[1..].join(" ");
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
            // "zadzwon do bakita" oraz "polacz bakita"
            let target = if normalized.len() >= 3 && normalized[1] == "do" {
                normalized[2].clone()
            } else if normalized.len() >= 2 {
                normalized[1].clone()
            } else {
                return Command::Unknown(text.trim().to_string());
            };
            Command::Call { target_id: target }
        }
        _ => Command::Unknown(text.trim().to_string()),
    }
}

pub fn help_text() -> &'static str {
    "Komendy:\n\
     \x20 ksiazka                 książka adresowa\n\
     \x20 zadzwon do <znajomy>    połączenie ze znajomym\n\
     \x20 odbierz / odrzuc        akceptacja / odrzucenie\n\
     \x20 rozlacz                 zakończenie połączenia\n\
     \x20 mysl <tekst>            myśl jako tekst, głos nadawcy\n\
     \x20 powiedz <tekst>         tekst mówiony po akceptacji\n\
     \x20 wiadomosc <tekst>       wiadomość tekstowa do znajomego\n\
     \x20 kanal sluchawki|v2k     kanał głosu odbiorcy\n\
     \x20 kanal wycisz|wlacz      wyłącz/włącz kanał głosu\n\
     \x20 koniec                  wyjście"
}
