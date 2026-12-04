"""
Deck export lists. Each target groups the deck's zones into its own sections. Only the TCG
Arena list marks paradoxical cards; only the Alceria list spells out the printing. All of
them export a card's front side and move runes parked in the ruler area where they belong.
"""

import pytest

from cardDatabase.models import DeckList
from cardDatabase.models.CardType import Card
from cardDatabase.models.DeckList import DeckListCard, DeckListZone, UserDeckListZone
from cardDatabase.templatetags.card_database_tags import (
    alceria_list,
    alceria_skipped_zones,
    tcga_list,
    untap_list,
)
from fowsim import constants as CONS


def _make_card(name, card_id, card_colour, types=(), races=()):
    card = Card.objects.create(name=name, name_without_punctuation=name, card_id=card_id, rarity="R")
    card.colours.add(card_colour)
    for card_type in types:
        card.types.add(card_type)
    for race in races:
        card.races.add(race)
    card.recompute_grouping(save=True)
    card.refresh_from_db()
    return card


@pytest.fixture
def deck_with_zones(profile, format_obj):
    decklist = DeckList.objects.create(profile=profile, name="Export Deck", deck_format=format_obj)

    def add(zone_name, card, quantity=1, position=1):
        zone, _ = DeckListZone.objects.get_or_create(name=zone_name)
        user_zone, _ = UserDeckListZone.objects.get_or_create(
            decklist=decklist, zone=zone, defaults={"position": UserDeckListZone.objects.count()}
        )
        return DeckListCard.objects.create(
            decklist=decklist, card=card, zone=user_zone, quantity=quantity, position=position
        )

    return decklist, add


def _cards_of(decklist):
    return list(
        decklist.cards.select_related("card", "zone__zone").prefetch_related("card__types", "card__races").all()
    )


@pytest.mark.django_db
class TestParadoxicalMarking:
    def test_tcga_marks_paradoxical_cards_only(self, deck_with_zones, card_colour, card_type, paradoxical_type):
        decklist, add = deck_with_zones
        normal = _make_card("Twin Soul", "EX-001", card_colour, [card_type])
        paradox = _make_card("Twin Soul", "EX-002", card_colour, [card_type, paradoxical_type])
        add("Main Deck", normal, quantity=4)
        add("Main Deck", paradox, quantity=2, position=2)

        cards = _cards_of(decklist)
        tcga = tcga_list(cards)

        assert "4 Twin Soul\n" in tcga
        assert f"2 Twin Soul{CONS.TCGA_PARADOXICAL_SUFFIX}\n" in tcga
        assert tcga.count(CONS.TCGA_PARADOXICAL_SUFFIX) == 1
        #  Bracketed, so TCG Arena can't read the marker as part of a card's name
        assert "(Paradoxical)" not in tcga

    def test_untap_never_marks_paradoxical_cards(self, deck_with_zones, card_colour, card_type, paradoxical_type):
        decklist, add = deck_with_zones
        paradox = _make_card("Twin Soul", "EX-002", card_colour, [card_type, paradoxical_type])
        add("Main Deck", paradox, quantity=2)

        untap = untap_list(_cards_of(decklist))

        assert "2 Twin Soul\n" in untap
        assert "Paradoxical" not in untap

    def test_paradoxical_marking_costs_no_extra_queries(
        self, deck_with_zones, card_colour, card_type, paradoxical_type, django_assert_num_queries
    ):
        decklist, add = deck_with_zones
        for index in range(5):
            add(
                "Main Deck",
                _make_card(f"Card {index}", f"EX-10{index}", card_colour, [card_type, paradoxical_type]),
                position=index + 1,
            )

        cards = _cards_of(decklist)  # Prefetch happens here
        with django_assert_num_queries(0):
            tcga_list(cards)


