"""
Deck tags: a deck's owner picks up to CONS.DECK_TAG_MAX tags from a fixed list, the tags show
as chips wherever the deck is listed, and both deck lists can be filtered by them.
"""

import json

import pytest
from django.urls import reverse

from cardDatabase.models import DeckList, DeckTag, Profile
from cardDatabase.models.DeckTag import deck_tag_defaults, seed_deck_tags
from cardDatabase.views.utils.deck_tags import clean_deck_tags
from fowsim import constants as CONS


def _save(client, decklist, **extra):
    payload = {
        "decklist_data": {"name": decklist.name, "comments": "", "zones": []},
        "is_public": True,
        "deck_format": decklist.deck_format.name,
        **extra,
    }
    return client.post(
        reverse("cardDatabase-save-decklist", kwargs={"decklist_id": decklist.pk}),
        data=json.dumps(payload),
        content_type="application/json",
    )


@pytest.fixture(autouse=True)
def deck_tags(request):
    """The tests run without migrations, so the tags a migration would create are made here."""
    if request.node.get_closest_marker("django_db"):
        request.getfixturevalue("db")
        seed_deck_tags()


@pytest.fixture
def own_deck(authenticated_client, format_obj):
    profile, _ = Profile.objects.get_or_create(user=authenticated_client.user)
    return DeckList.objects.create(profile=profile, name="Tagged Deck", deck_format=format_obj)


def _slugs(decklist):
    return list(decklist.tags.values_list("slug", flat=True))


def _set_tags(decklist, slugs):
    decklist.tags.set(DeckTag.objects.filter(slug__in=slugs))


class TestTagDefaults:
    def test_slugs_are_unique(self):
        slugs = [row[0] for row in deck_tag_defaults()]
        assert len(slugs) == len(set(slugs))

    def test_every_combination_of_two_or_more_attributes_has_exactly_one_name(self):
        from itertools import combinations

        named = [
            frozenset(attributes)
            for _name, attributes in CONS.DECK_TAG_COLOUR_DEFAULTS
            if attributes != CONS.ATTRIBUTE_VOID_CODE
        ]
        wanted = {
            frozenset(combination)
            for size in range(2, len(CONS.ATTRIBUTE_CODES) + 1)
            for combination in combinations(CONS.ATTRIBUTE_CODES, size)
        }

        assert len(named) == len(set(named))
        assert set(named) == wanted

    def test_a_colour_tag_is_keyed_by_its_attributes_not_its_name(self):
        slugs = {row[1]: row[0] for row in deck_tag_defaults()}

        assert slugs["Heat Ray"] == "light-fire"
        assert slugs["Kernlos"] == "no-attribute"


@pytest.mark.django_db
class TestSeedingAndRenaming:
    def test_seeding_twice_adds_nothing(self):
        seed_deck_tags()

        assert DeckTag.objects.count() == len(deck_tag_defaults())

    def test_seeding_keeps_a_name_changed_in_the_database(self):
        DeckTag.objects.filter(slug="light-fire").update(name="Protopaterpolis")
        DeckTag.objects.filter(slug="burn").delete()

        seed_deck_tags()

        assert DeckTag.objects.get(slug="light-fire").name == "Protopaterpolis"
        assert DeckTag.objects.filter(slug="burn").exists()

    def test_a_renamed_tag_stays_on_its_decks_and_shows_the_new_name(self, authenticated_client, own_deck):
        _set_tags(own_deck, ["light-fire"])
        DeckTag.objects.filter(slug="light-fire").update(name="Protopaterpolis")

        url = reverse("cardDatabase-view-decklist", kwargs={"decklist_id": own_deck.pk})
        content = authenticated_client.get(url).content.decode()

        assert "Protopaterpolis" in content
        assert "Heat Ray" not in content
        assert "tags=light-fire" in content


@pytest.mark.django_db
class TestCleanDeckTags:
    def test_drops_unknown_and_repeated_tags(self):
        assert [tag.slug for tag in clean_deck_tags(["burn", "not-a-tag", "burn", 7, None])] == ["burn"]

    def test_orders_tags_by_their_position(self):
        tags = clean_deck_tags(["fire-wind", "burn", "casual"])

        assert [tag.slug for tag in tags] == ["casual", "burn", "fire-wind"]

    def test_anything_but_a_list_is_no_tags(self):
        assert clean_deck_tags("burn") == []
        assert clean_deck_tags(None) == []


