from pathlib import Path
import yaml

BACKEND_DIR = Path(__file__).resolve().parents[1]
with (BACKEND_DIR / 'config.yaml').open(encoding='utf-8') as stream:
    settings = yaml.safe_load(stream)


def config_path(value: str) -> Path:
    path = Path(value).expanduser()
    return path if path.is_absolute() else (BACKEND_DIR / path).resolve()
