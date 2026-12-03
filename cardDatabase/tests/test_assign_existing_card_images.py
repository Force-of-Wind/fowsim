"""
Tests for the assign_existing_card_images management command.
"""

import io

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from PIL import Image

from cardDatabase.models.CardType import Card


@pytest.fixture
def media_storage(settings, tmp_path):
    """Point the default storage at a throwaway directory on disk."""
    settings.MEDIA_ROOT = str(tmp_path)
    settings.STORAGES = {
        "default": {"BACKEND": "fowsim.custom_storages.LocalMediaStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
    cards_dir = tmp_path / "cards"
    cards_dir.mkdir()
    return cards_dir


@pytest.fixture
def make_image(media_storage):
    """Write a real JPEG into the storage so the pre_save resize hook can open it."""

    def _make_image(card_id, size=(557, 778)):
        path = media_storage / f"{card_id}.jpg"
        Image.new("RGB", size, "red").save(path, "JPEG")
        return path

    return _make_image


@pytest.fixture
def make_card():
    def _make_card(card_id, name=None):
        name = name or card_id
        return Card.objects.create(name=name, name_without_punctuation=name, card_id=card_id)

    return _make_card


def run(*args, **kwargs):
    out = io.StringIO()
    call_command("assign_existing_card_images", *args, stdout=out, **kwargs)
    return out.getvalue()


@pytest.mark.django_db
class TestAssignExistingCardImages:
    def test_assigns_image_matching_card_id(self, make_card, make_image):
        card = make_card("ABC-WB-001")
        make_image("ABC-WB-001")

        output = run("--set", "ABC-WB")

        card.refresh_from_db()
        assert card._card_image
        assert card._card_image.name.startswith("cards/ABC-WB-001")
        assert "1 assigned" in output

    def test_resize_hook_normalises_the_stored_image(self, make_card, make_image):
        """The pre_save hook should bring the uploaded 557x778 source down to the library size."""
        card = make_card("ABC-WB-001")
        make_image("ABC-WB-001", size=(557, 778))

        run("--set", "ABC-WB")

        card.refresh_from_db()
        with Image.open(card._card_image) as stored:
            assert stored.size == (480, 670)

    def test_card_without_image_is_reported_and_left_alone(self, make_card, media_storage):
        card = make_card("ABC-WB-001")

        output = run("--set", "ABC-WB")

        card.refresh_from_db()
        assert not card._card_image
        assert "No image found for ABC-WB-001" in output
        assert "0 assigned" in output and "1 without an image" in output

    def test_double_sided_card_falls_back_to_front_image(self, make_card, make_image):
        make_card("ABC-WD-064")
        back = make_card("ABC-WD-064^")
        make_image("ABC-WD-064")

        output = run("--card-id", "ABC-WD-064^", "--dry-run")

        assert "ABC-WD-064^ -> cards/ABC-WD-064.jpg" in output
        back.refresh_from_db()
        assert not back._card_image

    def test_double_sided_card_prefers_its_own_image(self, make_card, make_image):
        make_card("ABC-WD-064")
        make_card("ABC-WD-064^")
        make_image("ABC-WD-064")
        make_image("ABC-WD-064^")

        output = run("--card-id", "ABC-WD-064^", "--dry-run")

        assert "ABC-WD-064^ -> cards/ABC-WD-064^.jpg" in output

    def test_j_ruler_does_not_fall_back_to_its_ruler_image(self, make_card, make_image):
        """Only "^" may be stripped - a J-Ruler must never inherit its Ruler's artwork."""
        j_ruler = make_card("ABC-WB-001J")
        make_image("ABC-WB-001")

        output = run("--card-id", "ABC-WB-001J")

        j_ruler.refresh_from_db()
        assert not j_ruler._card_image
        assert "No image found for ABC-WB-001J" in output

    def test_alternative_art_does_not_fall_back_to_base_image(self, make_card, make_image):
        alt = make_card("ABC-WB-001*")
        make_image("ABC-WB-001")

        output = run("--card-id", "ABC-WB-001*")

        alt.refresh_from_db()
        assert not alt._card_image
        assert "No image found for ABC-WB-001*" in output

    def test_set_filter_scopes_the_run(self, make_card, make_image):
        make_card("ABC-WB-001")
        make_image("ABC-WB-001")
        other = make_card("ABC-WD-001")
        make_image("ABC-WD-001")

        run("--set", "ABC-WB")

        other.refresh_from_db()
        assert not other._card_image

    def test_set_filter_does_not_bleed_into_similar_set_codes(self, make_card, make_image):
        """--set ABC-WB must not pick up ABC-WBX-001; it matches the set code, not a prefix."""
        neighbour = make_card("ABC-WBX-001")
        make_image("ABC-WBX-001")
        make_card("ABC-WB-001")
        make_image("ABC-WB-001")

        output = run("--set", "ABC-WB")

        neighbour.refresh_from_db()
        assert not neighbour._card_image
        assert "1 assigned" in output

    def test_set_filter_matches_cards_without_a_number(self, make_card, make_image):
        card = make_card("D2 Buy a Box")
        make_image("D2 Buy a Box")

        run("--set", "D2 Buy a Box")

        card.refresh_from_db()
        assert card._card_image

    def test_filters_accept_comma_separated_and_repeated_values(self, make_card, make_image):
        for card_id in ("ABC-WB-001", "ABC-WD-001", "ABC-RG-001"):
            make_card(card_id)
            make_image(card_id)
        make_card("ABC-RD-001")
        make_image("ABC-RD-001")

        output = run("--set", "ABC-WB,ABC-WD", "--set", "ABC-RG")

        assert "3 assigned" in output
        assert not Card.objects.get(card_id="ABC-RD-001")._card_image

    def test_missing_only_skips_cards_that_already_have_an_image(self, make_card, make_image):
        """Protects the hand-maintained paths such as MP01-020 -> cards/MP-020.jpg."""
        card = make_card("MP01-020")
        Card.objects.filter(pk=card.pk).update(_card_image="cards/MP-020.jpg")
        make_image("MP01-020")

        output = run("--set", "MP01", "--missing-only")

        card.refresh_from_db()
        assert card._card_image.name == "cards/MP-020.jpg"
        assert "0 assigned" in output
        assert "Skipping 1 card(s) that already have an image" in output

    def test_missing_only_with_nothing_to_do_is_not_an_error(self, make_card, make_image):
        """An already-complete set is a no-op, not a failure."""
        card = make_card("MP01-020")
        Card.objects.filter(pk=card.pk).update(_card_image="cards/MP-020.jpg")

        output = run("--set", "MP01", "--missing-only")

        assert "Checking 0 card(s)" in output
        assert "1 skipped" in output

    def test_hand_patched_path_survives_when_no_canonical_file_exists(self, make_card, media_storage):
        card = make_card("MP01-020")
        Card.objects.filter(pk=card.pk).update(_card_image="cards/MP-020.jpg")

        run("--set", "MP01")

        card.refresh_from_db()
        assert card._card_image.name == "cards/MP-020.jpg"

    def test_already_correct_cards_are_not_resaved(self, make_card, make_image):
        card = make_card("ABC-WB-001")
        Card.objects.filter(pk=card.pk).update(_card_image="cards/ABC-WB-001.jpg")
        image_path = make_image("ABC-WB-001")
        before = image_path.read_bytes()

        output = run("--set", "ABC-WB")

        assert "0 assigned" in output and "1 already correct" in output
        assert image_path.read_bytes() == before

    def test_dry_run_changes_nothing(self, make_card, make_image):
        card = make_card("ABC-WB-001")
        image_path = make_image("ABC-WB-001")
        before = image_path.read_bytes()

        output = run("--set", "ABC-WB", "--dry-run")

        card.refresh_from_db()
        assert not card._card_image
        assert "[dry-run] ABC-WB-001 -> cards/ABC-WB-001.jpg" in output
        assert image_path.read_bytes() == before

    def test_no_matching_cards_raises(self, make_card, media_storage):
        make_card("ABC-WB-001")

        with pytest.raises(CommandError):
            run("--set", "NOPE")

    def test_without_filters_every_card_is_checked(self, make_card, make_image):
        for card_id in ("ABC-WB-001", "ABC-WD-001"):
            make_card(card_id)
            make_image(card_id)

        output = run()

        assert "Checking all 2 card(s)" in output
        assert "2 assigned" in output
