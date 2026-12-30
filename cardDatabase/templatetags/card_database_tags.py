import ast
import json
import random
import re
import unicodedata

from django import template
from django.utils.safestring import mark_safe
from django.utils.html import escape
from django.templatetags.static import static
from django.urls import reverse
from django.db.models import Sum, Q
from django.forms import BoundField

from cardDatabase.management.commands.importjson import remove_punctuation
from cardDatabase.views.utils.search_context import searchable_set_and_name
from fowsim import constants as CONS
from cardDatabase.models.CardType import Card
from cardDatabase.models.DeckList import DeckList
from cardDatabase.models.DeckTag import DeckTag
from cardDatabase.models.Spoilers import SpoilerSeason

register = template.Library()

# Comes before the name of a God's Art in ability texts, e.g. God's Art "Binding Chain" {U}{B}: ...
GODS_ART = "God's Art "

WILL_TYPE_TO_FILENAMES = {
    CONS.ATTRIBUTE_FIRE_CODE: "fire.png",
    CONS.ATTRIBUTE_DARKNESS_CODE: "darkness.png",
    CONS.ATTRIBUTE_LIGHT_CODE: "light.png",
    CONS.ATTRIBUTE_WATER_CODE: "water.png",
    CONS.ATTRIBUTE_WIND_CODE: "wind.png",
    CONS.ATTRIBUTE_VOID_CODE: "void.png",
    CONS.WILL_MOON_CODE: "moon.png",
    CONS.WILL_TIME_CODE: "time.png",
    "0": "0.png",
    "1": "1.png",
    "2": "2.png",
    "3": "3.png",
    "4": "4.png",
    "5": "5.png",
    "6": "6.png",
    "7": "7.png",
    "8": "8.png",
    "9": "9.png",
    "10": "10.png",
    "11": "11.png",
    "12": "12.png",
    "13": "13.png",
    "14": "14.png",
    "15": "15.png",
    "16": "16.png",
    "17": "17.png",
    "18": "18.png",
    "19": "19.png",
    "20": "20.png",
    "X": "X.png",
    "Y": "Y.png",
    "Z": "Z.png",
}


@register.simple_tag
def format_cost_text(text):
    for attr in WILL_TYPE_TO_FILENAMES:
        text = text.replace("{%s}" % attr, attribute_to_img_html(attr))

    return mark_safe(text)


@register.simple_tag
def format_attribute_text(attr):
    return attribute_to_img_html(attr)


@register.simple_tag
def attribute_to_img_html(attr):
    return mark_safe('<img class="cost-img" src="%s" alt="{%s}">' % (attribute_to_img_src(attr), attr))


@register.simple_tag
def attribute_to_img_src(attr):
    return mark_safe(static("img/costs/" + WILL_TYPE_TO_FILENAMES[str(attr)]))


@register.simple_tag
def datetime_to_timestamp(datetime):
    return datetime.timestamp()


@register.filter(name="field_")
def field_(self, name):
    """
    Get a form field starting with _.
    Taken near directly from Djano > forms.
    Returns a BoundField with the given name.
    """
    try:
        field = self.fields[name]
    except KeyError:
        raise KeyError("Key %r not found in '%s'" % (name, self.__class__.__name__))
    return BoundField(self, field, name)


def make_bubble_html(text):
    content = text[1:-1]  # Strip '[]' from the ends
    if content.split(" ")[-1].upper() in ["TURN", "TIMING", "GAME"]:
        return '<div class="bubble-text restrict">%s</div>' % content
    else:
        return '<div class="bubble-text">%s</div>' % content


def make_bubbles(text):
    matches = re.findall(r"\[[^\]]*\]", text)
    for match in matches:
        if "/" not in match:  # Skip any ATK/DEF
            text = text.replace(match, make_bubble_html(match))
    return text


def add_rest_icon(text):
    rest_url = static("img/rest.png")
    return text.replace("{Rest}", f'<img class="ability-rest-icon" src="{rest_url}" alt="{{Rest}}">')


def escape_tags(text):
    text = text.replace("<", "&lt;")
    text = text.replace(">", "&gt;")
    return text


def replace_newlines(text):
    return text.replace("\n", "<br />")


def replace_angled_brackets(text):
    matches = re.findall(r"&lt;&lt;[\w]+&gt;&gt;", text)
    for match in matches:
        text = text.replace(match, f'<b>‹‹{match[len("&lt;&lt;"):-len("&gt;&gt;")]}››</b>')

    return text


