# Android release publication procedure

This procedure applies to every APK release. A release is complete only after identical artifacts and release information have been published to both GitLab Releases and GitHub Releases.

## Required artifacts

For every APK, the pipeline generates a checksum file with the same base name:
- `communicator-<version>.apk`
- `communicator-<version>.apk.sha256`

The `.apk.sha256` file contains the SHA-256 digest of the exact APK attached to the release. Calculate it after the build and before publishing, for example: `sha256sum communicator-<version>.apk > communicator-<version>.apk.sha256`. Never calculate a checksum from another build variant or enter it manually.

## Bilingual release notes

Every release includes both files:
- `release-notes.pl.md` — Polish change notes;
- `release-notes.en.md` — English change notes describing the same changes.

Attach both files to the release and include their contents in the Release description (PL and EN). Notes must reflect the actual contents and known limitations of the build.

## Publication and synchronization

1. Build the APK for the selected version and variants.
2. Verify artifact existence and size; run available tests.
3. Generate a separate `.apk.sha256` file for each APK.
4. Verify each checksum by recalculating and comparing it.
5. Prepare Polish and English release notes.
6. Publish the same tag, version, APKs, SHA-256 files, and release notes to GitLab Releases.
7. Publish the same files and release text to GitHub Releases.
8. Compare asset lists and SHA-256 values across both services. If synchronization fails, mark the release incomplete; do not report success based on publication to only one service.

## Security

Store publishing tokens only in protected CI secrets. Never commit them or expose them in logs or artifacts. Do not sign or publish APKs if required tests or checksum verification fail.
