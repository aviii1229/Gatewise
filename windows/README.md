# Windows x64 preview

See [user instructions](Windows.txt) for desktop shortcuts, live setup and privacy. The self-contained installer includes the CPython 3.12.10 embeddable distribution, Microsoft runtime DLLs from msvc-runtime 14.44.35112, SQLCipher via sqlcipher3 0.7.0, Windows wheels and local AI models. It targets current 64-bit Windows 10 and 11 on Intel or AMD systems. No Docker or separate Python installation is required on the destination PC.

For a build machine with Python 3.12, pip and NSIS 3.11 on PATH, run the following from the repository root.

```powershell
python windows/build.py
```

The output is Gatewise-Setup-x64.exe. The installer is unsigned. Verify the artifact's SHA-256 against the distributed checksum and follow your organization's signing policy. On a disposable Windows account run the automated installation, inference, database, report and background server check.

```powershell
./windows/verify.ps1 -Installer (Resolve-Path ./Gatewise-Setup-x64.exe)
```

The desktop process listens on IPv4 loopback only. Secure session cookies depend on the browser's trustworthy loopback handling. Use HTTPS behind a trusted proxy for remote access. Startup is per-user after sign-in. No system service is installed. Explicitly check password login, device permissions, USB disconnect and reconnect, RTSP and multi-person crossings on target hardware before deployment.

The Linux build environment could validate the installer archive and run the core suite. Wine 10 encountered an unimplemented UCRT function and an entropy provider error. Native Windows validation is required. Camera discovery uses OpenCV indices and the default capture backend. Windows may reassign indices after hardware changes.
