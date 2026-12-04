from django.db import models

from fowsim import constants as CONS


class DeckTag(models.Model):
    """
    A tag a deck's owner can put on a deck. The list is fixed for users, but lives here and
    not in the constants so that a name can be changed in the admin, as better fitting names
    turn up for the attribute combinations. The slug never changes: it is what the tag filter
    links carry, and for an attribute combination it names the attributes, not the place.
    """

    class Meta:
        app_label = "cardDatabase"
        ordering = ["position", "pk"]
        verbose_name = "Deck tag"

    def __str__(self):
        return self.name

    slug = models.SlugField(max_length=64, unique=True)
    name = models.CharField(max_length=64)
    group = models.CharField(max_length=32, choices=CONS.DECK_TAG_GROUP_CHOICES)
    #  A Font Awesome icon name, for every group but colours
    icon = models.CharField(max_length=64, blank=True, default="")
    #  The attribute codes a colours tag stands for, such as "WR". Empty for the other groups.
    attributes = models.CharField(max_length=8, blank=True, default="")
    position = models.IntegerField(default=0)

    @property
    def attribute_names(self):
        names = dict(CONS.COLOUR_CHOICES)
        return [names[code] for code in self.attributes if code in names]


def deck_tag_defaults():
    """The tags of CONS as (slug, name, group, icon, attributes, position) rows."""
    attribute_names = dict(CONS.COLOUR_CHOICES)
    rows = [(slug, name, group, icon, "") for slug, name, group, icon in CONS.DECK_TAG_DEFAULTS]
    for name, attributes in CONS.DECK_TAG_COLOUR_DEFAULTS:
        if attributes == CONS.ATTRIBUTE_VOID_CODE:
            slug = "no-attribute"
        else:
            slug = "-".join(attribute_names[code].lower() for code in attributes)
        rows.append((slug, name, CONS.DECK_TAG_GROUP_COLOURS, "", attributes))
    return [(*row, position) for position, row in enumerate(rows)]


def seed_deck_tags(tag_model=DeckTag):
    """
    Create the tags of CONS that the database does not have yet. A tag that exists is left
    alone, so a name changed in the admin survives. Takes the model so a migration can pass
    its historical one.
    """
    existing = set(tag_model.objects.values_list("slug", flat=True))
    tag_model.objects.bulk_create(
        tag_model(slug=slug, name=name, group=group, icon=icon, attributes=attributes, position=position)
        for slug, name, group, icon, attributes, position in deck_tag_defaults()
        if slug not in existing
    )
