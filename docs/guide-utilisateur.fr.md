# Guide d'utilisation

## 1. Choisir et installer une édition

Les quatre éditions ont les mêmes fonctions. Elles se trouvent sur la [page de téléchargement](https://github.com/piacentini-labs/pli-volant/releases/latest).

### Windows, édition classique

1. Ouvrez `Pli-Volant-1.0.0-Windows-installeur.exe`.
2. Suivez l'assistant. Aucun droit d'administrateur n'est nécessaire.
3. Lancez **Pli Volant** depuis le menu Démarrer.

Pour désinstaller : Paramètres de Windows, Applications, Pli Volant. Vos données restent dans `%APPDATA%\Pli-Volant` ; supprimez ce dossier si vous n'en voulez plus.

### Windows, édition portable

1. Clic droit sur `Pli-Volant-1.0.0-Windows-portable.zip`, puis **Extraire tout**. N'ouvrez rien directement depuis le ZIP.
2. Dans le dossier `Pli-Volant-portable`, double-cliquez sur `Pli-Volant.bat`.

Vous pouvez placer ce dossier sur une clé USB. Vos données restent dans son sous-dossier `data`.

### Linux, édition classique

Pour Ubuntu 22.04 ou plus récent, Debian 12 ou plus récent, et leurs dérivés :

```
sudo apt install ./Pli-Volant-1.0.0-Linux-amd64.deb
```

Lancez ensuite **Pli Volant** depuis le menu des applications, ou avec la commande `pli-volant`. Pour désinstaller : `sudo apt remove pli-volant`.

### Linux, édition portable

```
chmod +x Pli-Volant-1.0.0-Linux-portable-x86_64.AppImage
./Pli-Volant-1.0.0-Linux-portable-x86_64.AppImage
```

Vos données restent dans un dossier `data`, à côté du fichier.

### Où sont mes données ?

| Édition | Emplacement |
|---|---|
| Windows classique | `%APPDATA%\Pli-Volant` |
| Windows portable | `data`, dans le dossier du programme |
| Linux classique | `~/.local/share/pli-volant` et `~/.config/pli-volant` |
| Linux portable | `data`, à côté de l'AppImage |

**Sauvegarde :** fermez Pli Volant, puis copiez ce dossier. **Édition portable :** la clé qui protège vos mots de passe voyage avec le dossier. Quiconque obtient la clé USB peut envoyer des messages en votre nom.

## 2. Ajouter un expéditeur

Ouvrez **Expéditeurs**, puis **Ajouter**. Ces informations viennent de votre fournisseur de messagerie :

| Champ | Exemple |
|---|---|
| Nom affiché | Atelier Exemple |
| Email expéditeur | bonjour@example.com |
| Serveur SMTP et port | smtp.example.com, 587 |
| Sécurité | celle indiquée par votre fournisseur |
| Identifiant et mot de passe | ceux de la boîte d'envoi |
| Serveur IMAP | facultatif : il sert à lire les messages d'erreur reçus |

Avec Gmail et d'autres services protégés par une double validation, créez un **mot de passe d'application** chez le fournisseur : le mot de passe habituel est refusé.

## 3. Préparer la liste de contacts

Une liste est un fichier CSV avec des titres de colonnes. Le séparateur (virgule ou point-virgule) et l'encodage sont détectés seuls.

```
email;prénom;ville
alice@example.org;Alice;Lyon
bruno@example.org;Bruno;Nantes
```

Dans **Campagne**, déposez le fichier dans **Contacts CSV** et vérifiez la colonne des adresses. Pli Volant travaille sur une copie de votre fichier.

![Liste importée et message personnalisé](images/campagne.png)

## 4. Rédiger le message

Écrivez l'objet et le message. Insérez une colonne avec le menu **Variable** : `Bonjour {prénom}` devient `Bonjour Alice`.

- **Rédaction** : éditeur visuel. **Texte** et **HTML** : saisie directe. **Éditeur** : composition par blocs.
- **Modèles** : textes prêts à adapter.
- **Signature** et **Pièces jointes** : gardez leur poids raisonnable, beaucoup de serveurs refusent les messages lourds.
- **Aperçu** : montre le message réel du premier contact.
- **Test** : envoie un exemplaire à l'adresse de votre choix.
- **Sauver** : garde un brouillon.

![Aperçu du message personnalisé](images/apercu.png)

## 5. Envoyer ou programmer

Dans **Options**, réglez le délai entre deux messages et, si besoin, une limite par heure. Donnez un nom à la campagne, puis cliquez sur **Envoyer maintenant**, ou sur **Planifier** pour choisir une date.

![Envoi en cours](images/envoi.png)

- Par défaut, un expéditeur envoie au maximum **100 messages sur 24 heures**. Au-delà, la campagne attend et reprend seule. Changez ce nombre dans **Paramètres** selon les règles de votre fournisseur.
- **Rotation** : plusieurs expéditeurs se partagent la campagne.
- L'ordinateur doit rester allumé et Pli Volant ouvert. Un envoi manqué part au prochain lancement.
- **Arrêter** suspend la campagne ; elle peut être reprise depuis **Historique**.

## 6. Lire le bilan

**Historique**, puis **Bilan** : messages prévus, envoyés, refusés, désinscriptions. **Exporter** crée un fichier CSV.

« Délivrés » est une estimation : messages acceptés, moins les erreurs reçues. Aucun outil ne peut prouver qu'un message a été lu.

![Bilan d'une campagne](images/bilan.png)

## 7. Désinscriptions et liste noire

Chaque message contient un lien de désinscription. Sans relais en ligne, ce lien prépare une réponse par email ; ajoutez alors vous-même l'adresse à la **Liste noire** si la boîte n'est pas relevée par IMAP. Les adresses de la liste noire ne reçoivent plus rien.

## 8. Vérifier les adresses

**Vérification** contrôle la forme des adresses, leur domaine, leur serveur de messagerie et les adresses jetables. L'option SMTP interroge en plus les serveurs : elle est plus lente et son résultat reste indicatif.

## 9. Trouver des adresses professionnelles

- **Extraction** relève les adresses visibles sur les pages que vous indiquez.
- **Recherche B2B** cherche des entreprises par métier et par lieu dans OpenStreetMap, puis sur le web.

![Adresses trouvées sur une page](images/extraction.png)

Ces outils consultent des sites de tiers, y compris des moteurs de recherche, dont les conditions peuvent limiter la lecture automatique. Une adresse publique n'est pas une autorisation d'écrire : vérifiez votre droit de contacter chaque personne. Les données d'OpenStreetMap sont sous licence ODbL.

## 10. Suivi des ouvertures et des clics (facultatif)

Il demande un hébergement web avec PHP 8.1 ou plus récent et une adresse HTTPS.

1. **Paramètres**, **Suivi en ligne**, **Télécharger le relais**.
2. Déposez et décompressez le ZIP dans le dossier public de votre site.
3. Saisissez l'adresse, par exemple `https://votre-domaine.fr/suivi/index.php`, puis **Enregistrer et tester**.
4. Activez le suivi dans les options de la campagne.

Le relais n'enregistre ni adresse email ni adresse IP. Informez vos destinataires de ce suivi. Les ouvertures restent indicatives, car certaines messageries bloquent ou préchargent les images.

## 11. Protéger l'accès

**Paramètres**, **Sécurité** : un mot de passe peut être demandé à l'ouverture. Il protège l'écran de l'application, pas les fichiers : fermez aussi votre session et chiffrez votre disque si vos listes sont sensibles.

## 12. Dépannage

| Problème | Solution |
|---|---|
| Windows affiche « Éditeur inconnu » | Vérifiez l'empreinte du fichier, puis **Informations complémentaires** et **Exécuter quand même**. |
| Windows 11 bloque l'installeur sans autre choix | Utilisez l'édition portable. |
| « Pli Volant est déjà ouvert » | Une fenêtre utilise déjà ces données : retrouvez-la dans la barre des tâches. |
| Fenêtre vide sous Windows | Installez [Microsoft Edge WebView2](https://developer.microsoft.com/microsoft-edge/webview2/), présent d'origine dans Windows 11. |
| L'AppImage ne démarre pas | Installez FUSE 2 (`libfuse2` ou `libfuse2t64`), ou lancez-la avec `--appimage-extract-and-run`. |
| « Authentification refusée » | Vérifiez l'identifiant, le port et la sécurité ; essayez un mot de passe d'application. |
| La campagne attend | La limite sur 24 h est atteinte ou le serveur demande une pause : elle reprendra seule. |
| Les messages arrivent en indésirables | Configurez SPF, DKIM et DMARC pour votre domaine, réduisez le rythme et nettoyez la liste. |
| Les accents du CSV sont faux | Enregistrez le fichier en « CSV UTF-8 ». |

Vérifier un téléchargement sous Windows : `Get-FileHash .\nom-du-fichier`, puis comparez avec `SHA256SUMS.txt`. Sous Linux : `sha256sum -c SHA256SUMS.txt --ignore-missing`.

## 13. Questions fréquentes

**Pli Volant envoie-t-il les messages par ses propres serveurs ?** Non. Tout part par votre fournisseur de messagerie.

**Mes listes sont-elles transmises ?** Non, sauf aux serveurs nécessaires : messagerie, vérification et recherches que vous lancez. Voir la [confidentialité](https://github.com/piacentini-labs/pli-volant/blob/main/PRIVACY.md).

**Puis-je envoyer des milliers de messages par jour ?** Cela dépend de votre fournisseur. Dépasser ses limites peut faire suspendre votre boîte.

**Puis-je l'utiliser dans mon entreprise ?** Oui, gratuitement. La licence encadre la redistribution, pas l'usage.

**Existe-t-il une version macOS ?** Non.

## 14. Licence et crédits

Pli Volant 1.0.0. Créateur et développeur : **Jessy Piacentini**. Éditeur : Piacentini Labs. Copyright © 2026 Jessy Piacentini. Logiciel libre sous licence GPL-3.0-only, sans aucune garantie. Les composants de tiers gardent leur propre licence, décrite dans `THIRD-PARTY-NOTICES.md`.

Code source et signalement d'un problème : [github.com/piacentini-labs/pli-volant](https://github.com/piacentini-labs/pli-volant)