@pytest.mark.django_db
class TestExportSections:
    def test_tcga_sections(self, deck_with_zones, card_colour, card_type):
        decklist, add = deck_with_zones
        add("Ruler", _make_card("A Ruler", "EX-201", card_colour, [card_type]))
        add("Main Deck", _make_card("A Resonator", "EX-202", card_colour, [card_type]), quantity=4)
        add("Magic Stone Deck", _make_card("A Stone", "EX-203", card_colour, [card_type]), quantity=10)
        add("Side Deck", _make_card("A Sider", "EX-204", card_colour, [card_type]), quantity=3)
        add("Rune Deck", _make_card("A Rune", "EX-205", card_colour, [card_type]), quantity=2)

        tcga = tcga_list(_cards_of(decklist))

        #  Ruler, main deck and stones all go into the one maindeck section
        assert tcga.index("//maindeck") < tcga.index("//extra-deck") < tcga.index("//sideboard")
        assert "1 A Ruler\n" in tcga and "4 A Resonator\n" in tcga and "10 A Stone\n" in tcga
        assert "2 A Rune\n" in tcga
        assert "3 A Sider\n" in tcga

    def test_untap_sections(self, deck_with_zones, card_colour, card_type):
        decklist, add = deck_with_zones
        add("Ruler", _make_card("A Ruler", "EX-301", card_colour, [card_type]))
        add("Main Deck", _make_card("A Resonator", "EX-302", card_colour, [card_type]), quantity=4)
        add("Magic Stone Deck", _make_card("A Stone", "EX-303", card_colour, [card_type]), quantity=10)
        add("Side Deck", _make_card("A Sider", "EX-304", card_colour, [card_type]), quantity=3)

        untap = untap_list(_cards_of(decklist))

        assert untap.index("//deck-1") < untap.index("//play-1") < untap.index("//sideboard-1")
        assert untap.index("//sideboard-1") < untap.index("//deck-2")
        assert "1 A Ruler\n" in untap and "10 A Stone\n" in untap

    def test_empty_zones_produce_no_section(self, deck_with_zones, card_colour, card_type):
        decklist, add = deck_with_zones
        add("Main Deck", _make_card("Only Card", "EX-401", card_colour, [card_type]))

        tcga = tcga_list(_cards_of(decklist))
        untap = untap_list(_cards_of(decklist))

        assert "//sideboard" not in tcga and "//extra-deck" not in tcga and "//others" not in tcga
        assert "//play-1" not in untap and "//deck-2" not in untap

    def test_empty_deck_exports_nothing(self, profile, format_obj):
        decklist = DeckList.objects.create(profile=profile, name="Empty", deck_format=format_obj)
        assert tcga_list(_cards_of(decklist)) == ""
        assert untap_list(_cards_of(decklist)) == ""


@pytest.fixture
def rune_type():
    from cardDatabase.models.CardType import Type

    rune_type, _ = Type.objects.get_or_create(name=CONS.CARD_TYPE_RUNE)
    return rune_type


@pytest.fixture
def master_rune_type():
    from cardDatabase.models.CardType import Type

    master_rune_type, _ = Type.objects.get_or_create(name=CONS.CARD_TYPE_MASTER_RUNE)
    return master_rune_type


@pytest.fixture
def chant_type():
    from cardDatabase.models.CardType import Type

    chant_type, _ = Type.objects.get_or_create(name=CONS.CARD_TYPE_CHANT_NAMES[0])
    return chant_type


@pytest.fixture
def story_race():
    from cardDatabase.models.CardType import Race

    story_race, _ = Race.objects.get_or_create(name=CONS.CARD_RACE_STORY)
    return story_race


@pytest.fixture
def extension_rule_type():
    from cardDatabase.models.CardType import Type

    extension_type, _ = Type.objects.get_or_create(name=CONS.CARD_TYPE_EXTENSION_RULE)
    return extension_type


