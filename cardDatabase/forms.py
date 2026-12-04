from django.apps import apps
from django.contrib.auth.forms import AuthenticationForm, UsernameField, UserCreationForm
from django import forms
from django.contrib.auth.models import User
from django.db import ProgrammingError

from fowsim import constants as CONS
from cardDatabase.models.CardType import Card, Race, AbilityText, AbilityStyle, CardAbility, CardArtist
from cardDatabase.models.Ability import Keyword
from cardDatabase.models.Banlist import Format
from cardDatabase.models.DeckTag import DeckTag
from cardDatabase.models.Tournament import TournamentLevel
from cardDatabase.management.commands.importjson import remove_punctuation

from itertools import chain


def get_formats():
    format_values = Format.objects.values("name")
    format_map = map(lambda x: (x["name"], x["name"]), format_values)

    return list(format_map)


def get_tournament_levels():
    tournament_levels_model = apps.get_model("cardDatabase", "TournamentLevel")
    try:
        level_values = tournament_levels_model.objects.values("title")
        format_map = map(lambda x: (x["title"], x["title"]), level_values)

        return list(format_map)
    except ProgrammingError:
        return []


class SearchForm(forms.Form):
    generic_text = forms.CharField(
        label="", strip=True, widget=forms.TextInput(attrs={"placeholder": "Search..."}), required=False
    )
    format = forms.ChoiceField(required=False, choices=get_formats(), widget=forms.HiddenInput())


def get_races():
    try:
        race_values = Race.objects.values("name")
        race_map = map(lambda x: (x["name"], x["name"]), race_values)
    except:
        return []

    return list(race_map)


def get_artists():
    try:
        artist_values = CardArtist.objects.values("name")
        artist_map = map(lambda x: (x["name"], x["name"]), artist_values)
    except:
        return []
    return list(artist_map)


def get_keywords_choices():
    try:
        return [(x.search_string, x.name) for x in Keyword.objects.all().order_by("name")]
    except:
        return []


class AdvancedSearchForm(forms.Form):
    try:
        race_values = Race.objects.values("name")
        race_map = map(lambda x: (x["name"], x["name"]), race_values)
    except Exception:
        race_values = []

    generic_text = forms.CharField(
        label="", strip=True, widget=forms.TextInput(attrs={"placeholder": "Search..."}), required=False
    )
    text_exactness = forms.ChoiceField(label="Search card for:", required=False, choices=CONS.TEXT_EXACTNESS_OPTIONS)
    text_search_fields = forms.MultipleChoiceField(
        label="Search Card:", choices=CONS.TEXT_SEARCH_FIELD_CHOICES, required=False
    )
    sort_by = forms.ChoiceField(label="Sort results by:", choices=CONS.DATABASE_SORT_BY_CHOICES, required=False)
    pick_period = forms.ChoiceField(label="Popularity time period:", choices=CONS.PICK_PERIOD_CHOICES, required=False)
    reverse_sort = forms.BooleanField(label="Reverse sorting:", required=False)
    solo_mode = forms.BooleanField(label="Solo Mode:", required=False)
    paradoxical = forms.BooleanField(label="Paradoxical:", required=False)
    alternative = forms.BooleanField(label="Alternative:", required=False)
    colours = forms.MultipleChoiceField(label="Color(s):", choices=CONS.COLOUR_CHOICES, required=False)
    characteristics = forms.MultipleChoiceField(label="Characteristic(s):", choices=CONS.CHARACTERISTIC_CHOICES, required=False)
    colour_match = forms.ChoiceField(
        label="Color(s) match:", choices=CONS.DATABASE_COLOUR_MATCH_CHOICES, required=False
    )
    colour_combination = forms.ChoiceField(
        label="Color combinations:", choices=CONS.DATABASE_COLOUR_COMBINATION_CHOICES, required=False
    )
    race = forms.MultipleChoiceField(label="Race(s):", choices=get_races(), required=False)
    #  Off by default, which keeps the long standing 'match any of them' behaviour
    race_match_all = forms.BooleanField(label="Match all races:", required=False)
    sets = forms.MultipleChoiceField(label="Set(s):", choices=CONS.SET_CHOICES, required=False)
    cost = forms.MultipleChoiceField(label="Total Cost(s):", choices=CONS.TOTAL_COST_CHOICES, required=False)
    card_type = forms.MultipleChoiceField(
        label="Card Type(s):", choices=CONS.DATABASE_CARD_TYPE_CHOICES, required=False
    )
    #  Off by default, which keeps the long standing 'match any of them' behaviour
    card_type_match_all = forms.BooleanField(label="Match all card types:", required=False)
    rarity = forms.MultipleChoiceField(label="Rarity:", choices=CONS.RARITY_CHOICE_VALUES, required=False)
    divinity = forms.MultipleChoiceField(label="Divinity:", choices=CONS.DIVINITY_CHOICES, required=False)
    atk_value = forms.IntegerField(
        label="ATK", required=False, min_value=0, widget=forms.NumberInput(attrs={"placeholder": "Attack"})
    )
    atk_comparator = forms.ChoiceField(required=False, choices=CONS.ATK_DEF_COMPARATOR_CHOICES)
    def_value = forms.IntegerField(
        label="DEF", required=False, min_value=0, widget=forms.NumberInput(attrs={"placeholder": "Defense"})
    )
    def_comparator = forms.ChoiceField(required=False, choices=CONS.ATK_DEF_COMPARATOR_CHOICES)
    format = forms.ChoiceField(required=False, choices=get_formats())
    keywords = forms.MultipleChoiceField(label="Keyword(s):", choices=get_keywords_choices(), required=False)
    artist = forms.MultipleChoiceField(label="Artist(s):", choices=get_artists(), required=False)


