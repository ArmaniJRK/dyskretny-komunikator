# RDZA (.rdza)

RDZA is the project's Rust-compatible source extension. Files use Rust syntax and are compiled by rdzac, a small Rust compiler driver that invokes rustc. The first stage accepts one translation unit; Rust's type checker, borrow checker and code generator remain authoritative.

Build and run:

```sh
cargo build --manifest-path rdza/Cargo.toml --release
cargo run --manifest-path rdza/Cargo.toml -- rdza/examples/hello.rdza -o /tmp/rdza-hello
/tmp/rdza-hello
```

The Rust core loads Kotlin-parity and Android JNI modules from .rdza source files using #[path]. Cargo entry points remain .rs bootstrap files for compatibility.
