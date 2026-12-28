from django.test import SimpleTestCase

from core.src.modules.catalog.domain.menu import estimate, product
from tests.test_catalog import sample


class SugarChoices(SimpleTestCase):
    def test_required_single_free_choice(self) -> None:
        choice = dict(group="sugar", name="None", price=0, limit=1, available=True)
        details = product(
            dict(
                sample(),
                extras=[
                    choice,
                    dict(choice, name="One"),
                    dict(choice, name="Two", available=False),
                    dict(name="Shot", price=1000, limit=2, available=True),
                ],
            )
        )
        self.assertEqual(estimate(details, "Large", {"None": 1}), 7500)
        self.assertEqual(estimate(details, "Large", {"One": 1, "Shot": 1}), 8500)
        for selection in [
            {},
            {"None": 1, "One": 1},
            {"None": 2},
            {"One": True},
            {"Two": 1},
            {"Shot": 1},
        ]:
            with self.assertRaises(ValueError):
                estimate(details, "Large", selection)
        self.assertEqual(estimate(product(sample()), "Large", {}), 7500)

    def test_invalid_group_configuration(self) -> None:
        choice = dict(group="sugar", name="One", price=0, limit=1, available=True)
        patches: list[dict[str, object]] = [
            dict(price=100),
            dict(limit=2),
            dict(available=False),
            dict(group="unknown"),
            dict(group=None),
        ]
        for patch in patches:
            with self.assertRaises(ValueError):
                product(dict(sample(), extras=[{**choice, **patch}]))
