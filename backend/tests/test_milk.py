from django.test import SimpleTestCase

from core.src.modules.catalog.domain.menu import estimate, product
from tests.test_catalog import sample


class MilkChoices(SimpleTestCase):
    def test_substitutions(self) -> None:
        oat = dict(
            group="milk",
            name="Oat",
            price=1500,
            limit=1,
            available=True,
            allergens="Oat and almonds",
        )
        data = dict(
            sample(),
            allergens="Milk and almonds",
            extras=[
                oat,
                dict(oat, name="Soy", allergens="Soy and almonds"),
                dict(oat, name="Rice", available=False),
                dict(name="Shot", price=1000, limit=2, available=True),
            ],
        )
        details = product(data)
        self.assertEqual(estimate(details, "Large", {}), 7500)
        self.assertEqual(estimate(details, "Large", {"Oat": 1, "Shot": 1}), 10000)
        for selection in [{"Oat": 1, "Soy": 1}, {"Rice": 1}, {"Oat": 2}, {"Oat": True}]:
            with self.assertRaises(ValueError):
                estimate(details, "Large", selection)
        with self.assertRaises(ValueError):
            product(dict(data, allergens=" "))
        for bad in [dict(oat, allergens=" "), dict(oat, limit=2), dict(oat, price=-1)]:
            with self.assertRaises(ValueError):
                product(dict(data, extras=[bad]))