@register.simple_tag
def format_ability_text(text):
    text = escape_tags(text)  # Must be first to escape <> before mark_safe e.g. "Force Resonance <Chaos>"
    text = replace_angled_brackets(text)
    text = format_cost_text(text)
    text = make_bubbles(text)
    text = add_rest_icon(text)
    text = add_card_reference_links(text)
    text = replace_newlines(text)
    return mark_safe(text)


@register.simple_tag
def card_id_to_url(card_id):
    return reverse("cardDatabase-view-card", kwargs={"card_id": card_id})


@register.simple_tag
def referenced_card_img_html(card):
    other_sides = card.other_sides
    if other_sides:
        output = ""
        output += '<div class="multi-hovered-img">'
        output += f'<img class="hover-card-img" src="{card.card_image.url}"/>'
        for other_card in other_sides:
            output += f'<img class="hover-card-img" src="{other_card.card_image.url}"/>'
        output += "</div>"
    else:
        output = f'<img class="hover-card-img" src="{card.card_image.url}"/>'
    return mark_safe(output)


def add_card_reference_links(ability_text):
    def link_card(match):
        name = match.group("card_name")
        # God's Art names can be the same as a card's name, but don't refer to that card
        card = Card.objects.filter(name=name).first() if name else None
        if card is None:
            return match.group(0)
        card_url = card_id_to_url(card.card_id)
        return (
            f'{match.group("space")}"<a class="referenced-card" href="{card_url}">'
            f'{card.name}{referenced_card_img_html(card)}</a>"'
        )

    return re.sub(rf'{GODS_ART}"[^"]+"|(?P<space>\s)"(?P<card_name>[^"]+)"', link_card, ability_text)


@register.simple_tag
def advanced_form_is_in_data(form_values, value, default_value, success_value):
    if not form_values:
        return default_value
    elif form_values and value in form_values:
        return success_value
    return ""


@register.simple_tag
def text_exactness_is_in_data(form_values, value):
    default_value = ""
    if value == CONS.TEXT_CONTAINS_ALL:
        default_value = "checked"
    return advanced_form_is_in_data(form_values, value, default_value, "checked")


@register.simple_tag
def text_search_fields_is_in_data(form_values, value):
    default_value = ""
    if value in ["name", "races__name", "ability_texts__text"]:
        default_value = "checked"
    return advanced_form_is_in_data(form_values, value, default_value, "checked")


@register.simple_tag
def colour_match_is_in_data(form_values, value):
    default_value = ""
    if value in [CONS.DATABASE_COLOUR_MATCH_ANY]:
        default_value = "checked"
    return advanced_form_is_in_data(form_values, value, default_value, "checked")


@register.simple_tag
def sort_by_is_in_data(form_values, value):
    default_value = ""
    if value in [CONS.DATABASE_SORT_BY_MOST_RECENT]:
        default_value = "checked"
    return advanced_form_is_in_data(form_values, value, default_value, "checked")


@register.simple_tag
def pick_period_is_in_data(form_value, value):
    default_value = ""
    if value in [str(CONS.PICK_PERIOD_NINETY_DAYS)]:
        default_value = "checked"
    if not form_value:
        return default_value
    elif value == form_value:
        return "checked"
    return ""


@register.simple_tag
def get_random_chibi(category):
    return static(f"img/chibis/{category}/{random.choice(CONS.CHIBI_NAMES)}.png")


@register.filter
def card_referenced_by(card):
    # Ignore abilities where the name is only the name of a God's Art
    return Card.objects.filter(ability_texts__text__regex=rf'(?<!{GODS_ART})"{re.escape(card.name)}"')


@register.simple_tag
def format_id_text(text):
    return text.replace(CONS.DOUBLE_SIDED_CARD_CHARACTER, "*")


_JSON_SCRIPT_ESCAPES = {
    ord("<"): "\\u003C",
    ord(">"): "\\u003E",
    ord("&"): "\\u0026",
    ord("'"): "\\u0027",
}


def json_for_script(obj):
    """
    Serialise obj as JSON that is safe to embed directly inside a <script> block.
    Escaping <, >, & and ' stops user-controlled strings (e.g. deck zone names) from closing the script tag
    ("</script>") or breaking out of a surrounding JS string literal. The escapes are valid JSON/JS, so the
    parsed values are unchanged.
    """
    return mark_safe(json.dumps(obj).translate(_JSON_SCRIPT_ESCAPES))


