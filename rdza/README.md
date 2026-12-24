# RDZA (.rdza)

RDZA is the project's Rust-compatible source-file extension. It is not a second language grammar: .rdza files use Rust syntax and are compiled by rdzac, which invokes the installed Rust compiler (rustc). This keeps type checking, borrow checking, optimization and native code generation in Rust itself.

## Build the compiler

```sh
cargo build --manifest-path rdza/Cargo.toml --release
```

## Compile and run

```sh
cargo run --manifest-path rdza/Cargo.toml -- rdza/examples/hello.rdza -o /tmp/rdza-hello
/tmp/rdza-hello
```

Supported switches: -o FILE, --lib, --test, --help. The first compiler stage accepts a single .rdza translation unit. Multi-file Cargo projects continue to use Cargo manifests; the Rust core demonstrates loading .rdza modules through #[path = "...rdza"].

## Android

The Android app loads libdyskretny_komunikator.so and calls the Rust policy gates through JNI. If the native library is missing or cannot load, the app falls back to the existing Kotlin checks rather than disabling security checks. Gradle builds the arm64-v8a library using cargo-ndk.

.rdza is the project-facing extension; .rs remains only for Cargo's crate entry points and bootstrap tooling at this stage.
