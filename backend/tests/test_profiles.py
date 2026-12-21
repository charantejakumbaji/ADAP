PROFILE = {
    "college": "Demo College of Engineering",
    "department": "IT",
    "academic_year": 3,
    "graduation_year": 2027,
    "cgpa": 8.1,
    "skills": ["Python", "SQL"],
    "interests": ["Web development"],
    "career_goals": "Find a summer internship.",
    "active_backlogs": None,
}


def test_profile_crud_and_completion_status(client, account):
    assert client.get("me/profile").status_code == 404
    created = client.post("me/profile", json=PROFILE)
    assert created.status_code == 201
    profile = created.json()
    assert profile["profile_complete"] is True
    assert client.get("me").json()["profile_complete"] is True
    assert client.get("me/profile").json() == profile
    assert profile["active_backlogs"] is None
    assert float(profile["cgpa"]) == 8.1
    assert profile["skills"] == ["Python", "SQL"]
    assert client.post("me/profile", json=PROFILE).status_code == 409

    updated = client.patch("me/profile", json={"active_backlogs": 0, "cgpa": None})
    assert updated.status_code == 200
    assert updated.json()["version"] == profile["version"] + 1
    assert updated.json()["active_backlogs"] == 0
    assert updated.json()["cgpa"] is None
    assert updated.json()["department"] == "IT"
    assert client.get("me/profile").json() == updated.json()

    assert client.delete("me/profile").status_code == 204
    assert client.get("me/profile").status_code == 404
    current = client.get("me").json()
    assert current["id"] == account["id"]
    assert current["profile_complete"] is False


def test_student_cannot_read_or_modify_another_profile(client, account, client_factory, credentials):
    # Two independent sessions, one database. A request cannot choose its owner.
    other = client_factory(app=client.app)
    signup = other.post("auth/register", json={**credentials, "email": "second@example.org"})
    assert signup.status_code == 201
    second = signup.json()
    other.headers["X-CSRF-Token"] = second["csrf_token"]
    saved = other.post("me/profile", json={**PROFILE, "college": "Synthetic Institute"})
    assert saved.status_code == 201

    target = {"user_id": second["id"]}
    assert client.get("me/profile", params=target).status_code == 404
    assert client.post("me/profile", json={**PROFILE, **target}).status_code == 422
    assert client.post("me/profile", json=PROFILE).status_code == 201
    assert client.get("me/profile", params=target).json()["college"] == PROFILE["college"]
    assert client.patch("me/profile", json={**target, "college": "Changed"}).status_code == 422
    assert client.delete("me/profile", params=target).status_code == 204
    assert client.get("me/profile").status_code == 404
    assert other.get("me/profile").json() == saved.json()


def test_profile_requires_login_and_csrf(client, credentials):
    assert client.get("me/profile").status_code == 401
    assert client.post("me/profile", json=PROFILE).status_code == 401
    registration = client.post("auth/register", json=credentials)
    assert client.post("me/profile", json=PROFILE).status_code == 403
    client.headers["X-CSRF-Token"] = registration.json()["csrf_token"]
    assert client.post("me/profile", json=PROFILE).status_code == 201
    client.headers["X-CSRF-Token"] = "invalid"
    assert client.patch("me/profile", json={"academic_year": 4}).status_code == 403
    assert client.delete("me/profile").status_code == 403
    del client.headers["X-CSRF-Token"]
    assert client.get("me/profile").json()["academic_year"] == 3


def test_stale_tab_cannot_load_or_edit_the_next_students_profile(client, account):
    # Browser tabs share cookies, but each keeps its own session response in memory.
    second = client.post("demo/sessions").json()
    assert second["id"] != account["id"]
    assert client.get("me/profile").status_code == 403
    assert client.patch("me/profile", json={"academic_year": 1}).status_code == 403
    client.headers["X-CSRF-Token"] = second["csrf_token"]
    assert client.get("me/profile").json()["academic_year"] == 3


def test_invalid_profile_values_are_rejected_without_partial_writes(client, account):
    for invalid in (
        {"college": "  "}, {"academic_year": 7}, {"graduation_year": 1999},
        {"cgpa": 10.01}, {"cgpa": 8.123}, {"active_backlogs": -1},
    ):
        response = client.post("me/profile", json={**PROFILE, **invalid})
        assert response.status_code == 422, invalid
    assert client.get("me/profile").status_code == 404
