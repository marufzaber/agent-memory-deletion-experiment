"""Load an experiment folder's run.py / analyze.py under a unique module name (every folder has its own run.py
and analyze.py), with that folder first on sys.path for its sibling modules."""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(folder: str, module: str):
    d = ROOT / folder
    if str(d) not in sys.path:
        sys.path.insert(0, str(d))
    name = f"{folder.replace('-', '_')}_{module}"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, d / f"{module}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def keep_dir(test_file: str) -> Path:
    """A fresh data folder under data/tests/ that survives the run, so a failed mini-run can be inspected."""
    import shutil
    d = ROOT / "data" / "tests" / Path(test_file).stem
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    return d