@register.simple_tag
def dict_to_json(dict_obj):
    return json_for_script(ast.literal_eval(str(dict_obj)))


@register.simple_tag
def map_tags(card):
    output = []
    for tag in card.card.tag.all():
        output.append(tag.id)
    if len(output) > 0:
        return json_for_script(ast.literal_eval(str(output)))
    else:
        return ""


@register.simple_tag
def has_tags(card):
    if len(card.card.tag.all()) > 0 and card.zone.zone.name != "Side Deck":
        return True
    else:
        return False


@register.simple_tag
def cards_to_json(cards):
    output_cards = []
    for card in cards:
        simple_card = {
            "name": card.card.name_without_punctuation,
            "zone": card.zone.zone.name,
            "cost": card.card.cost,
            "img": card.card.card_image.url,
            "quantity": card.quantity,
        }
        output_cards.append(simple_card)
    return dict_to_json(output_cards)


@register.simple_tag
def colours_to_imgs(colours):
    output = ""
    for colour in colours:
        output += attribute_to_img_html(colour)
    return mark_safe(output)


def _deck_tag_pip_style(attribute_codes):
    """The pip of a colours tag: a disc split evenly between the attributes it stands for."""
    colours = [f"var(--deck-tag-attr-{code})" for code in attribute_codes]
    if len(colours) == 1:
        return f"background: {colours[0]}"
    if len(colours) == 2:
        return f"background: linear-gradient(90deg, {colours[0]} 50%, {colours[1]} 50%)"
    step = 360 / len(colours)
    slices = [f"{colour} {round(i * step)}deg {round((i + 1) * step)}deg" for i, colour in enumerate(colours)]
    return f"background: conic-gradient({', '.join(slices)})"


def _deck_tag_view(tag):
    """What the templates need of a DeckTag."""
    is_colours = tag.group == CONS.DECK_TAG_GROUP_COLOURS
    names = tag.attribute_names
    return {
        "slug": tag.slug,
        "label": tag.name,
        "group": tag.group,
        "icon": tag.icon,
        "pip_style": _deck_tag_pip_style(tag.attributes) if is_colours else "",
        #  The colour names are lore, so the chip spells out which attributes they stand for
        "hint": (" / ".join(names) if len(names) > 1 else "No attribute") if is_colours else "",
        #  Which block of the picker the tag sits in: colours split by how many attributes
        "section": f"{len(names)} attributes" if 1 < len(names) < 5 else tag.group,
    }


DECK_TAG_SECTIONS = [
    (CONS.DECK_TAG_GROUP_INTENT, "Intent"),
    (CONS.DECK_TAG_GROUP_BUILD, "Build"),
    (CONS.DECK_TAG_GROUP_PLAYSTYLE, "Playstyle"),
    ("2 attributes", "Two colours"),
    ("3 attributes", "Three colours"),
    ("4 attributes", "Four colours"),
    (CONS.DECK_TAG_GROUP_COLOURS, "Five colours or none"),
]


@register.inclusion_tag("cardDatabase/html/deck_tags.html")
def deck_tags(decklist, limit=0, username=""):
    """
    The deck's tags as chips. Each chip links to the decks sharing that tag: the decks of
    `username` when one is given, every public deck otherwise. With a limit, the tags past it
    fold into a "+n" chip. A list of decks should prefetch "tags".
    """
    tags = [_deck_tag_view(tag) for tag in decklist.tags.all()]
    shown = tags[:limit] if limit else tags
    if username:
        filter_url = reverse("cardDatabase-view-users-decklist", kwargs={"username": username})
    else:
        filter_url = reverse("cardDatabase-decklist-search")
    return {
        "tags": shown,
        "hidden_tags": [tag["label"] for tag in tags[len(shown) :]],
        "filter_url": filter_url,
    }


