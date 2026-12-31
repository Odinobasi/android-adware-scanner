from adware_scanner.checklist import checklist_complete, evaluate_checklist
from adware_scanner.models import DeviceInfo
from adware_scanner.prerequisites import sha256_file
from adware_scanner.updater import is_newer, parse_version
from pathlib import Path


def test_checklist_no_device():
    steps = evaluate_checklist([])
    assert all(not s.done for s in steps)
    assert checklist_complete(steps) is False


def test_checklist_unauthorized_needs_allow():
    steps = evaluate_checklist([DeviceInfo(serial="ABC", state="unauthorized")])
    by_key = {s.key: s for s in steps}
    assert by_key["cable"].done is True
    assert by_key["debugging"].done is True
    assert by_key["allow"].done is False
    assert checklist_complete(steps) is False


def test_checklist_authorized_complete():
    steps = evaluate_checklist([DeviceInfo(serial="ABC", state="device")])
    assert checklist_complete(steps) is True


def test_version_compare():
    assert parse_version("v1.2.3") == (1, 2, 3)
    assert is_newer("v1.0.1", "1.0.0")
    assert not is_newer("v1.0.0", "1.0.0")
    assert not is_newer("0.9.9", "1.0.0")


def test_sha256_helper(tmp_path: Path):
    path = tmp_path / "sample.bin"
    path.write_bytes(b"abc")
    assert sha256_file(path) == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
