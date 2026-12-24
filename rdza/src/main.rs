use std::env;
use std::path::{Path, PathBuf};
use std::process::{Command, exit};

fn usage() {
    eprintln!("rdzac 0.1.0 — kompilator źródeł .rdza (składnia Rust)");
    eprintln!("Użycie: rdzac <plik.rdza> [-o <plik>] [--lib] [--test]");
}
fn main() {
    let mut args=env::args().skip(1);
    let Some(source)=args.next() else { usage(); exit(2) };
    if source=="--help" || source=="-h" { usage(); return; }
    let path=Path::new(&source);
    if path.extension().and_then(|x|x.to_str())!=Some("rdza") {
        eprintln!("rdzac: oczekiwano pliku z rozszerzeniem .rdza"); exit(2);
    }
    if !path.is_file() { eprintln!("rdzac: plik nie istnieje: {source}"); exit(2); }
    let mut output:Option<PathBuf>=None;
    let mut crate_type:Option<&str>=None;
    let mut test=false;
    while let Some(arg)=args.next() {
        match arg.as_str() {
            "-o" => output=args.next().map(PathBuf::from),
            "--lib" => crate_type=Some("lib"),
            "--test" => test=true,
            other => { eprintln!("rdzac: nieznany argument: {other}"); usage(); exit(2); }
        }
    }
    let default=path.file_stem().unwrap_or_default().to_string_lossy().to_string();
    let output=output.unwrap_or_else(|| PathBuf::from(if cfg!(windows){format!("{default}.exe")}else{default}));
    let mut cmd=Command::new("rustc");
    cmd.arg("--edition=2021").arg(&source);
    if let Some(kind)=crate_type { cmd.args(["--crate-type",kind]); }
    if test { cmd.arg("--test"); }
    cmd.arg("-o").arg(&output);
    let status=cmd.status().unwrap_or_else(|e| {eprintln!("rdzac: nie można uruchomić rustc: {e}");exit(127)});
    if !status.success() { exit(status.code().unwrap_or(1)); }
    println!("RDZA → Rust: {} → {}",source,output.display());
}