@pytest.mark.django_db
class TestFrontSideExport:
    def test_j_ruler_half_exports_as_its_ruler(self, deck_with_zones, card_colour, card_type):
        decklist, add = deck_with_zones
        _make_card("Pricia", "TAT-001", card_colour, [card_type])
        j_side = _make_card("Pricia [J-Ruler]", "TAT-001J", card_colour, [card_type])
        add("Ruler", j_side)

        for export in (tcga_list(_cards_of(decklist)), untap_list(_cards_of(decklist))):
            assert "1 Pricia\n" in export
            assert "J-Ruler" not in export
        assert "1 Pricia [TAT-001]\n" in alceria_list(_cards_of(decklist))

    def test_colossal_and_double_sided_halves_resolve_to_the_front(self, deck_with_zones, card_colour, card_type):
        decklist, add = deck_with_zones
        _make_card("Warden Front", "DRC-018", card_colour, [card_type])
        _make_card("Colossal Front", "RDE-060", card_colour, [card_type])
        add("Main Deck", _make_card("Warden Back", "DRC-018^", card_colour, [card_type]))
        add("Main Deck", _make_card("Colossal Back", "RDE-060J^", card_colour, [card_type]), position=2)

        alceria = alceria_list(_cards_of(decklist))
        assert "1 Warden Front [DRC-018]\n" in alceria
        assert "1 Colossal Front [RDE-060]\n" in alceria
        assert "Back" not in alceria

    def test_a_half_with_no_front_in_the_database_is_left_alone(self, deck_with_zones, card_colour, card_type):
        decklist, add = deck_with_zones
        add("Main Deck", _make_card("Orphan Back", "ZZZ-999^", card_colour, [card_type]))

        assert "1 Orphan Back [ZZZ-999^]\n" in alceria_list(_cards_of(decklist))

    def test_front_sides_cost_the_same_few_queries_whatever_the_deck_size(
        self, deck_with_zones, card_colour, card_type, django_assert_num_queries
    ):
        """One query for the front sides plus one each for their types and races, not one per card."""
        decklist, add = deck_with_zones
        for index in range(20):
            _make_card(f"Front {index:02}", f"FR-1{index:02}", card_colour, [card_type])
            add(
                "Main Deck",
                _make_card(f"Back {index:02}", f"FR-1{index:02}J", card_colour, [card_type]),
                position=index + 1,
            )

        cards = _cards_of(decklist)
        with django_assert_num_queries(3):
            alceria_list(cards)

    def test_a_deck_of_front_sides_needs_no_lookup_at_all(
        self, deck_with_zones, card_colour, card_type, django_assert_num_queries
    ):
        decklist, add = deck_with_zones
        for index in range(5):
            add(
                "Main Deck", _make_card(f"Front {index}", f"FR-20{index}", card_colour, [card_type]), position=index + 1
            )

        cards = _cards_of(decklist)
        with django_assert_num_queries(0):
            alceria_list(cards)


@pytest.mark.django_db
class TestRulerAreaShortcut:
    def test_runes_in_the_ruler_area_move_to_their_own_section(
        self, deck_with_zones, card_colour, card_type, rune_type
    ):
        decklist, add = deck_with_zones
        add("Ruler", _make_card("A Ruler", "RA-001", card_colour, [card_type]))
        add("Ruler", _make_card("A Rune", "RA-002", card_colour, [rune_type]), position=2)

        alceria = alceria_list(_cards_of(decklist))
        assert "// Ruler\n1 A Ruler [RA-001]\n" in alceria
        assert "// Rune Deck\n1 A Rune [RA-002]\n" in alceria

        tcga = tcga_list(_cards_of(decklist))
        assert "//maindeck\n1 A Ruler\n" in tcga
        assert "//extra-deck\n1 A Rune\n" in tcga

    def test_extension_rules_in_the_ruler_area_move_to_their_own_section(
        self, deck_with_zones, card_colour, card_type, extension_rule_type
    ):
        decklist, add = deck_with_zones
        add("Ruler", _make_card("A Ruler", "RA-003", card_colour, [card_type]))
        add("Ruler", _make_card("A Battleground", "CMB-000", card_colour, [extension_rule_type]), position=2)

        alceria = alceria_list(_cards_of(decklist))
        assert "// Extension Rule Area\n1 A Battleground [CMB-000]\n" in alceria
        assert "// Ruler\n1 A Ruler [RA-003]\n" in alceria

        #  TCG Arena has no extension section and keeps extension rules in the main deck
        tcga = tcga_list(_cards_of(decklist))
        assert "//maindeck\n1 A Ruler\n1 A Battleground\n" in tcga
        assert "//extra-deck" not in tcga

    def test_an_extension_rule_zone_goes_to_the_tcga_main_deck(
        self, deck_with_zones, card_colour, card_type, extension_rule_type
    ):
        """'Extension Rule' must not be swept up by the catch-all 'ex' zone match."""
        decklist, add = deck_with_zones
        add("Main Deck", _make_card("A Resonator", "RA-005", card_colour, [card_type]), quantity=4)
        add(
            "Extension Rule",
            _make_card("A Battleground", "CST-000", card_colour, [extension_rule_type]),
            position=2,
        )

        tcga = tcga_list(_cards_of(decklist))
        assert "//maindeck\n4 A Resonator\n1 A Battleground\n" in tcga
        assert "//extra-deck" not in tcga

        #  Alceria does have a section for them
        assert "// Extension Rule Area\n1 A Battleground [CST-000]\n" in alceria_list(_cards_of(decklist))

    def test_a_rune_zone_still_reaches_the_tcga_extra_deck(self, deck_with_zones, card_colour, rune_type):
        decklist, add = deck_with_zones
        add("Rune Deck", _make_card("A Rune", "RA-006", card_colour, [rune_type]), quantity=2)

        assert "//extra-deck\n2 A Rune\n" in tcga_list(_cards_of(decklist))

    def test_a_rune_in_the_rune_deck_is_not_moved_twice(self, deck_with_zones, card_colour, rune_type):
        decklist, add = deck_with_zones
        add("Rune Deck", _make_card("A Rune", "RA-004", card_colour, [rune_type]))

        assert alceria_list(_cards_of(decklist)).count("// Rune Deck") == 1


