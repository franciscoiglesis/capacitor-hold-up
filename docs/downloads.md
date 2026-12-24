# Portable downloads

Choose the [download for your system](../README.md#download-v110). On Linux, `uname -m` reports `x86_64` for Intel or AMD and `aarch64` for ARM64. On a Mac, **About This Mac** lists either an Apple chip or an Intel processor.

## Verify your download

Download `SHA256SUMS` from the [same release](https://github.com/franciscoiglesis/capacitor-hold-up/releases/tag/v1.1.0). In the download directory, compute the SHA-256 digest of the original EXE, ELF or ZIP. Replace the example filename with the one you downloaded.

| System | Command |
| --- | --- |
| Windows PowerShell | `Get-FileHash .\capacitor-hold-up-1.1.0-windows-x64.exe -Algorithm SHA256` |
| Linux | `sha256sum capacitor-hold-up-1.1.0-linux-x86_64` |
| macOS | `shasum -a 256 capacitor-hold-up-1.1.0-macos-arm64.zip` |

Compare the complete hash with the line for that filename, ignoring letter case. Stop if they differ. A matching checksum confirms that the file matches the published bytes. It cannot authenticate the publisher.

## Run from a terminal

Open your terminal in the download directory. Each example below runs the same 70 ms calculation. Omit `estimate` and all its arguments to open the interactive calculator. The portable app leaves your system PATH unchanged.

### Windows x64

Double-click the EXE in Explorer to open a console, or run it in PowerShell.

```powershell
.\capacitor-hold-up-1.1.0-windows-x64.exe estimate --cap-uf 1000 --start-v 3.3 --cutoff-v 2.6 --base-ma 10
```

The EXE is unsigned. [Microsoft SmartScreen](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/smartscreen-reputation) or your organization's policy may block it. Run as a regular user. If a console closes unexpectedly, run the command from an existing terminal to read the error.

### Linux x86-64 and ARM64

The download is a single ELF executable. For ARM64 use the commands below. For Intel or AMD replace `arm64` with `x86_64`.

```sh
chmod +x capacitor-hold-up-1.1.0-linux-arm64
./capacitor-hold-up-1.1.0-linux-arm64 estimate --cap-uf 1000 --start-v 3.3 --cutoff-v 2.6 --base-ma 10
```

Python is bundled. The executable dynamically links to glibc 2.28 or later and zlib. It runs without FUSE. For musl systems such as Alpine, use the [Python packages](../README.md#python-packages) with a compatible Python interpreter.

If your file manager allows launching executables, the app tries to open a desktop terminal. Run it directly from a terminal if double-clicking has no effect. If the temporary filesystem uses `noexec`, set `TMPDIR` to a private, writable directory on a filesystem where execution is allowed. The program extracts its runtime there and cleans it up on normal exit.

### macOS 15 and later

Unzip the download and open **Capacitor Hold-Up Calculator.app** in Finder to start Terminal. Keep the app bundle intact. From the directory containing the app, invoke its embedded command directly.

```sh
"./Capacitor Hold-Up Calculator.app/Contents/MacOS/capacitor-hold-up" estimate --cap-uf 1000 --start-v 3.3 --cutoff-v 2.6 --base-ma 10
```

The app has an ad hoc signature and has not been notarized by Apple. Gatekeeper may block it. Review [Apple's guidance on downloaded apps](https://support.apple.com/en-us/102445) and follow your organization's policy.

## Diagnostics and updates

- Use `--version` to identify the build and `--help` to list commands.
- Portable builds include `--self-test` for an offline check of the calculator and the interactive chart. A successful check prints `Calculator self-test passed.` and exits with code 0.
- Use `--licenses` on a portable build for the bundled license notices.
- To update, close the app and replace the old executable or the complete Mac app with the verified new download. To remove the app, delete that file or bundle.
