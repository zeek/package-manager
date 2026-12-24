import os
import tempfile
from unittest.mock import MagicMock, patch

from zeekpkg.package import Package, name_from_path
from zeekpkg.source import Source


class TestGitSuffixNormalization:
    """Package names and path matching should abstract away trailing '.git' suffixes."""

    def test_name_from_path_strips_git_suffix(self) -> None:
        assert name_from_path("https://github.com/initconf/log4j.git") == "log4j"
        assert name_from_path("https://github.com/initconf/log4j") == "log4j"
        assert name_from_path("log4j.git") == "log4j"
        assert name_from_path(".git") == ".git"

    def test_package_from_source_with_git_suffix_matches_with_and_without(self) -> None:
        pkg = Package(
            git_url="https://github.com/initconf/log4j.git",
            source="zeek",
            directory="initconf",
        )
        assert pkg.name == "log4j"
        assert pkg.qualified_name() == "zeek/initconf/log4j"
        assert pkg.git_url == "https://github.com/initconf/log4j.git"
        assert pkg.matches_path("log4j")
        assert pkg.matches_path("log4j.git")
        assert pkg.matches_path("initconf/log4j")
        assert pkg.matches_path("initconf/log4j.git")
        assert pkg.matches_path("zeek/initconf/log4j")
        assert pkg.matches_path("zeek/initconf/log4j.git")
        assert not pkg.matches_path("other")

    def test_package_without_source_matches_with_and_without_git_suffix(self) -> None:
        pkg = Package(git_url="https://github.com/initconf/log4j.git")
        assert pkg.name == "log4j"
        assert pkg.matches_path("log4j")
        assert pkg.matches_path("log4j.git")
        assert pkg.matches_path("https://github.com/initconf/log4j.git")
        assert pkg.matches_path("https://github.com/initconf/log4j")

    @patch("zeekpkg.source.git_checkout")
    @patch("zeekpkg.source.git_default_branch", return_value="main")
    @patch("zeekpkg.source.git.Repo")
    def test_source_packages_with_git_suffix_in_index(
        self,
        mock_repo_cls: MagicMock,
        _mock_default_branch: MagicMock,
        _mock_checkout: MagicMock,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            branch = MagicMock()
            branch.name = "main"
            repo = MagicMock()
            repo.active_branch = branch
            repo.working_dir = tmp
            repo.git.config.return_value = "https://example.com/packages.git"
            mock_repo_cls.return_value = repo

            pkg_dir = os.path.join(tmp, "initconf")
            os.makedirs(pkg_dir)
            with open(os.path.join(pkg_dir, "zkg.index"), "w") as f:
                f.write("https://github.com/initconf/log4j.git\n")
            with open(os.path.join(tmp, "aggregate.meta"), "w") as f:
                f.write("[initconf/log4j.git]\ndescription = Log4j detector.\n")

            src = Source("zeek", tmp, "https://example.com/packages.git")
            pkgs = src.packages()

        assert len(pkgs) == 1
        assert pkgs[0].name == "log4j"
        assert pkgs[0].matches_path("log4j")
        assert pkgs[0].matches_path("log4j.git")
        assert pkgs[0].metadata.get("description") == "Log4j detector."