@pytest.mark.django_db
class TestSavingTags:
    def test_save_stores_the_tags(self, authenticated_client, own_deck):
        response = _save(authenticated_client, own_deck, tags=["fire-wind", "beatdown", "bogus"])

        assert response.status_code == 200
        own_deck.refresh_from_db()
        assert _slugs(own_deck) == ["beatdown", "fire-wind"]

    def test_save_without_tags_keeps_the_ones_the_deck_has(self, authenticated_client, own_deck):
        _set_tags(own_deck, ["jank"])

        assert _save(authenticated_client, own_deck).status_code == 200
        own_deck.refresh_from_db()
        assert _slugs(own_deck) == ["jank"]

    def test_save_with_an_empty_list_clears_the_tags(self, authenticated_client, own_deck):
        _set_tags(own_deck, ["jank"])

        assert _save(authenticated_client, own_deck, tags=[]).status_code == 200
        own_deck.refresh_from_db()
        assert _slugs(own_deck) == []

    def test_more_tags_than_the_limit_are_refused(self, authenticated_client, own_deck):
        too_many = [row[0] for row in deck_tag_defaults()][: CONS.DECK_TAG_MAX + 1]

        response = _save(authenticated_client, own_deck, tags=too_many, decklist_data={"name": "Renamed"})

        assert response.status_code == 400
        own_deck.refresh_from_db()
        assert _slugs(own_deck) == []
        assert own_deck.name == "Tagged Deck"

    def test_copy_keeps_the_tags(self, authenticated_client, own_deck):
        _set_tags(own_deck, ["combo", "water-darkness"])

        authenticated_client.get(reverse("cardDatabase-copy-decklist", kwargs={"decklist_id": own_deck.pk}))

        copy = DeckList.objects.exclude(pk=own_deck.pk).get()
        assert _slugs(copy) == ["combo", "water-darkness"]


@pytest.mark.django_db
class TestFilteringByTags:
    @pytest.fixture
    def decks(self, own_deck, format_obj, card):
        """Three public decks; the search leaves out decks without cards, so each gets one."""
        from cardDatabase.models.DeckList import DeckListCard, DeckListZone, UserDeckListZone

        zone, _ = DeckListZone.objects.get_or_create(name="Main Deck")
        decks = {}
        for name, tags in (("Both", ["burn", "light-fire"]), ("Burn Only", ["burn"]), ("Untagged", [])):
            deck = DeckList.objects.create(profile=own_deck.profile, name=name, deck_format=format_obj)
            _set_tags(deck, tags)
            user_zone = UserDeckListZone.objects.create(decklist=deck, zone=zone, position=0)
            DeckListCard.objects.create(decklist=deck, card=card, zone=user_zone, position=1, quantity=1)
            decks[name] = deck
        return decks

    def _names(self, response):
        return {deck.name for deck in response.context["decklists"]}

    def test_deck_search_needs_every_selected_tag(self, client, decks):
        url = reverse("cardDatabase-decklist-search")

        one_tag = client.get(url, {"form_type": "decklist-form", "tags": ["burn"]})
        two_tags = client.get(url, {"form_type": "decklist-form", "tags": ["burn", "light-fire"]})

        assert self._names(one_tag) == {"Both", "Burn Only"}
        assert self._names(two_tags) == {"Both"}

    def test_deck_search_without_tags_finds_all(self, client, decks):
        response = client.get(reverse("cardDatabase-decklist-search"), {"form_type": "decklist-form"})

        assert {"Both", "Burn Only", "Untagged"} <= self._names(response)

    def test_user_decklists_filter_by_tag(self, authenticated_client, decks):
        url = reverse("cardDatabase-view-users-decklist", kwargs={"username": authenticated_client.user.username})

        response = authenticated_client.get(url, {"form_type": "decklist-form", "tags": ["light-fire"]})

        assert self._names(response) == {"Both"}

    def test_chips_show_on_the_tiles_and_the_deck_view(self, authenticated_client, decks):
        user_url = reverse("cardDatabase-view-users-decklist", kwargs={"username": authenticated_client.user.username})
        view_url = reverse("cardDatabase-view-decklist", kwargs={"decklist_id": decks["Both"].pk})

        for url in (user_url, view_url):
            content = authenticated_client.get(url).content.decode()
            assert "deck-tag-playstyle" in content
            assert "Heat Ray" in content