@pytest.mark.django_db
class TestStoryExtraDeck:
    """A [Grimoire] ruler's extra deck of story chants.

    People keep it in the ruler area, or in a zone of their own named 'Extra Deck'. Alceria
    reads an 'Extra Deck' or 'Rune Deck' section as the rune deck as soon as it holds anything
    that is not a story chant, so the stories need a section to themselves.
    """

    def test_story_chants_in_the_ruler_area_get_their_own_section(
        self, deck_with_zones, card_colour, card_type, chant_type, story_race
    ):
        decklist, add = deck_with_zones
        add("Ruler", _make_card("Speaker of Eternal Night", "TSW-109", card_colour, [card_type]))
        add(
            "Ruler",
            _make_card("Approaching the Truth", "TSW-087", card_colour, [chant_type], [story_race]),
            position=2,
        )
        add(
            "Ruler",
            _make_card("Scarlet's Agony", "TSW-104", card_colour, [chant_type], [story_race]),
            position=3,
        )

        alceria = alceria_list(_cards_of(decklist))
        assert "// Ruler\n1 Speaker of Eternal Night [TSW-109]\n" in alceria
        assert "// Extra Deck\n1 Approaching the Truth [TSW-087]\n1 Scarlet's Agony [TSW-104]\n" in alceria
        assert "// Rune Deck" not in alceria

    def test_a_story_chant_rune_stays_in_the_rune_deck(
        self, deck_with_zones, card_colour, chant_type, master_rune_type, story_race
    ):
        """'The Tale of the False Goddess' is a master chant-rune as well as a story."""
        decklist, add = deck_with_zones
        add(
            "Ruler",
            _make_card(
                "The Tale of the False Goddess", "QSK-036", card_colour, [chant_type, master_rune_type], [story_race]
            ),
        )

        alceria = alceria_list(_cards_of(decklist))
        assert "// Rune Deck\n1 The Tale of the False Goddess [QSK-036]\n" in alceria
        assert "// Extra Deck" not in alceria

    def test_a_story_chant_in_an_extra_deck_zone_is_not_exported_as_a_rune(
        self, deck_with_zones, card_colour, chant_type, rune_type, story_race
    ):
        """An 'Extra Deck' zone maps to the rune deck, so its stories still have to move out."""
        decklist, add = deck_with_zones
        add("Extra Deck", _make_card("Ruined Story", "TSW-146", card_colour, [chant_type], [story_race]))
        add("Extra Deck", _make_card("A Rune", "EXD-002", card_colour, [rune_type]), position=2)

        alceria = alceria_list(_cards_of(decklist))
        assert "// Extra Deck\n1 Ruined Story [TSW-146]\n" in alceria
        assert "// Rune Deck\n1 A Rune [EXD-002]\n" in alceria

    def test_a_plain_chant_in_the_ruler_area_is_not_a_story(self, deck_with_zones, card_colour, card_type, chant_type):
        decklist, add = deck_with_zones
        add("Ruler", _make_card("A Ruler", "SE-001", card_colour, [card_type]))
        add("Ruler", _make_card("A Chant", "SE-002", card_colour, [chant_type]), position=2)

        alceria = alceria_list(_cards_of(decklist))
        assert "// Ruler\n1 A Ruler [SE-001]\n1 A Chant [SE-002]\n" in alceria
        assert "// Extra Deck" not in alceria

    def test_story_chants_in_the_main_deck_stay_there(self, deck_with_zones, card_colour, chant_type, story_race):
        """A story chant is equally legal in the main deck, only the zone can tell."""
        decklist, add = deck_with_zones
        add("Main Deck", _make_card("Ruined Story", "TSW-146", card_colour, [chant_type], [story_race]), quantity=2)

        alceria = alceria_list(_cards_of(decklist))
        assert "// Main Deck\n2 Ruined Story [TSW-146]\n" in alceria
        assert "// Extra Deck" not in alceria

    def test_tcga_also_treats_story_chants_as_extra_deck_cards(
        self, deck_with_zones, card_colour, card_type, chant_type, story_race
    ):
        decklist, add = deck_with_zones
        add("Ruler", _make_card("A Ruler", "SE-020", card_colour, [card_type]))
        add("Ruler", _make_card("A Story", "SE-021", card_colour, [chant_type], [story_race]), position=2)

        tcga = tcga_list(_cards_of(decklist))
        assert "//maindeck\n1 A Ruler\n" in tcga
        assert "//extra-deck\n1 A Story\n" in tcga

    def test_a_grimoire_zone_is_the_story_extra_deck(
        self, deck_with_zones, card_colour, card_type, chant_type, story_race
    ):
        decklist, add = deck_with_zones
        add("Grimoire", _make_card("A Story", "SE-030", card_colour, [chant_type], [story_race]))
        #  Anything else in there would make Alceria read the section as the rune deck
        add("Grimoire", _make_card("A Resonator", "SE-031", card_colour, [card_type]), position=2)

        alceria = alceria_list(_cards_of(decklist))
        assert "// Main Deck\n1 A Resonator [SE-031]\n" in alceria
        assert "// Extra Deck\n1 A Story [SE-030]\n" in alceria
        assert alceria_skipped_zones(_cards_of(decklist)) == []

    def test_the_extra_deck_section_comes_after_the_main_deck(
        self, deck_with_zones, card_colour, card_type, chant_type, rune_type, story_race
    ):
        decklist, add = deck_with_zones
        add("Main Deck", _make_card("A Resonator", "SE-010", card_colour, [card_type]), quantity=4)
        add("Ruler", _make_card("A Story", "SE-011", card_colour, [chant_type], [story_race]), position=2)
        add("Rune Deck", _make_card("A Rune", "SE-012", card_colour, [rune_type]), position=3)

        alceria = alceria_list(_cards_of(decklist))
        assert alceria.index("// Main Deck") < alceria.index("// Extra Deck") < alceria.index("// Rune Deck")


