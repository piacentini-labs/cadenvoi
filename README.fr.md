# Pli Volant

[English version](README.md)

<img src="frontend/static/icons/pli-volant.svg" alt="Logo Pli Volant" width="96">

**Vos campagnes email personnalisées, envoyées au bon rythme, depuis votre ordinateur.**

Pli Volant est un logiciel libre et gratuit pour Windows et Linux. Vous importez une liste CSV, vous rédigez un message personnalisé, et le logiciel l'envoie par votre propre serveur de messagerie (SMTP). Il respecte vos limites d'envoi, reprend seul après une pause et dresse le bilan. Vos listes et vos mots de passe restent sur votre ordinateur.

Créateur et développeur : **Jessy Piacentini** · Édité par **Piacentini Labs** · Version **1.0.0** · Licence **GPL-3.0-only**

![Préparation d'une campagne dans Pli Volant](docs/images/campagne.png)

## Télécharger

Quatre éditions, dans la [dernière version](https://github.com/piacentini-labs/pli-volant/releases/latest) :

| Système | Édition classique | Édition portable |
|---|---|---|
| Windows 10 et 11, 64 bits | `Pli-Volant-1.0.0-Windows-installeur.exe` | `Pli-Volant-1.0.0-Windows-portable.zip` |
| Linux 64 bits (Ubuntu 22.04 ou plus récent, et équivalents) | `Pli-Volant-1.0.0-Linux-amd64.deb` | `Pli-Volant-1.0.0-Linux-portable-x86_64.AppImage` |

Si Windows 11 bloque l'installeur (« Contrôle intelligent des applications »), prenez l'édition portable : elle utilise le Python officiel, signé par son éditeur.

## Fonctions

- **Campagnes personnalisées** : chaque colonne du CSV devient une variable, par exemple `{prénom}`.
- **Rythme maîtrisé** : délai entre les messages, limite par heure, limite par expéditeur sur 24 h, reprise automatique.
- **Programmation** à une date et une heure, et **rotation** entre plusieurs expéditeurs.
- **Éditeur** en mode visuel, texte, HTML ou par blocs, avec modèles, signatures, brouillons et pièces jointes.
- **Désinscription** dans chaque message, liste noire et doublons écartés.
- **Bilan** de chaque campagne, historique et exports CSV.
- **Vérification des adresses** et contrôle des points qui déclenchent les filtres antispam.
- **Collecte d'adresses professionnelles** sur des pages web et recherche d'entreprises (OpenStreetMap et web).
- **Suivi facultatif** des ouvertures et des clics, par un petit relais PHP posé sur votre propre hébergement.

## L'histoire du projet

Jessy Piacentini pense ce projet depuis plus de deux ans et y travaille depuis un an et demi. Il en a fait plusieurs versions d'essai et a recommencé plusieurs fois. La version 1.0.0 est la première qu'il juge prête à être publiée.

Un **pli**, c'est une lettre. **Pli Volant**, c'est la lettre qui s'envole vers chacun de vos contacts.

## Documentation

- [Guide d'utilisation](docs/guide-utilisateur.fr.md) ([PDF](docs/pdf/Pli-Volant-1.0.0-Guide-FR.pdf)) : installation, configuration, dépannage, questions fréquentes
- [Présentation en PDF](docs/pdf/Pli-Volant-1.0.0-Presentation-FR.pdf)
- [Construire depuis le code source](BUILD.md) · [Confidentialité](PRIVACY.md) · [Sécurité](SECURITY.md) · [Journal des versions](CHANGELOG.md) · [Contribuer](CONTRIBUTING.md)

## Usage responsable

N'écrivez qu'à des personnes que vous avez le droit de contacter. Dans l'Union européenne, la prospection par email auprès d'un particulier demande en général son accord préalable, et chaque destinataire doit pouvoir s'opposer simplement. Respectez aussi les conditions de votre fournisseur de messagerie et des sites que vous consultez. Vous êtes responsable de vos envois.

## Limites connues

- Interface en français uniquement.
- Fichiers sans signature d'éditeur : Windows peut afficher un avertissement.
- L'ordinateur doit rester allumé et l'application ouverte pour les envois programmés.
- Pas de mise à jour automatique.

## Licence et crédits

Copyright © 2026 Jessy Piacentini. Logiciel libre sous [GPL-3.0-only](LICENSE), sans aucune garantie. Les composants de tiers gardent leur licence : [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md). La licence ne couvre pas les noms et logos Pli Volant et Piacentini Labs. Voir aussi [CREDITS.md](CREDITS.md).
