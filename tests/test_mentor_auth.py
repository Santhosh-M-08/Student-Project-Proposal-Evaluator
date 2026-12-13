from workflows.mentor_auth import LoginThrottle, check_password, load_account, save_account


def test_account_stores_salted_hash_and_invalidates_on_replacement(tmp_path):
    path = tmp_path / "mentor.json"
    password = "example test password only"
    save_account("Mentor Test", password, path)
    first = load_account(path)
    assert first is not None
    assert password not in path.read_text()
    assert check_password(first, "Mentor Test", password)
    assert not check_password(first, "other", password)
    assert not check_password(first, "Mentor Test", "wrong")
    save_account("Mentor Test", password, path)
    second = load_account(path)
    assert second.version != first.version


def test_no_default_account_and_cooldown(tmp_path):
    path = tmp_path / "mentor.json"
    assert load_account(path) is None
    save_account("Mentor Test", "example test password only", path)
    account = load_account(path)
    throttle = LoginThrottle()
    for _ in range(5):
        assert throttle.attempt(account, "Mentor Test", "wrong") == "invalid"
    assert throttle.attempt(account, "Mentor Test", "example test password only") == "wait"
