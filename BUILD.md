# Construire Pli Volant / Building Pli Volant

Python 3.13, 64 bits.

## Lancer depuis le code source / Run from source

```
python -m venv .venv
# Windows : .venv\Scripts\activate      Linux : . .venv/bin/activate
pip install -r requirements.txt -c versions-testees.txt
python launcher.py
```

Sous Linux, ajoutez / On Linux, also run: `pip install "pywebview[pyside6]" -c versions-testees.txt`.

`PLI_VOLANT_DATA_DIR` choisit un autre dossier de données / selects another data folder.

## Tests

```
python -m unittest discover -t . tests
```

Ils utilisent un faux serveur de messagerie : aucun email ne part. Ceux du relais demandent PHP.

## Les quatre éditions / The four editions

```
pip install pyinstaller
python release.py
```

- **Windows** (avec [Inno Setup 6](https://jrsoftware.org/isdl.php)) : installeur et ZIP portable.
- **Linux** (avec `dpkg-deb` et `desktop-file-utils`) : paquet `.deb` et AppImage.

Les fichiers et leurs empreintes arrivent dans `versions/`. `outils/essai_edition.py` essaie ensuite une édition : lancement, campagne fictive et relance. Le flux [versions.yml](.github/workflows/versions.yml) fait tout cela sur GitHub.

Documents PDF : `python outils/pdf.py`. Composants de tiers : `python outils/licences.py`.