@register.inclusion_tag("cardDatabase/html/deck_tag_picker.html")
def deck_tag_picker(selected=None, max_tags=0, picker_id="", button_label="Tags", title="Deck tags"):
    """
    A button showing the tags picked so far, and the dialog it opens to pick them in. `selected`
    is the slugs picked, or a deck whose tags are. With max_tags the dialog stops at that many
    (see deck_tags.js). The checkboxes are named "tags", so inside a form they submit with it.
    """
    if isinstance(selected, DeckList):
        selected = selected.tags.values_list("slug", flat=True)
    selected = set(selected or [])
    tags = [_deck_tag_view(tag) for tag in DeckTag.objects.all()]
    sections = [
        {
            "label": label,
            "tags": [{**tag, "selected": tag["slug"] in selected} for tag in tags if tag["section"] == key],
        }
        for key, label in DECK_TAG_SECTIONS
    ]
    return {
        "sections": sections,
        "max_tags": max_tags,
        "picker_id": picker_id,
        "button_label": button_label,
        "title": title,
    }


@register.simple_tag
def deck_tag_max():
    return CONS.DECK_TAG_MAX


@register.simple_tag
def decklist_card_count(decklist):
    return decklist.cards.aggregate(Sum("quantity"))["quantity__sum"] or 0


#  ---------------------------------------------------------------------------
#  Deck exports
#
#  Every target groups the deck's zones into its own sections. Two rules are shared:
#  a card is always exported as its front side, and runes/extension rules that people
#  park in the ruler area are moved to the section they really belong to.
#  ---------------------------------------------------------------------------

_RULER_AREA_RUNE_TYPES = {CONS.CARD_TYPE_RUNE, CONS.CARD_TYPE_MASTER_RUNE}
_CHANT_TYPES = set(CONS.CARD_TYPE_CHANT_NAMES)
#  Latin letters that don't decompose into a base letter plus an accent
_ZONE_HEADING_LIGATURES = {"æ": "ae", "œ": "oe", "ß": "ss", "ø": "o", "ð": "d", "þ": "th", "ł": "l"}


def _normalise_zone_heading(name):
    """Lower cased, accents folded, punctuation dropped, runs of whitespace collapsed.

    The same shape as Alceria's own NormalizeName, so a zone name is read here the way its
    importer will read it. Punctuation leaves no space behind, so 'J-Ruler' is 'jruler'.
    """
    folded = []
    for character in unicodedata.normalize("NFD", name):
        if unicodedata.category(character) == "Mn":
            continue  # Combining accent left over from the decomposition
        lowered = character.lower()
        if lowered in _ZONE_HEADING_LIGATURES:
            folded.append(_ZONE_HEADING_LIGATURES[lowered])
        elif character.isalnum():
            folded.append(lowered)
        elif character.isspace():
            folded.append(" ")
    return re.sub(r"\s+", " ", "".join(folded)).strip()


_ZONE_BY_NORMALISED_HEADING = {
    _normalise_zone_heading(heading): zone for heading, zone in CONS.ALCERIA_ZONE_BY_HEADING.items()
}
#  Longest first, so 'magic stone deck' beats the bare 'stone' the way Alceria's importer
#  resolves it. 'deck' is left out: nearly every zone's name ends in it, so containing it
#  proves nothing - it would read 'Extra Deck' as the main deck.
_ZONE_HEADING_WORDS_BY_LENGTH = sorted(
    (
        (heading.split(" "), zone)
        for heading, zone in _ZONE_BY_NORMALISED_HEADING.items()
        if heading != CONS.ALCERIA_GENERIC_DECK_HEADING
    ),
    key=lambda item: -len(" ".join(item[0])),
)


def _contains_whole_words(words, heading_words):
    """Whether heading_words appear in words as a consecutive run of whole words."""
    if not heading_words or len(heading_words) > len(words):
        return False
    for start in range(len(words) - len(heading_words) + 1):
        if words[start : start + len(heading_words)] == heading_words:
            return True
    return False


def _deck_zone_for(zone_name):
    """The zone a deck zone's name names, or None when it names none of them.

    Spelled with Alceria's headings, which it writes verbatim; the other exports map those
    onto their own sections. The exact heading first, then the longest heading carried inside
    it as whole words, so a decorated name like 'Rune Deck (5 cards)' or 'Extension Zone'
    still lands where Alceria's importer would put it. No fuzzy matching: a typo is better
    left out of the export than guessed into the wrong pile.
    """
    normalised = _normalise_zone_heading(zone_name)
    if not normalised:
        return None
    exact = _ZONE_BY_NORMALISED_HEADING.get(normalised)
    if exact:
        return exact
    words = normalised.split(" ")
    for heading_words, zone in _ZONE_HEADING_WORDS_BY_LENGTH:
        if _contains_whole_words(words, heading_words):
            return zone
    return None


