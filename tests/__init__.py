"""Les tests utilisent un dossier de données temporaire et un faux serveur SMTP : rien ne part réellement."""
import atexit
import os
import shutil
import tempfile

_dir = tempfile.mkdtemp(prefix="cadenvoi-tests-")
os.environ["CADENVOI_DATA_DIR"] = _dir
atexit.register(shutil.rmtree, _dir, ignore_errors=True)
