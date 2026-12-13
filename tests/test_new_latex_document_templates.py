"""Regression checks that new documents never reuse internal Preview wrappers."""

from pathlib import Path

import yaml


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULTS = PROJECT_ROOT / "src/nd_mind_mirror/core/settings/defaults"
DEFAULT_SETTINGS = DEFAULTS / "settings.yaml"
ARTICLE_DOCUMENT = DEFAULTS / "templates/latex_document_article_template.tex"
BEAMER_DOCUMENT = DEFAULTS / "templates/latex_document_beamer_template.tex"
ARTICLE_PREVIEW = DEFAULTS / "templates/latex_preview_template.tex"
STORAGE = PROJECT_ROOT / "src/nd_mind_mirror/core/settings/storage/settings_storage.py"
YAML_SETTINGS = PROJECT_ROOT / "src/nd_mind_mirror/core/settings/yaml/yaml_settings.py"


def test_new_file_defaults_use_document_templates() -> None:
    data = yaml.safe_load(DEFAULT_SETTINGS.read_text(encoding="utf-8"))
    templates = data["new_latex_file"]["templates"]
    assert templates["Article (standard)"] == (
        "templates/latex_document_article_template.tex"
    )
    assert templates["Beamer"] == "templates/latex_document_beamer_template.tex"


def test_document_templates_do_not_contain_preview_contract() -> None:
    for path in (ARTICLE_DOCUMENT, BEAMER_DOCUMENT):
        source = path.read_text(encoding="utf-8")
        assert "\\usepackage[active,tightpage]{preview}" not in source
        assert "\\PreviewBorder" not in source
        assert "\\begin{preview}" not in source
        assert "ND_MIND_MIRROR_CONTENT" not in source


def test_preview_wrapper_keeps_tight_page_behavior() -> None:
    source = ARTICLE_PREVIEW.read_text(encoding="utf-8")
    assert "\\usepackage[active,tightpage]{preview}" in source
    assert "\\begin{preview}" in source
    assert "ND_MIND_MIRROR_CONTENT" in source


def test_migration_only_targets_old_shipped_preview_paths() -> None:
    source = STORAGE.read_text(encoding="utf-8")
    assert '"templates/latex_preview_template.tex"' in source
    assert '"templates/latex_document_article_template.tex"' in source
    assert '"templates/latex_preview_beamer_template.tex"' in source
    assert '"templates/latex_document_beamer_template.tex"' in source
    assert "Explicit custom document-template paths remain untouched" in source


def test_yaml_settings_fallback_uses_document_templates() -> None:
    source = YAML_SETTINGS.read_text(encoding="utf-8")
    assert "latex_document_article_template.tex" in source
    assert "latex_document_beamer_template.tex" in source
    fallback = source.split("if result:", 1)[1]
    assert "latex_preview_template.tex" not in fallback
    assert "latex_preview_beamer_template.tex" not in fallback


def test_german_scenario_scene_template_preserves_default_and_is_registered():
    label = "german_scenario_scene"
    relative = "templates/latex_document_german_scenario_scene_template.tex"
    data = yaml.safe_load(DEFAULT_SETTINGS.read_text(encoding="utf-8"))
    assert data["new_latex_file"]["templates"][label] == relative
    source = (DEFAULTS / relative).read_text(encoding="utf-8")
    default = ARTICLE_DOCUMENT.read_text(encoding="utf-8")
    for line in default.splitlines():
        if line.startswith((r"\usepackage", r"\input", r"\usetikzlibrary", r"\usegdlibrary", r"\bibliographystyle", r"\bibliography")):
            assert line in source
    for section in ("Szenenkopf (Scene Heading)", "Handlung (Action)", "Dialog (Dialogue)", "Übergang (Transition, optional)"):
        assert r"\section{" + section + "}" in source
    assert "FIGURENNAME" in source
    assert "Sprechweise" in source
    assert "ND_MIND_MIRROR_CONTENT" not in source


def test_german_scenario_scene_is_installed_and_available_in_picker(tmp_path):
    from nd_mind_mirror.core.settings.storage.settings_storage import SettingsStorage
    from nd_mind_mirror.core.settings.yaml.yaml_settings import YamlSettings

    project = tmp_path / "project"
    project.mkdir()
    storage = SettingsStorage(project)
    storage.legacy_data_root = tmp_path / "no_legacy"
    storage.prepare()
    templates = dict(YamlSettings(storage.settings_path).new_latex_file_templates)
    path = templates["german_scenario_scene"]
    assert path.is_file()
    assert path.read_text(encoding="utf-8") == (DEFAULTS / "templates/latex_document_german_scenario_scene_template.tex").read_text(encoding="utf-8")
    path.write_text("custom scene", encoding="utf-8")
    storage.prepare()
    assert path.read_text(encoding="utf-8") == "custom scene"