def _card_type_names(card):
    #  The decklist view prefetches card__types, so this stays in python
    return {card_type.name for card_type in card.types.all()}


def _card_race_names(card):
    #  The decklist view prefetches card__races, so this stays in python
    return {race.name for race in card.races.all()}


def _front_side_card_id(card):
    """The card_id of this card's front side, or None when it already is one."""
    set_number = card.set_number
    if not set_number:
        return None  # Unusual id like 'H3 Buy a Box' with no number to strip
    #  CONS.OTHER_SIDE_CHARACTERS is ordered so 'J^' is tried before '^' and 'J'
    for side_character in CONS.OTHER_SIDE_CHARACTERS:
        if set_number.endswith(side_character):
            return f"{card.set_code}-{set_number[: -len(side_character)]}"
    return None


def _resolve_front_sides(deck_cards):
    """Map deck card pk -> the card to export, swapping back halves for their front side.

    People routinely add the J-Ruler or warden half of a card instead of the front, which
    every import tool then chokes on. Resolved in one query for the whole deck.
    """
    fronts = {}
    wanted_ids = {}
    for deck_card in deck_cards:
        card = deck_card.card
        if card.alternative_face == CONS.ALTERNATIVE_FACE_BOTTOM and card.alternative_partner:
            fronts[deck_card.pk] = card.alternative_partner
            continue
        front_id = _front_side_card_id(card)
        if front_id:
            wanted_ids.setdefault(front_id, []).append(deck_card.pk)

    if wanted_ids:
        for front in Card.objects.filter(card_id__in=wanted_ids.keys()).prefetch_related("types", "races"):
            for deck_card_pk in wanted_ids[front.card_id]:
                fronts[deck_card_pk] = front
    return fronts


def _export_entries(deck_cards):
    """(deck_card, card to export) for the whole deck, front sides resolved."""
    fronts = _resolve_front_sides(deck_cards)
    return [(deck_card, fronts.get(deck_card.pk, deck_card.card)) for deck_card in deck_cards]


def _is_misplaced_rune(card):
    """A rune sitting in the ruler area, which is a shortcut people take while deck building."""
    return bool(_card_type_names(card) & _RULER_AREA_RUNE_TYPES)


def _is_misplaced_extension_rule(card):
    """An extension rule sitting in the ruler area, same shortcut."""
    return CONS.CARD_TYPE_EXTENSION_RULE in _card_type_names(card)


def _is_story_chant(card):
    """A story chant: what a [Grimoire] ruler's extra deck holds (CR 1132).

    A rune carrying the Story race is not one of them - 'The Tale of the False Goddess' is a
    master chant-rune as well as a story, and a rune belongs to the rune deck.
    """
    types = _card_type_names(card)
    if types & _RULER_AREA_RUNE_TYPES:
        return False
    return bool(types & _CHANT_TYPES) and CONS.CARD_RACE_STORY in _card_race_names(card)


def _plain_card_name(card):
    return card.name


def _tcga_card_name(card):
    #  A paradoxical card shares its name with the normal printing, so mark it to tell them
    #  apart. Bracketed, not the site's parenthesised marker: a card name can carry a
    #  parenthesised word of its own, and TCG Arena would have to read it as part of the name.
    if CONS.CARD_TYPE_PARADOXICAL in _card_type_names(card):
        return f"{card.name}{CONS.TCGA_PARADOXICAL_SUFFIX}"
    return card.name


def _alceria_card_name(card):
    #  The printing is always spelled out, so same-named cards can never be mixed up
    return f"{card.name} [{card.card_id}]"


def _export_section(header, entries, name_for_card):
    """One section of an export list, or nothing at all when it holds no cards."""
    if not entries:
        return ""
    output = f"{header}\n"
    for deck_card, card in entries:
        output += f"{deck_card.quantity} {name_for_card(card)}\n"
    return output + "\n"


