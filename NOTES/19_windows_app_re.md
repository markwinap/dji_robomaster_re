# 19 — Windows app RE (moved)

This file was planned as the write-up of the Windows installer RE session (cancelled agent
`ses_daf3428b0ffeGtqA9sajdExOFi`, see NOTES/22 §handoff). The work landed elsewhere:

- **Command extraction** (276 parameter-API keys, the `module << 24 | index` key rule, why they are
  *not* wire pairs): [`23_app_command_extraction.md`](23_app_command_extraction.md) §1–2 and
  [`24_complete_extraction_summary.md`](24_complete_extraction_summary.md) §1.
- **Decompiled source**: `out/winapp_decompiled/` (1002 files, Mono → C#).
- **Native bridge status** (`.pdata` decoy, encrypted `.dji0` section, decryption negative result):
  [`23_app_command_extraction.md`](23_app_command_extraction.md) §8.
- **Discovery/ports** (45678 listener, 56789 pairing ACK, RBI parse, keystream identity):
  [`21_sta_discovery.md`](21_sta_discovery.md) §21.7.
- **Extraction tooling**: `tools/extract_win_commands.py`, `tools/extract_win_native_commands.py`.

Installer: `win_exe/1571035732453-RoboMaster_x64_Installer.exe` (Inno Setup; extract with
`innoextract -d win_exe/extracted <installer>`; `win_exe/` is gitignored).