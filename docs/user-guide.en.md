# User guide

The Pli Volant interface is in French. This guide gives the French labels in bold, with their meaning.

## 1. Choose and install an edition

All four editions have the same features. Get them from the [download page](https://github.com/piacentini-labs/pli-volant/releases/latest).

### Windows, installed

Open `Pli-Volant-1.0.0-Windows-installeur.exe` and follow the assistant. No administrator rights are needed. Uninstall from Windows Settings, Apps. Your data stays in `%APPDATA%\Pli-Volant`; delete that folder if you no longer need it.

### Windows, portable

Right-click `Pli-Volant-1.0.0-Windows-portable.zip`, choose **Extract All**, then double-click `Pli-Volant.bat` in the `Pli-Volant-portable` folder. The folder can live on a USB stick.

### Linux, installed

For Ubuntu 22.04 or later, Debian 12 or later, and derivatives:

```
sudo apt install ./Pli-Volant-1.0.0-Linux-amd64.deb
```

Start **Pli Volant** from the applications menu or with `pli-volant`. Remove it with `sudo apt remove pli-volant`.

### Linux, portable

```
chmod +x Pli-Volant-1.0.0-Linux-portable-x86_64.AppImage
./Pli-Volant-1.0.0-Linux-portable-x86_64.AppImage
```

### Where is my data?

| Edition | Location |
|---|---|
| Windows, installed | `%APPDATA%\Pli-Volant` |
| Windows, portable | `data`, inside the program folder |
| Linux, installed | `~/.local/share/pli-volant` and `~/.config/pli-volant` |
| Linux, portable | `data`, next to the AppImage |

To back up, close Pli Volant and copy that folder. In a portable edition, the key protecting your passwords travels with the folder: whoever gets the USB stick can send mail in your name.

## 2. Add a sender

Open **Expéditeurs** (Senders), then **Ajouter** (Add). Enter the display name, address, SMTP server, port, security, login and password given by your mail provider. The IMAP server is optional and is used to read bounce messages. With Gmail and other accounts using two-step verification, create an **app password** at your provider.

## 3. Prepare the contact list

Use a CSV file with column titles. Separator and encoding are detected automatically.

```
email;prénom;ville
alice@example.org;Alice;Lyon
bruno@example.org;Bruno;Nantes
```

In **Campagne** (Campaign), drop the file in **Contacts CSV** and check the address column. Pli Volant works on a copy of your file.

![Imported list and personalised message](images/campagne.png)

## 4. Write the message

Write the subject (**Objet**) and message. The **Variable** menu inserts a column: `Bonjour {prénom}` becomes `Bonjour Alice`. **Aperçu** previews the message for the first contact, **Test** sends one copy to an address you choose, and **Sauver** keeps a draft. Templates are under **Modèles**.

![Message preview](images/apercu.png)

## 5. Send or schedule

Under **Options**, set the delay between messages and, if needed, an hourly limit. Then choose **Envoyer maintenant** (Send now) or **Planifier** (Schedule).

![Sending in progress](images/envoi.png)

- By default a sender sends at most **100 messages per 24 hours**. The campaign then waits and resumes by itself. Change this in **Paramètres** (Settings) to match your provider's rules.
- **Rotation** shares a campaign between several senders.
- Keep the computer on and Pli Volant open. A missed campaign leaves at the next start.
- **Arrêter** (Stop) pauses the campaign; resume it from **Historique** (History).

## 6. Read the report

**Historique**, then **Bilan** (Report). "Délivrés" (delivered) is an estimate: accepted messages minus the errors received. No tool can prove that a message was read.

![Campaign report](images/bilan.png)

## 7. Unsubscribes and blocklist

Every message has an unsubscribe link. Without the online relay, the link prepares an email reply; add the address to **Liste noire** (Blocklist) yourself if the mailbox is not read through IMAP. Blocked addresses receive nothing more.

## 8. Check addresses

**Vérification** checks syntax, domain, mail server and disposable addresses. The SMTP option also queries the servers: it is slower and remains indicative.

## 9. Find business addresses

**Extraction** collects addresses visible on the pages you list. **Recherche B2B** (Company search) looks for companies by trade and place in OpenStreetMap, then on the web.

![Addresses found on a page](images/extraction.png)

These tools visit third-party sites, including search engines, whose terms may restrict automated reading. A public address is not permission to write: check your right to contact each person. OpenStreetMap data is under the ODbL license.

## 10. Open and click tracking (optional)

You need web hosting with PHP 8.1 or later and an HTTPS address. In **Paramètres**, **Suivi en ligne**, download the relay, unzip it in your site's public folder, enter its address, for example `https://your-domain.com/suivi/index.php`, then **Enregistrer et tester** (Save and test). The relay stores no email or IP address. Tell your recipients about this tracking.

## 11. Protect access

**Paramètres**, **Sécurité** can require a password at start. It protects the application screen, not the files: also lock your session, and encrypt your disk if your lists are sensitive.

## 12. Troubleshooting

| Problem | Solution |
|---|---|
| Windows shows "Unknown publisher" | Check the file hash, then **More info** and **Run anyway**. |
| Windows 11 blocks the installer with no other choice | Use the portable edition. |
| "Pli Volant est déjà ouvert" | A window already uses this data: find it in the taskbar. |
| Empty window on Windows | Install [Microsoft Edge WebView2](https://developer.microsoft.com/microsoft-edge/webview2/), included in Windows 11. |
| The AppImage does not start | Install FUSE 2 (`libfuse2` or `libfuse2t64`), or run it with `--appimage-extract-and-run`. |
| Authentication refused | Check login, port and security; try an app password. |
| The campaign is waiting | The 24-hour limit is reached or the server asked for a pause: it resumes by itself. |
| Messages land in spam | Set up SPF, DKIM and DMARC for your domain, slow down, and clean the list. |
| Wrong accents from the CSV | Save the file as "CSV UTF-8". |

Check a download on Windows with `Get-FileHash .\file-name` and compare with `SHA256SUMS.txt`. On Linux: `sha256sum -c SHA256SUMS.txt --ignore-missing`.

## 13. FAQ

**Does Pli Volant send through its own servers?** No. Everything goes through your mail provider.

**Are my lists shared?** No, except with the servers needed for mail, checks and searches you start. See the [privacy page](https://github.com/piacentini-labs/pli-volant/blob/main/PRIVACY.md).

**Can I use it at work?** Yes, free of charge. The license governs redistribution, not use.

**Is there a macOS version?** No.

## 14. License and credits

Pli Volant 1.0.0. Created and developed by **Jessy Piacentini**. Published by Piacentini Labs. Copyright © 2026 Jessy Piacentini. Free software under GPL-3.0-only, without any warranty. Third-party components keep their own licenses, listed in `THIRD-PARTY-NOTICES.md`.

Source code and issues: [github.com/piacentini-labs/pli-volant](https://github.com/piacentini-labs/pli-volant)
