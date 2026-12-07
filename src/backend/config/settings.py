"""Compatibility wrapper for project-level settings."""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


ROOT_SETTINGS_PATH = Path(__file__).resolve().parents[3] / "config" / "settings.py"

if not ROOT_SETTINGS_PATH.exists():
    raise ModuleNotFoundError(f"Project settings not found: {ROOT_SETTINGS_PATH}")

spec = spec_from_file_location("_project_root_settings", ROOT_SETTINGS_PATH)
if spec is None or spec.loader is None:
    raise ModuleNotFoundError(f"Unable to load settings from: {ROOT_SETTINGS_PATH}")

module = module_from_spec(spec)
spec.loader.exec_module(module)

BASE_DIR = module.BASE_DIR
Settings = module.Settings
settings = module.settings

__all__ = ["BASE_DIR", "Settings", "settings"]
