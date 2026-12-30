from pathlib import Path


def test_unit_tests_mirror_source_modules() -> None:
    root = Path(__file__).resolve().parents[2]
    for path in (root / "tests").rglob("*.py"):
        relative = path.relative_to(root / "tests")
        if relative.parts[0] in {"fake_tk", "integration"} or path.name in {"__init__.py", "conftest.py"}:
            continue
        assert path.name.endswith("_test.py")
        module = "__init__" if path.name == "init_test.py" else path.stem.removesuffix("_test")
        source = root if relative.parts[0] == "hooks" else root / "src"
        assert (source / relative.with_name(f"{module}.py")).is_file(), relative