@register.simple_tag
def untap_list(cards):
    starting_area = []
    main = []
    sideboard = []
    stone_deck = []
    face_down = []
    other = []
    for entry in _export_entries(cards):
        zone_name = entry[0].zone.zone.name
        if zone_name == "Main Deck":
            main.append(entry)
        elif zone_name == "Side Deck":
            sideboard.append(entry)
        elif zone_name == "Magic Stone Deck":
            stone_deck.append(entry)
        elif zone_name == "Ruler":
            starting_area.append(entry)
        elif "stranger" in zone_name.lower() or "rune" in zone_name.lower() or "extra" in zone_name.lower():
            face_down.append(entry)
        else:
            other.append(entry)

    return (
        _export_section("//deck-1", main, _plain_card_name)
        + _export_section("//play-1", starting_area, _plain_card_name)
        + _export_section("//sideboard-1", sideboard, _plain_card_name)
        + _export_section("//deck-2", stone_deck, _plain_card_name)
        + _export_section("//pile-facedown", face_down, _plain_card_name)
        + _export_section("//others", other, _plain_card_name)
    )


@register.simple_tag
def tcga_list(cards):
    """The deck as TCG Arena's importer reads it.

    The zones are resolved with _deck_zone_for and then mapped onto TCG Arena's four
    sections, so a decorated zone name lands where it belongs instead of being matched on a
    substring: 'Extension Zone' used to count as 'Ex' and end up in the extra deck.
    """
    by_section = {section: [] for section in CONS.TCGA_SECTION_ORDER}
    for entry in _export_entries(cards):
        deck_card, card = entry
        zone = _deck_zone_for(deck_card.zone.zone.name)
        if zone == CONS.ALCERIA_ZONE_RULER and (_is_misplaced_rune(card) or _is_story_chant(card)):
            #  A rune or a story chant parked in the ruler area belongs with the extra deck
            section = CONS.TCGA_SECTION_EXTRA_DECK
        else:
            #  A zone of someone's own, like 'Maybeboard', has no section here either
            section = CONS.TCGA_SECTION_BY_ZONE.get(zone, CONS.TCGA_SECTION_OTHER)
        by_section[section].append(entry)

    #  TCG Arena is the only export that marks paradoxical cards
    return "".join(
        _export_section(section, by_section[section], _tcga_card_name) for section in CONS.TCGA_SECTION_ORDER
    )


@register.simple_tag
def alceria_list(cards):
    by_zone = {zone: [] for zone in CONS.ALCERIA_ZONE_ORDER}
    for entry in _export_entries(cards):
        deck_card, card = entry
        zone = _deck_zone_for(deck_card.zone.zone.name)
        if zone is None:
            continue  # Alceria has no section for a zone of someone's own, like 'Maybeboard'
        if zone in (CONS.ALCERIA_ZONE_RULER, CONS.ALCERIA_ZONE_RUNE_DECK, CONS.ALCERIA_ZONE_EXTRA_DECK):
            #  A [Grimoire] extra deck is kept in the ruler area, or in a zone someone named
            #  'Extra Deck' or 'Grimoire', and its story chants need a section of their own:
            #  Alceria reads an 'Extra Deck' section holding anything else as the rune deck,
            #  which rejects them. Runes stay in the rune deck, story race or not.
            if _is_misplaced_rune(card):
                zone = CONS.ALCERIA_ZONE_RUNE_DECK
            elif _is_story_chant(card):
                zone = CONS.ALCERIA_ZONE_EXTRA_DECK
            elif zone == CONS.ALCERIA_ZONE_RULER and _is_misplaced_extension_rule(card):
                zone = CONS.ALCERIA_ZONE_EXTENSION_RULE_AREA
            elif zone == CONS.ALCERIA_ZONE_EXTRA_DECK:
                #  Not a story chant, so it would turn the section into a rune deck
                zone = CONS.ALCERIA_ZONE_MAIN_DECK
        by_zone[zone].append(entry)

    return "".join(_export_section(f"// {zone}", by_zone[zone], _alceria_card_name) for zone in CONS.ALCERIA_ZONE_ORDER)


@register.simple_tag
def alceria_skipped_zones(cards):
    """The deck's zone names that the Alceria export leaves out, so the page can say so.

    Alceria only accepts the headings in CONS.ALCERIA_ZONE_ORDER, so a zone of someone's own
    like 'Maybeboard' has nowhere to go. Listed in the order the zones appear in the deck.
    """
    skipped = []
    for deck_card in cards:
        zone_name = deck_card.zone.zone.name.strip()
        if _deck_zone_for(zone_name) or zone_name in skipped:
            continue
        skipped.append(zone_name)
    return skipped


