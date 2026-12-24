import argparse
import configparser
import importlib.machinery
import importlib.util
from pathlib import Path
from types import ModuleType
from unittest.mock import MagicMock

import pytest


def _load_zkg_module() -> ModuleType:
    zkg_path = Path(__file__).resolve().parent.parent / "zkg"
    loader = importlib.machinery.SourceFileLoader("zkg_cli_test", str(zkg_path))
    spec = importlib.util.spec_from_loader("zkg_cli_test", loader)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def _make_ipkg(name: str, qname: str, is_loaded: bool = False) -> MagicMock:
    ipkg = MagicMock()
    ipkg.is_builtin.return_value = False
    ipkg.package.name = name
    ipkg.package.qualified_name.return_value = qname
    ipkg.status.is_loaded = is_loaded
    return ipkg


def _make_manager(pkg_b: MagicMock, pkg_a: MagicMock) -> MagicMock:
    manager = MagicMock()
    installed = {
        pkg_b.package.name: pkg_b,
        pkg_b.package.qualified_name(): pkg_b,
        pkg_a.package.name: pkg_a,
        pkg_a.package.qualified_name(): pkg_a,
    }
    manager.find_installed_package.side_effect = installed.get
    manager.list_depender_pkgs.side_effect = lambda n: (
        [pkg_a.package.name] if n == pkg_b.package.name else []
    )
    manager.modified_config_files.return_value = []
    manager.backup_modified_files.return_value = []
    manager.remove.return_value = True
    manager.unload.return_value = True
    return manager


def _make_args(
    packages: list[str],
    force: bool = False,
    nodeps: bool = False,
) -> argparse.Namespace:
    return argparse.Namespace(package=packages, force=force, nodeps=nodeps)


def test_remove_depended_package_aborts_on_default_no(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    zkg = _load_zkg_module()
    pkg_b = _make_ipkg("B", "/foo/B", is_loaded=False)
    pkg_a = _make_ipkg("A", "/foo/A", is_loaded=False)
    manager = _make_manager(pkg_b, pkg_a)

    prompts = []
    responses = iter(["", ""])  # Enter on Proceed? (yes), Enter on remove anyway? (no)

    def fake_input(prompt: str) -> str:
        prompts.append(prompt)
        return next(responses)

    monkeypatch.setattr("builtins.input", fake_input)

    zkg.cmd_remove(manager, _make_args(["B"]), configparser.ConfigParser(), "")

    assert len(prompts) == 2
    assert "/foo/B" in prompts[1] and "/foo/A" in prompts[1]
    assert "[N/y]" in prompts[1]
    manager.remove.assert_not_called()
    manager.unload.assert_not_called()


def test_remove_depended_package_proceeds_on_explicit_yes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    zkg = _load_zkg_module()
    pkg_b = _make_ipkg("B", "/foo/B", is_loaded=True)
    pkg_a = _make_ipkg("A", "/foo/A", is_loaded=True)
    manager = _make_manager(pkg_b, pkg_a)

    responses = iter(["y", "y"])
    monkeypatch.setattr("builtins.input", lambda _prompt: next(responses))

    zkg.cmd_remove(manager, _make_args(["B"]), configparser.ConfigParser(), "")

    manager.unload.assert_called_once_with("/foo/A")
    manager.remove.assert_called_once_with("/foo/B")


def test_remove_both_depender_and_dependency_skips_extra_prompt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    zkg = _load_zkg_module()
    pkg_b = _make_ipkg("B", "/foo/B")
    pkg_a = _make_ipkg("A", "/foo/A")
    manager = _make_manager(pkg_b, pkg_a)

    prompts = []

    def fake_input(prompt: str) -> str:
        prompts.append(prompt)
        return "y"

    monkeypatch.setattr("builtins.input", fake_input)

    zkg.cmd_remove(manager, _make_args(["A", "B"]), configparser.ConfigParser(), "")

    assert len(prompts) == 1
    assert manager.remove.call_count == 2


def test_remove_depended_package_force_and_nodeps_skip_extra_prompt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    zkg = _load_zkg_module()
    pkg_b = _make_ipkg("B", "/foo/B")
    pkg_a = _make_ipkg("A", "/foo/A")

    # --force skips all prompts
    manager_force = _make_manager(pkg_b, pkg_a)
    monkeypatch.setattr(
        "builtins.input",
        lambda _p: pytest.fail("input should not be called with --force"),
    )
    zkg.cmd_remove(
        manager_force,
        _make_args(["B"], force=True),
        configparser.ConfigParser(),
        "",
    )
    manager_force.remove.assert_called_once_with("/foo/B")

    # --nodeps only asks Proceed?
    manager_nodeps = _make_manager(pkg_b, pkg_a)
    prompts = []

    def record_prompt(prompt: str) -> str:
        prompts.append(prompt)
        return "y"

    monkeypatch.setattr("builtins.input", record_prompt)
    zkg.cmd_remove(
        manager_nodeps,
        _make_args(["B"], nodeps=True),
        configparser.ConfigParser(),
        "",
    )
    assert len(prompts) == 1
    manager_nodeps.remove.assert_called_once_with("/foo/B")