@pytest.mark.django_db
class TestAlceriaFormat:
    def test_sections_use_the_comment_prefix_and_deck_order(self, deck_with_zones, card_colour, card_type):
        decklist, add = deck_with_zones
        add("Ruler", _make_card("A Ruler", "AL-001", card_colour, [card_type]))
        add("Main Deck", _make_card("A Resonator", "AL-002", card_colour, [card_type]), quantity=4, position=2)
        add("Magic Stone Deck", _make_card("A Stone", "AL-003", card_colour, [card_type]), quantity=10, position=3)
        add("Side Deck", _make_card("A Sider", "AL-004", card_colour, [card_type]), quantity=3, position=4)

        alceria = alceria_list(_cards_of(decklist))

        assert alceria == (
            "// Ruler\n1 A Ruler [AL-001]\n\n"
            "// Main Deck\n4 A Resonator [AL-002]\n\n"
            "// Magic Stones\n10 A Stone [AL-003]\n\n"
            "// Side Deck\n3 A Sider [AL-004]\n\n"
        )

    def test_same_named_cards_stay_apart_through_their_printing(
        self, deck_with_zones, card_colour, card_type, paradoxical_type
    ):
        decklist, add = deck_with_zones
        add("Main Deck", _make_card("Rukh", "AVL-035", card_colour, [card_type, paradoxical_type]))
        add("Main Deck", _make_card("Rukh", "MPR-067", card_colour, [card_type]), position=2)

        alceria = alceria_list(_cards_of(decklist))
        assert "1 Rukh [AVL-035]\n" in alceria
        assert "1 Rukh [MPR-067]\n" in alceria
        #  Alceria identifies the card by its printing, so it needs no paradoxical marker
        assert "Paradoxical" not in alceria

    def test_zones_alceria_does_not_know_are_left_out(self, deck_with_zones, card_colour, card_type):
        decklist, add = deck_with_zones
        add("Main Deck", _make_card("A Resonator", "AL-010", card_colour, [card_type]))
        add("Maybeboard", _make_card("A Maybe", "AL-011", card_colour, [card_type]), position=2)
        add("Tokens", _make_card("A Token", "AL-012", card_colour, [card_type]), position=3)

        alceria = alceria_list(_cards_of(decklist))
        assert "A Resonator" in alceria
        assert "A Maybe" not in alceria and "A Token" not in alceria
        #  The other exports still carry them, in their catch-all section
        assert "A Maybe" in tcga_list(_cards_of(decklist))

    def test_skipped_zones_are_reported_so_the_page_can_warn(self, deck_with_zones, card_colour, card_type):
        decklist, add = deck_with_zones
        add("Main Deck", _make_card("A Resonator", "AL-030", card_colour, [card_type]))
        add("Maybeboard", _make_card("A Maybe", "AL-031", card_colour, [card_type]), position=2)
        add("Tokens", _make_card("A Token", "AL-032", card_colour, [card_type]), position=3)

        assert alceria_skipped_zones(_cards_of(decklist)) == ["Maybeboard", "Tokens"]

    def test_nothing_is_reported_when_every_zone_is_exported(self, deck_with_zones, card_colour, card_type):
        decklist, add = deck_with_zones
        add("Main Deck", _make_card("A Resonator", "AL-040", card_colour, [card_type]))
        add("sideboard", _make_card("A Sider", "AL-041", card_colour, [card_type]), position=2)

        assert alceria_skipped_zones(_cards_of(decklist)) == []

    def test_a_skipped_zone_is_reported_once_however_many_cards_it_holds(self, deck_with_zones, card_colour, card_type):
        decklist, add = deck_with_zones
        add("Maybeboard", _make_card("A Maybe", "AL-050", card_colour, [card_type]))
        add("Maybeboard", _make_card("Another Maybe", "AL-051", card_colour, [card_type]), position=2)

        assert alceria_skipped_zones(_cards_of(decklist)) == ["Maybeboard"]

    def test_decorated_zone_names_still_find_their_section(self, deck_with_zones, card_colour, card_type):
        """Alceria's importer reads the heading it recognises amid extra words, so this does too.

        The longest heading in the name wins, which is how 'Main Deck Ruler [max 5]' lands in
        the main deck rather than the ruler area.
        """
        decklist, add = deck_with_zones
        add("Main Deck (40)", _make_card("A Resonator", "AL-060", card_colour, [card_type]), quantity=4)
        add("Magic Stone Deck (10)", _make_card("A Stone", "AL-061", card_colour, [card_type]), quantity=10, position=2)
        add("Extension Zone", _make_card("A Battleground", "AL-062", card_colour, [card_type]), position=3)
        add("Main Deck Ruler [max 5]", _make_card("A Ruler Thing", "AL-063", card_colour, [card_type]), position=4)

        alceria = alceria_list(_cards_of(decklist))
        assert "// Main Deck\n4 A Resonator [AL-060]\n1 A Ruler Thing [AL-063]\n" in alceria
        assert "// Magic Stones\n10 A Stone [AL-061]\n" in alceria
        assert "// Extension Rule Area\n1 A Battleground [AL-062]\n" in alceria
        assert alceria_skipped_zones(_cards_of(decklist)) == []

    def test_a_decorated_extension_zone_is_not_read_as_a_tcga_extra_deck(
        self, deck_with_zones, card_colour, extension_rule_type
    ):
        """'Extension Zone' used to be swept up by a substring match on 'ex'."""
        decklist, add = deck_with_zones
        add("Extension Zone", _make_card("A Battleground", "AL-070", card_colour, [extension_rule_type]))

        tcga = tcga_list(_cards_of(decklist))
        assert "//maindeck\n1 A Battleground\n" in tcga
        assert "//extra-deck" not in tcga

    def test_tcga_zones_are_resolved_the_same_way(self, deck_with_zones, card_colour, card_type, rune_type):
        """Both exports read a zone's name with the same matcher, so TCG Arena gets this too."""
        decklist, add = deck_with_zones
        add("Main Deck (40)", _make_card("A Resonator", "AL-090", card_colour, [card_type]), quantity=4)
        add("Magic Stone Deck (10)", _make_card("A Stone", "AL-091", card_colour, [card_type]), quantity=10, position=2)
        add("Rune Deck (5 cards)", _make_card("A Rune", "AL-092", card_colour, [rune_type]), quantity=2, position=3)
        add("Side Deck [max 15]", _make_card("A Sider", "AL-093", card_colour, [card_type]), quantity=3, position=4)

        tcga = tcga_list(_cards_of(decklist))
        assert "//maindeck\n4 A Resonator\n10 A Stone\n" in tcga
        assert "//extra-deck\n2 A Rune\n" in tcga
        assert "//sideboard\n3 A Sider\n" in tcga
        assert "//others" not in tcga

    def test_a_zone_that_merely_contains_ex_is_not_a_tcga_extra_deck(self, deck_with_zones, card_colour, card_type):
        """The old substring match read any name holding 'ex' as the extra deck."""
        decklist, add = deck_with_zones
        add("Experiments", _make_card("A Test Card", "AL-100", card_colour, [card_type]))

        tcga = tcga_list(_cards_of(decklist))
        assert "//others\n1 A Test Card\n" in tcga
        assert "//extra-deck" not in tcga

    def test_a_name_that_only_ends_in_deck_is_still_left_out(self, deck_with_zones, card_colour, card_type):
        """'deck' alone names the main deck, but it is in every zone's name - it can't decide one."""
        decklist, add = deck_with_zones
        add("Trade Deck", _make_card("A Trade", "AL-080", card_colour, [card_type]))

        assert alceria_skipped_zones(_cards_of(decklist)) == ["Trade Deck"]
        assert "A Trade" not in alceria_list(_cards_of(decklist))

    def test_a_zone_named_deck_is_the_main_deck(self, deck_with_zones, card_colour, card_type):
        decklist, add = deck_with_zones
        add("Deck", _make_card("A Resonator", "AL-081", card_colour, [card_type]), quantity=4)

        assert "// Main Deck\n4 A Resonator [AL-081]\n" in alceria_list(_cards_of(decklist))

    def test_zone_names_are_matched_case_and_spelling_insensitively(self, deck_with_zones, card_colour, card_type):
        decklist, add = deck_with_zones
        add("sideboard", _make_card("A Sider", "AL-020", card_colour, [card_type]), quantity=3)
        add("Stone Deck", _make_card("A Stone", "AL-021", card_colour, [card_type]), quantity=10, position=2)

        alceria = alceria_list(_cards_of(decklist))
        assert "// Side Deck\n3 A Sider [AL-020]\n" in alceria
        assert "// Magic Stones\n10 A Stone [AL-021]\n" in alceria

    def test_empty_deck_exports_nothing(self, profile, format_obj):
        decklist = DeckList.objects.create(profile=profile, name="Empty", deck_format=format_obj)
        assert alceria_list(_cards_of(decklist)) == ""
