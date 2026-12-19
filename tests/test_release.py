import pytest

import release


@pytest.mark.parametrize("tag", ["main", "latest", "v1", "v1.2.3^", "", "--help"])
def test_requires_version_tag(tag):
    with pytest.raises(SystemExit):
        release.verify_tag(tag)


@pytest.mark.parametrize("head,dirty", [("b", ""), ("a", " M server.sh")])
def test_checkout_must_match_tag(monkeypatch, head, dirty):
    replies = iter(["a", head, dirty])
    monkeypatch.setattr(release, "output", lambda *args: next(replies))
    with pytest.raises(SystemExit):
        release.verify_tag("v2.0.0")


def test_image_identity(monkeypatch):
    monkeypatch.setattr(release, "output", lambda *args: "sha256:id arm64 commit")
    release.verify_image("commit", "sha256:id")
    with pytest.raises(SystemExit):
        release.verify_image("other", "sha256:id")
    with pytest.raises(SystemExit):
        release.verify_image("commit", "sha256:other")
