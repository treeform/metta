from softmax.wt.profile import Mode, read_profile, write_profile


def test_roundtrip(tmp_path):
    for mode in Mode:
        write_profile(tmp_path, mode)
        assert read_profile(tmp_path) == mode


def test_file_contents(tmp_path):
    write_profile(tmp_path, Mode.nono)
    text = (tmp_path / ".wtprofile.json").read_text()
    assert text == '{"mode": "nono"}\n'
