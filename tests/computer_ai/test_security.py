import pytest

from computer_ai.security import hash_password, verify_password, validate_action


def test_password_hash_uses_salt_and_verifies():
    first = hash_password("correct horse battery staple")
    second = hash_password("correct horse battery staple")
    assert first != second
    assert verify_password("correct horse battery staple", first)
    assert not verify_password("wrong password", first)


@pytest.mark.parametrize("action,params", [
    ("click", {"x": 10, "y": 20}),
    ("type", {"text": "hello"}),
    ("scroll", {"delta_y": 300}),
    ("screenshot", {}),
    ("wait", {"seconds": 1}),
])
def test_supported_desktop_actions_are_validated(action, params):
    assert validate_action(action, params)["action"] == action


@pytest.mark.parametrize("action,params", [
    ("run", {"command": "rm -rf /"}),
    ("delete", {"path": "/"}),
    ("paste", {"text": "untrusted"}),
    ("unknown", {}),
])
def test_dangerous_or_unknown_actions_are_rejected(action, params):
    with pytest.raises(ValueError):
        validate_action(action, params)
