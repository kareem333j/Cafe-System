from django.test import SimpleTestCase

from core.src.modules.catalog.domain.menu import estimate, product
from tests.test_catalog import sample


class ExtraGroups(SimpleTestCase):
    def test_group_prices(self) -> None:
        group = dict(
            name="Flavour", minimum=1, maximum=2, free=1, members=["Shot", "Vanilla"]
        )
        shot = dict(name="Shot", price=1000, limit=2, available=True)
        vanilla = dict(shot, name="Vanilla", price=500)
        data = dict(sample(), groups=[group], extras=[shot, vanilla])
        item = product(data)
        self.assertEqual(estimate(item, "Large", {"Vanilla": 1, "Shot": 1}), 8000)
        self.assertEqual(estimate(item, "Large", {"Shot": 2}), 8500)
        self.assertEqual(estimate(item, "Large", {"Vanilla": 1}), 7500)
        for choices in [{}, {"Shot": 1, "Vanilla": 2}, {"Shot": True}]:
            with self.assertRaises(ValueError):
                estimate(item, "Large", choices)
        patches: list[dict[str, object]] = [
            dict(minimum=3),
            dict(minimum=True),
            dict(free=3),
            dict(maximum=0),
            dict(free=-1),
            dict(members=["Missing"]),
            dict(members=["Shot", "Shot"]),
        ]
        for patch in patches:
            with self.assertRaises(ValueError):
                product(dict(data, groups=[{**group, **patch}]))
        with self.assertRaises(ValueError):
            product(dict(data, groups=[group, dict(group, name="Other")]))
        with self.assertRaises(ValueError):
            product(
                dict(
                    data,
                    extras=[
                        dict(shot, available=False),
                        dict(vanilla, available=False),
                    ],
                )
            )
