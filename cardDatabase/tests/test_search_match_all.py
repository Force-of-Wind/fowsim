"""
Advanced search 'match all' options for card types and races.

Off by default the search keeps matching any of the chosen values; switched on it only
returns cards carrying every one of them, which is what people want for Addition/Rune.
"""

import pytest

from cardDatabase.views.utils.search_context import (
    advanced_search,
    get_card_type_queries,
    get_race_queries,
)


def _advanced_search_form():
    #  Imported late: the form's choices hit the database while the class body runs
    from cardDatabase.forms import AdvancedSearchForm

    return AdvancedSearchForm


def _make_card(name, card_id, card_colour, type_names=(), race_names=()):
    from cardDatabase.models.CardType import Card, Race, Type

    card = Card.objects.create(name=name, name_without_punctuation=name, card_id=card_id, rarity="R")
    card.colours.add(card_colour)
    for type_name in type_names:
        card.types.add(Type.objects.get_or_create(name=type_name)[0])
    for race_name in race_names:
        card.races.add(Race.objects.get_or_create(name=race_name)[0])
    card.recompute_grouping(save=True)
    return card


def _search(**params):
    """Run the advanced search the way the view does, from query parameters."""
    from cardDatabase.models.CardType import Race

    form = _advanced_search_form()(params)
    #  The form reads its race choices once, while the class body runs, which in a test is
    #  before any race exists. Refresh them so validation sees the ones made by the test.
    form.fields["race"].choices = [(name, name) for name in Race.objects.values_list("name", flat=True)]
    results = advanced_search(form)["cards"]
    return sorted(card.name for card in results)


@pytest.fixture
def addition_rune_cards(card_colour):
    """An addition, a rune, and one card that is both."""
    return {
        "addition": _make_card("Just An Addition", "MA-001", card_colour, ["Addition"]),
        "rune": _make_card("Just A Rune", "MA-002", card_colour, ["Rune"]),
        "both": _make_card("Addition And Rune", "MA-003", card_colour, ["Addition", "Rune"]),
    }


@pytest.mark.django_db
class TestCardTypeMatchAll:
    def test_off_by_default_matches_any_type(self, addition_rune_cards):
        assert _search(card_type=["Addition", "Rune"]) == [
            "Addition And Rune",
            "Just A Rune",
            "Just An Addition",
        ]

    def test_on_matches_only_cards_with_every_type(self, addition_rune_cards):
        assert _search(card_type=["Addition", "Rune"], card_type_match_all="on") == ["Addition And Rune"]

    def test_a_single_type_behaves_the_same_either_way(self, addition_rune_cards):
        without = _search(card_type=["Addition"])
        with_match_all = _search(card_type=["Addition"], card_type_match_all="on")
        assert without == with_match_all == ["Addition And Rune", "Just An Addition"]

    def test_match_all_still_covers_the_more_specific_types(self, card_colour):
        """'Addition' also means 'Addition:Field' and friends, in both modes."""
        _make_card("Field Rune", "MA-010", card_colour, ["Addition:Field", "Rune"])
        _make_card("Plain Field", "MA-011", card_colour, ["Addition:Field"])

        assert _search(card_type=["Addition", "Rune"], card_type_match_all="on") == ["Field Rune"]

    def test_match_all_with_nothing_selected_returns_everything(self, addition_rune_cards):
        assert _search(card_type_match_all="on") == [
            "Addition And Rune",
            "Just A Rune",
            "Just An Addition",
        ]


@pytest.mark.django_db
class TestRaceMatchAll:
    @pytest.fixture
    def race_cards(self, card_colour):
        _make_card("Only Human", "MR-001", card_colour, ["Resonator"], ["Human"])
        _make_card("Only Dragon", "MR-002", card_colour, ["Resonator"], ["Dragon"])
        _make_card("Human Dragon", "MR-003", card_colour, ["Resonator"], ["Human", "Dragon"])

    def test_off_by_default_matches_any_race(self, race_cards):
        assert _search(race=["Human", "Dragon"]) == ["Human Dragon", "Only Dragon", "Only Human"]

    def test_on_matches_only_cards_with_every_race(self, race_cards):
        assert _search(race=["Human", "Dragon"], race_match_all="on") == ["Human Dragon"]

    def test_the_two_options_are_independent(self, card_colour):
        _make_card("Human Rune Addition", "MR-010", card_colour, ["Addition", "Rune"], ["Human"])
        _make_card("Human Rune", "MR-011", card_colour, ["Rune"], ["Human"])
        _make_card("Dragon Addition Rune", "MR-012", card_colour, ["Addition", "Rune"], ["Dragon"])

        #  All types, any race
        assert _search(card_type=["Addition", "Rune"], card_type_match_all="on", race=["Human", "Dragon"]) == [
            "Dragon Addition Rune",
            "Human Rune Addition",
        ]
        #  Any type, all races
        assert _search(card_type=["Addition"], race=["Human", "Dragon"], race_match_all="on") == []


@pytest.mark.django_db
class TestQueryBuilders:
    def test_nothing_selected_builds_no_queries(self):
        assert get_card_type_queries([]) == []
        assert get_race_queries([], match_all=True) == []

    def test_any_mode_is_a_single_query_and_all_mode_is_one_each(self):
        """Chained filters are the only way to AND across a many to many."""
        assert len(get_race_queries(["Human", "Dragon"])) == 1
        assert len(get_race_queries(["Human", "Dragon"], match_all=True)) == 2
        assert len(get_card_type_queries(["Addition", "Rune"])) == 1
        assert len(get_card_type_queries(["Addition", "Rune"], match_all=True)) == 2


@pytest.mark.django_db
class TestFormDefaults:
    def test_both_options_default_to_off(self):
        form = _advanced_search_form()({})
        assert form.is_valid()
        assert form.cleaned_data["card_type_match_all"] is False
        assert form.cleaned_data["race_match_all"] is False
