from pathlib import Path


def _read_boot_script() -> str:
    return (Path(__file__).resolve().parents[3] / "devops" / "cogent" / "cogent-boot.sh").read_text()


def test_cogent_boot_cron_path_includes_local_bin() -> None:
    script = _read_boot_script()
    assert "PATH=/home/ubuntu/.local/bin:/usr/local/bin:/usr/bin:/bin" in script
    assert "* * * * * /usr/bin/python3 /home/ubuntu/cron_poller.py" in script


def test_cogent_boot_does_not_force_legacy_landlock() -> None:
    script = _read_boot_script()
    assert "use_legacy_landlock" not in script
    assert ".codex/config.toml" not in script
