//! Identyfikatory i reguły sieci satelitarnych z `sat_telephony.py`.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct SatelliteNetwork {
    pub key: &'static str,
    pub name: &'static str,
    pub prefixes: &'static [&'static str],
    pub min_subscriber_digits: usize,
    pub max_subscriber_digits: usize,
    pub orbit: &'static str,
    pub coverage_pl: &'static str,
}
pub const SATELLITE_NETWORKS: &[SatelliteNetwork] = &[
    SatelliteNetwork { key:"iridium", name:"Iridium", prefixes:&["8816","8817"], min_subscriber_digits:8, max_subscriber_digits:8, orbit:"LEO", coverage_pl:"globalny, biegun do bieguna" },
    SatelliteNetwork { key:"globalstar", name:"Globalstar", prefixes:&["8818","8819"], min_subscriber_digits:8, max_subscriber_digits:12, orbit:"LEO", coverage_pl:"duża część świata, zależnie od bram naziemnych" },
    SatelliteNetwork { key:"inmarsat", name:"Inmarsat", prefixes:&["870"], min_subscriber_digits:9, max_subscriber_digits:12, orbit:"GEO", coverage_pl:"globalny poza biegunami" },
    SatelliteNetwork { key:"thuraya", name:"Thuraya", prefixes:&["88216"], min_subscriber_digits:7, max_subscriber_digits:9, orbit:"GEO", coverage_pl:"Europa, Afryka, Azja, Australia" },
];
pub const SATELLITE_ID_TYPES: &[&str] = &["satphone","iridium","globalstar","inmarsat","thuraya","isn","esn","meid"];

fn clean(raw: &str) -> String { raw.chars().filter(|c| !c.is_whitespace() && !matches!(c,'-'|'('|')')).collect() }
pub fn detect_satellite_network(number: &str) -> Option<&'static str> {
    let digits = clean(number).trim_start_matches('+').to_owned();
    if digits.is_empty() || !digits.bytes().all(|b| b.is_ascii_digit()) { return None; }
    SATELLITE_NETWORKS.iter().find(|net| net.prefixes.iter().any(|prefix| {
        digits.strip_prefix(prefix).is_some_and(|rest| (net.min_subscriber_digits..=net.max_subscriber_digits).contains(&rest.len()))
    })).map(|net| net.key)
}
pub fn normalize_satellite_id(kind: &str, raw: &str) -> Result<String, String> {
    let kind = kind.to_ascii_lowercase();
    let value = clean(raw);
    match kind.as_str() {
        "esn" => {
            if value.len()!=8 || !value.bytes().all(|b| b.is_ascii_hexdigit()) { return Err(format!("ESN ma 8 znaków hex: {raw:?}.")); }
            Ok(format!("esn:{}", value.to_ascii_uppercase()))
        }
        "meid" => {
            if value.len()!=14 || !value.bytes().all(|b| b.is_ascii_hexdigit()) { return Err(format!("MEID ma 14 znaków hex: {raw:?}.")); }
            Ok(format!("meid:{}", value.to_ascii_uppercase()))
        }
        "isn" => {
            let digits=value.trim_start_matches('+');
            if !(9..=15).contains(&digits.len()) || !digits.bytes().all(|b| b.is_ascii_digit()) { return Err(format!("ISN (Inmarsat Serial Number) to 9-15 cyfr: {raw:?}.")); }
            Ok(format!("isn:{digits}"))
        }
        "satphone" | "iridium" | "globalstar" | "inmarsat" | "thuraya" => {
            let number=if value.starts_with('+') { value } else { format!("+{value}") };
            let digits=number.trim_start_matches('+');
            if digits.len()<7 || digits.len()>15 || !digits.bytes().all(|b| b.is_ascii_digit()) || digits.starts_with('0') {
                return Err(format!("Nieprawidłowy numer satelitarny: {raw:?} (E.164)."));
            }
            let detected=detect_satellite_network(&number).ok_or_else(|| format!("Numer {number} nie należy do żadnej sieci satelitarnej (Iridium +8816/+8817, Globalstar +8818/+8819, Inmarsat +870, Thuraya +88216)."))?;
            if kind!="satphone" && detected!=kind { return Err(format!("Numer {number} należy do sieci {detected}, nie {kind}.")); }
            Ok(format!("{kind}:{number}"))
        }
        _ => Err(format!("Nieznany identyfikator satelitarny: {kind:?}.")),
    }
}
pub fn typical_latency_ms(network: &str) -> Option<u32> {
    SATELLITE_NETWORKS.iter().find(|n| n.key==network).map(|n| if n.orbit=="GEO" {500} else {50})
}
