from django.test import SimpleTestCase

from core.src.modules.catalog.domain.menu import estimate, product
from tests.test_catalog import sample


class ChoiceConflicts(SimpleTestCase):
    def test_conflict_symmetric_and_required_combinations(self) -> None:
        syrup = dict(name="Syrup", limit=2, price=500, available=True)
        spice = dict(syrup, name="Spice", price=0)
        shot = dict(syrup, name="Shot", price=1000)
        group = dict(
            name="Taste", minimum=1, maximum=2, free=1, members=["Syrup", "Spice"]
        )
        data = dict(
            sample(),
            extras=[syrup, spice, shot],
            groups=[group],
            conflicts=[["Syrup", "Shot"]],
        )
        item = product(data)
        self.assertEqual(estimate(item, "Large", {"Shot": 1, "Spice": 1}), 8500)
        for choices in [{"Shot": 1, "Syrup": 1}, {"Syrup": 2, "Shot": 1}]:
            with self.assertRaises(ValueError):
                estimate(item, "Large", choices)
        for bad in [
            [["Shot", "Shot"]],
            [["Shot", "Missing"]],
            [["Shot", "Syrup"], ["Syrup", "Shot"]],
            [["Syrup"]],
        ]:
            with self.assertRaises(ValueError):
                product(dict(data, conflicts=bad))
        required = dict(group, name="Coffee", members=["Shot"])
        with self.assertRaises(ValueError):
            product(
                dict(
                    data,
                    groups=[group, required],
                    extras=[syrup, dict(spice, available=False), shot],
                )
            )
        product(dict(data, groups=[group, required]))