@register.simple_tag
def decklist_preview_img_url(decklist):
    ruler_cards = decklist.cards.filter(zone__zone__name="Ruler")
    if ruler_cards.exists():
        return mark_safe(ruler_cards.first().card.card_image.url)
    else:
        return base_site_icon()


@register.simple_tag
def base_site_icon():
    return mark_safe(CONS.SITE_ICON_URL)


@register.simple_tag
def get_spoiler_link():
    spoiler_sets = list(SpoilerSeason.objects.filter(is_active=True).values_list("set_code", flat=True))

    if len(spoiler_sets) == 0:
        return ""

    url = reverse("cardDatabase-search") + f'?spoiler_season={(",".join(spoiler_sets))}'
    return mark_safe(f'<a href="{url}">Spoilers</a>')


@register.simple_tag
def get_spoiler_url():
    spoiler_sets = list(SpoilerSeason.objects.filter(is_active=True).values_list("set_code", flat=True))

    if len(spoiler_sets) == 0:
        return ""

    url = reverse("cardDatabase-search") + f'?spoiler_season={(",".join(spoiler_sets))}'
    return url


@register.simple_tag
def order_card_abilities(card):
    return card.abilities.all().order_by("position")


@register.simple_tag
def aggregate_abilties_by_style_in_order(abilities):
    result = []
    temp_list = []
    last_style = None
    last_style_name = None
    current_style = None
    current_style_name = None
    for ability in abilities:
        if ability.special_style:
            current_style = ability.special_style.identifier
            current_style_name = ability.special_style.name
        else:
            current_style = "normal"
            current_style_name = current_style

        if current_style == last_style:
            temp_list.append(ability)
            continue

        # only add if not empty
        if temp_list:
            result.append({"style": {"id": last_style, "name": last_style_name}, "abilities": temp_list})
            temp_list = []

        last_style = current_style
        last_style_name = current_style_name
        temp_list.append(ability)

    result.append({"style": {"id": last_style, "name": last_style_name}, "abilities": temp_list})

    return result


@register.simple_tag
def get_edit_decklist_url(decklist_pk, user_agent):
    if user_agent.is_mobile or user_agent.is_tablet:
        return reverse("cardDatabase-edit-decklist-mobile", kwargs={"decklist_id": decklist_pk})
    else:
        return reverse("cardDatabase-edit-decklist", kwargs={"decklist_id": decklist_pk})


@register.simple_tag
def get_card_img_urls(card):
    output = [card.card_image.url]
    other_sides = card.other_sides
    if other_sides:
        for other_side in other_sides:
            output.append(other_side.card_image.url)
    return str(output).replace("'", '"')


@register.simple_tag
def embed_text_with_card_urls(text):
    """
    Returns a list of strings that make up the text but replaces [[Card Name]] with html that represents a URL to that
    card. The sections with HTML use mark_safe, the rest do not
    """
    output = []
    #  Either "\n" or text in "[[ ]]"
    matches = re.findall(r"(\[\[.*?\]\])|(\n)", text)
    for match in matches:
        match = match[0] or match[1]
        if match == "\n":
            splits = text.split(match, 1)
            output.append(splits[0])
            output.append(mark_safe("<br />"))
            text = splits[1]
        else:
            match = match[2:-2]  # Cut off "[[ ]]"
            card = Card.objects.filter(
                Q(name__iexact=match) | Q(name_without_punctuation__iexact=remove_punctuation(match))
            ).first()

            # Card not found
            if not card:
                continue

            view_card_url = reverse("cardDatabase-view-card", kwargs={"card_id": card.card_id})
            # Consume the string split by split so we can mark safe only the sections with imgs to avoid html injection
            splits = text.split(match, 1)
            output.append(splits[0][:-2])
            output.append(
                mark_safe(
                    f'<a class="referenced-card" href="{view_card_url}">{card.name}{referenced_card_img_html(card)}</a>'
                )
            )
            text = splits[1][2:]
    else:
        output.append(text)

    return output


@register.simple_tag
def set_code_to_name(set_code):
    return searchable_set_and_name(set_code)[1]


@register.simple_tag
def trucateText(text, trucateAt=40):
    return (text[:trucateAt] + "...") if len(text) > trucateAt else text


@register.simple_tag
def get_other_sides(other_sides_map, card_id):
    return other_sides_map.get(card_id, [])
