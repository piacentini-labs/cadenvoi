# Cadenvoi

[Version française](README.fr.md)

<img src="frontend/static/icons/cadenvoi.svg" alt="Cadenvoi logo" width="96">

**Personalised email campaigns, sent at the right pace, from your own computer.**

Cadenvoi is a free, open source desktop application for Windows and Linux. Import a CSV list, write a personalised message, and send it through your own mail server (SMTP). It respects your sending limits, resumes by itself after a pause, and reports the results. Your lists and passwords stay on your computer.

Created and developed by **Jessy Piacentini** · Published by **Piacentini Labs** · Version **1.0.0** · **GPL-3.0-only**

The user interface is in French only.

![Preparing a campaign in Cadenvoi](docs/images/campagne.png)

## Download

Four editions, in the [latest release](https://github.com/piacentini-labs/cadenvoi/releases/latest):

| System | Installed edition | Portable edition |
|---|---|---|
| Windows 10 and 11, 64-bit | `Cadenvoi-1.0.0-Windows-installeur.exe` | `Cadenvoi-1.0.0-Windows-portable.zip` |
| Linux 64-bit (Ubuntu 22.04 or later, and equivalents) | `Cadenvoi-1.0.0-Linux-amd64.deb` | `Cadenvoi-1.0.0-Linux-portable-x86_64.AppImage` |

If Windows 11 blocks the installer (Smart App Control), use the portable edition: it runs on the official Python build, signed by its publisher.

## Features

- **Personalised campaigns**: every CSV column becomes a variable, for example `{prénom}`.
- **Controlled pace**: delay between messages, hourly limit, 24-hour limit per sender, automatic resume.
- **Scheduling** and **rotation** between several senders.
- **Editor** in visual, text, HTML or block mode, with templates, signatures, drafts and attachments.
- **Unsubscribe link** in every message, blocklist, duplicate removal.
- **Report** for each campaign, history and CSV exports.
- **Address checking**, and a review of what may trigger spam filters.
- **Business address collection** from web pages, and company search (OpenStreetMap and the web).
- **Optional tracking** of opens and clicks through a small PHP relay on your own hosting.

## Documentation

- [User guide](docs/user-guide.en.md) ([PDF](docs/pdf/Cadenvoi-1.0.0-Guide-EN.pdf)): installation, setup, troubleshooting, FAQ
- [Building from source](BUILD.md) · [Privacy](PRIVACY.md) · [Security](SECURITY.md) · [Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md)

## Responsible use

Only write to people you are allowed to contact. In the European Union, marketing emails to individuals generally require prior consent, and every recipient must be able to opt out easily. Also follow the terms of your mail provider and of the websites you visit. You are responsible for what you send.

## Known limitations

- French user interface only.
- Files carry no publisher signature: Windows may show a warning.
- The computer must stay on, with the application open, for scheduled campaigns.
- No automatic updates.

## License and credits

Copyright © 2026 Jessy Piacentini. Free software under [GPL-3.0-only](LICENSE), without any warranty. Third-party components keep their own licenses: [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md). The license does not cover the Cadenvoi and Piacentini Labs names and logos. See also [CREDITS.md](CREDITS.md).