def get_deck_tag_choices():
    return list(DeckTag.objects.values_list("slug", "name"))


class DecklistSearchForm(forms.Form):
    contains_card = forms.CharField(
        label="", strip=True, widget=forms.TextInput(attrs={"placeholder": "Card name(s) to search"}), required=False
    )
    text_exactness = forms.ChoiceField(label="Match words", required=False, choices=CONS.TEXT_EXACTNESS_OPTIONS)
    from_user = forms.CharField(
        label="By user: ", strip=True, widget=forms.TextInput(attrs={"placeholder": "Username to search"}), required=False
    )
    deck_format = forms.MultipleChoiceField(label="Format(s)", required=False, choices=get_formats())
    tags = forms.MultipleChoiceField(label="Tag(s)", required=False, choices=get_deck_tag_choices)


class AddCardForm(forms.ModelForm):
    # If a field is added/removed, add_card.html must be updated accordingly

    races = forms.CharField(
        required=False, widget=forms.Textarea(attrs={"placeholder": "Each race must be separated by a single newline"})
    )
    artists = forms.CharField(
        required=False, widget=forms.Textarea(attrs={"placeholder": "Each artist must be separated by a single newline"})
    )
    ability_texts = forms.CharField(
        required=False,
        widget=forms.Textarea(
            attrs={
                "placeholder": "Each ability must be separated by TWO newlines at the end. Single newlines will be counted as part of 1 ability."
            }
        ),
    )
    solo_mode_ability_texts = forms.CharField(
        label="Solo Mode Abilities",
        required=False,
        widget=forms.Textarea(
            attrs={
                "placeholder": "Abilities active only in Solo Mode. Separate each by TWO newlines. "
                "No need to type [Solo Mode] - everything here is added with the Solo Mode style automatically."
            }
        ),
    )
    alternative_face = forms.ChoiceField(
        label="Alternative face:",
        required=False,
        choices=[
            ("", "Not alternative"),
            (Card.ALTERNATIVE_FACE_TOP, "Top half"),
            (Card.ALTERNATIVE_FACE_BOTTOM, "Bottom half"),
        ],
    )
    alternative_partner = forms.CharField(
        label="Alternative partner card ID:",
        required=False,
        help_text="card_id of the other half (e.g. the bottom half's XXX-064^)",
    )

    class Meta:
        model = Card
        fields = [
            "name",
            "card_id",
            "_card_image",
            "cost",
            "divinity",
            "will_power",
            "flavour",
            "rarity",
            "ATK",
            "DEF",
            "types",
            "colours",
        ]
        widgets = {
            "types": forms.CheckboxSelectMultiple(),
            "cost": forms.TextInput(
                attrs={
                    "placeholder": 'Each value must be inside {}, GRUWB, T for Time, M for Moon e.g. "{1}{M}{T}{W}{W}", "0" if "0" and blank if no cost '
                }
            ),
            "card_id": forms.TextInput(attrs={"placeholder": "e.g. LEL-123"}),
            "card_image": forms.ClearableFileInput(attrs={"required": True}),
            "colours": forms.CheckboxSelectMultiple(),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for visible in self.visible_fields():
            if (
                isinstance(visible.field.widget, forms.widgets.CheckboxSelectMultiple)
                and visible.field.label == "Types"
            ):
                types_list = list(chain(*[t["types"] for t in CONS.DATABASE_CARD_TYPE_GROUPS]))

                def type_sort_key(_type):
                    cleaned = self.clean_typename(_type[1])
                    # Types present in the DB but not enumerated in DATABASE_CARD_TYPE_GROUPS
                    # (e.g. legacy combined types like "Chant/Master Rune") sort to the end
                    # instead of raising ValueError and breaking the whole add-card page.
                    return types_list.index(cleaned) if cleaned in types_list else len(types_list)

                visible.field.widget.choices = sorted(
                    chain(visible.field.widget.choices),
                    key=type_sort_key,
                )
            if not isinstance(visible.field.widget, forms.widgets.CheckboxSelectMultiple) and not isinstance(
                visible.field.widget, forms.widgets.ClearableFileInput
            ):
                visible.field.widget.attrs["class"] = "form-control"

    def clean_typename(self, name):
        return name.replace(": ", ":").title()

    def clean(self):
        cleaned_data = super().clean()
        alternative_face = cleaned_data.get("alternative_face")
        alternative_partner_id = (cleaned_data.get("alternative_partner") or "").strip()

        if alternative_face and not alternative_partner_id:
            self.add_error("alternative_partner", "A alternative card must reference its partner half's card_id.")
        if alternative_partner_id and not alternative_face:
            self.add_error("alternative_face", "Select which face this card is to pair it with a partner.")

        if alternative_face and alternative_partner_id:
            partner = Card.objects.filter(card_id=alternative_partner_id).first()
            if partner is None:
                self.add_error(
                    "alternative_partner",
                    f"No card found with card_id '{alternative_partner_id}'. Add the partner half first.",
                )
            else:
                cleaned_data["_alternative_partner_card"] = partner
        return cleaned_data

    @classmethod
    def split_abilities(cls, ability_text):
        output = []
        current_ability = ""
        for text in ability_text.splitlines():
            if text:
                current_ability += text + "\n"
            else:  # Two newlines, new ability
                output.append(current_ability)
                current_ability = ""
        output.append(current_ability)
        return output

    def get_solo_mode_style(self):
        if self._solo_mode_style is None:
            self._solo_mode_style, _ = AbilityStyle.objects.get_or_create(
                identifier=CONS.SOLO_MODE_STYLE, defaults={"name": CONS.SOLO_MODE_STYLE_NAME}
            )
        return self._solo_mode_style

    def _add_ability(self, card_instance, text, position, style):
        ability_text, _ = AbilityText.objects.get_or_create(text=text)
        CardAbility.objects.get_or_create(
            ability_text=ability_text,
            card=card_instance,
            position=position,
            defaults={"special_style": style},
        )
        return position + 1

    def save(self):
        card_instance = super().save(commit=False)
        card_instance.name_without_punctuation = remove_punctuation(card_instance.name)

        # Alternative fields aren't in Meta.fields (alternative_partner is resolved from a card_id, not a PK
        # dropdown) so set them explicitly before saving.
        alternative_face = self.cleaned_data.get("alternative_face") or None
        partner = self.cleaned_data.get("_alternative_partner_card")
        card_instance.alternative_face = alternative_face
        if alternative_face and partner:
            card_instance.alternative_partner = partner

        # Save model before using it with manytomany relations
        card_instance.save()

        self._solo_mode_style = None

        # Link both directions symmetrically so each half points at the other.
        if alternative_face and partner:
            partner.alternative_partner = card_instance
            partner.alternative_face = (
                Card.ALTERNATIVE_FACE_BOTTOM if alternative_face == Card.ALTERNATIVE_FACE_TOP else Card.ALTERNATIVE_FACE_TOP
            )
            partner.save()  # pre_save recomputes the partner's grouping_key/display_name
            # Now that both halves are linked, recompute this card too so both share the
            # canonical "top//bottom" key regardless of which half was added first.
            card_instance.recompute_grouping(save=True)

        position = 1
        for ability_to_add in AddCardForm.split_abilities(self.cleaned_data["ability_texts"]):
            if not ability_to_add.strip():
                continue
            # Once the [Solo Mode] marker is seen, it and everything after it belong to the
            # solo mode style. The marker itself is only a delimiter and is not stored.
            style = None
            if self._solo_mode_style is None and CONS.SOLO_MODE_MARKER in ability_to_add:
                ability_to_add = ability_to_add.replace(CONS.SOLO_MODE_MARKER, "").strip()
                style = self.get_solo_mode_style()
                if not ability_to_add:
                    continue
            elif self._solo_mode_style is not None:
                # We are already past the marker, so the rest of the main box is solo mode too.
                style = self._solo_mode_style

            position = self._add_ability(card_instance, ability_to_add, position, style)

        # Abilities entered in the dedicated Solo Mode box are always appended last with the
        # solo style, so admins never need to know the [Solo Mode] keyword.
        for ability_to_add in AddCardForm.split_abilities(self.cleaned_data["solo_mode_ability_texts"]):
            if not ability_to_add.strip():
                continue
            position = self._add_ability(card_instance, ability_to_add, position, self.get_solo_mode_style())

        races_to_add = self.cleaned_data["races"].splitlines()
        for race_to_add in races_to_add:
            card_instance.races.add(Race.objects.get_or_create(name=race_to_add)[0])

        artists_to_add = self.cleaned_data["artists"].splitlines()
        for artist_to_add in artists_to_add:
            artist_name = artist_to_add.strip()
            if artist_name:
                artist = CardArtist.objects.get_or_create(name=artist_name)[0]
                card_instance.artists.add(artist)

        for colour_to_add in self.cleaned_data["colours"]:
            card_instance.colours.add(colour_to_add)

        return card_instance


class UserLoginForm(AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

    username = UsernameField(
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Username", "id": "username-field"})
    )

    password = forms.CharField(
        widget=forms.PasswordInput(attrs={"class": "form-control", "placeholder": "Password", "id": "password-form"})
    )


class UserRegistrationForm(UserCreationForm):
    email = forms.EmailField(max_length=254)

    class Meta:
        model = User
        fields = (
            "username",
            "email",
            "password1",
            "password2",
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].widget.attrs.update({"placeholder": "Username"})
        self.fields["email"].widget.attrs.update({"placeholder": "Email"})
        self.fields["password1"].widget.attrs.update({"placeholder": "Password"})
        self.fields["password2"].widget.attrs.update({"placeholder": "Confirm Password"})


class TournamentFilterForm(forms.Form):
    tournament_phase = forms.ChoiceField(label="Phase", required=False, choices=[("", "Any")] + CONS.TOURNAMENT_PHASES)
    tournament_format = forms.ChoiceField(label="Format", required=False, choices=[("", "Any")] + get_formats())
    tournament_level = forms.ChoiceField(label="Level", required=False, choices=[("", "Any")] + get_tournament_levels())
