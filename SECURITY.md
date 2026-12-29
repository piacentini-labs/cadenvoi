# Sécurité / Security

## Signaler une faille / Report a vulnerability

Utilisez **Security → Report a vulnerability** sur la page GitHub du projet, ou écrivez à jessypiacentini1984@gmail.com. N'ouvrez pas de ticket public et n'envoyez ni mot de passe ni liste de contacts.

*Use **Security → Report a vulnerability** on GitHub, or write to the address above. Please do not open a public issue.*

Version suivie / Supported version: 1.0.x.

## Ce qui est protégé / Design

- Le serveur interne n'écoute que sur `127.0.0.1` et refuse les requêtes venues d'autres sites.
- Les mots de passe SMTP sont chiffrés. La clé est rangée sur le même ordinateur : ce chiffrement ne protège pas contre une personne qui a accès à votre session ou à votre dossier portable.
- Listes, brouillons et journaux ne sont pas chiffrés.
- Le mot de passe facultatif protège l'interface, pas les fichiers.
- Sous Linux, si le système interdit le bac à sable de Qt WebEngine (cas d'Ubuntu 24.04), la fenêtre s'ouvre sans lui. Elle n'affiche que l'application locale.
- Lors de l'extraction, les certificats des sites visités ne sont pas vérifiés, afin de lire aussi les sites mal configurés. Aucun identifiant n'y est envoyé.
