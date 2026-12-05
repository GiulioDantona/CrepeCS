"""The plain-JavaScript screens: every message key they look up exists in all four languages
(a missing key shows the raw key, or English on a French screen), and the scripts parse."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from navigator.render.text import LANGS

FRONTEND = Path(__file__).resolve().parents[2] / "frontend"
SCRIPTS = ("app.js", "m.js")


def literal_keys(name):
    src = (FRONTEND / name).read_text(encoding="utf-8")
    return set(re.findall(r"\bt\(\s*\"([\w.\-]+)\"", src)) | set(re.findall(r"\bt\(\s*'([\w.\-]+)'", src))


@pytest.mark.parametrize("lang", LANGS)
def test_message_keys_exist(kb, lang):
    own = kb.messages[lang]
    for name in SCRIPTS:
        keys = literal_keys(name)
        assert keys, name
        missing = sorted(k for k in keys if k not in own)
        assert not missing, (name, lang, missing)


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js not installed")
@pytest.mark.parametrize("name", SCRIPTS)
def test_scripts_parse(name):
    r = subprocess.run(["node", "--check", str(FRONTEND / name)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
