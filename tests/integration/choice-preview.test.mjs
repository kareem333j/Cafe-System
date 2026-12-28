import test from "node:test";
import assert from "node:assert/strict";
import {
  estimateUnit,
  reviewChoices,
  choiceConflict,
  choiceAllergens,
  selectMilk,
} from "../../shared/contracts/dist/index.js";
const item = {
  id: "branch-item",
  orderable: true,
  details: {
    sizes: [
      { name: "medium", price: 6000 },
      { name: "large", price: 7500 },
    ],
    extras: [
      ["cinnamon", 0],
      ["shot", 1000],
      ["oat", 1500],
      ["caramel", 500],
    ].map(([name, price]) => ({
      name,
      price,
      available: name !== "caramel",
      limit: name === "shot" ? 2 : 1,
    })),
  },
};
const row = { id: item.id, quantity: 1, size: "medium", extras: {} };
test("menu and management: one cup, optional extras, independent copies", () => {
  const estimate = (extras) => estimateUnit(item, { ...row, extras });
  assert.equal(estimate({ cinnamon: 1 }), 6000);
  assert.equal(estimate({ shot: 1 }), 7000);
  assert.equal(estimate({ shot: 1, oat: 1 }), 8500);
  assert.equal(estimate({ oat: 1 }), 7500);
  assert.equal(estimate({}) + estimate({ shot: 1 }), 13000);
  assert.equal(estimate({ shot: 2 }), 8000);
  assert.equal(estimateUnit(item, { ...row, size: "large" }), 7500);
});
test("unavailable items, other item ids, missing sizes and invalid counts have no estimate", () => {
  for (const extras of [
    { shot: 3 },
    { shot: 0 },
    { shot: -1 },
    { shot: 0.5 },
    { caramel: 1 },
    { missing: 1 },
  ]) {
    assert.equal(estimateUnit(item, { ...row, extras }), undefined);
  }
  assert.equal(estimateUnit({ ...item, orderable: false }, row), undefined);
  assert.equal(estimateUnit(item, { ...row, id: "elsewhere" }), undefined);
  assert.equal(estimateUnit(item, { ...row, size: "removed" }), undefined);
});

test("required sugar is exclusive and free for a configured item", () => {
  const sugar = {
    group: "sugar",
    name: "none",
    price: 0,
    limit: 1,
    available: true,
  };
  const configured = {
    ...item,
    details: {
      ...item.details,
      extras: [...item.details.extras, sugar, { ...sugar, name: "one" }],
    },
  };
  assert.equal(estimateUnit(configured, row), undefined);
  assert.equal(
    estimateUnit(configured, { ...row, extras: { none: 1, one: 1 } }),
    undefined,
  );
  assert.equal(
    estimateUnit(configured, { ...row, extras: { one: 1, shot: 1 } }),
    7000,
  );
});

test("milk swaps replace one choice and preserve other customizations", () => {
  const oat = {
    name: "oat",
    group: "milk",
    limit: 1,
    available: true,
    price: 1500,
    allergens: "Oat and almonds",
  };
  const extras = [
    ...item.details.extras.slice(0, 2),
    oat,
    { ...oat, name: "soy", allergens: "Soy and almonds", price: 0 },
  ];
  const details = { ...item.details, extras, allergens: "Milk and almonds" };
  const quote = (options) =>
    estimateUnit({ ...item, details }, { ...row, extras: options });
  const first = selectMilk({ shot: 1, cinnamon: 1 }, extras, "oat");
  assert.equal(quote(first), 8500);
  assert.equal(choiceAllergens(details, first), "Oat and almonds");
  assert.equal(quote({ ...first, soy: 1 }), undefined);
  assert.equal(quote({ ...first, oat: 2 }), undefined);
  const next = selectMilk(first, extras, "soy");
  assert.deepEqual(next, { shot: 1, cinnamon: 1, soy: 1 });
  assert.equal(quote(next), 7000);
  assert.equal(choiceAllergens(details, next), "Soy and almonds");
  const base = selectMilk(next, extras, "");
  assert.equal(choiceAllergens(details, base), details.allergens);
  assert.equal(quote(base), 7000);
});

test("per-cup allowance follows branch priority independent of tap order", () => {
  const group = {
    name: "Flavours",
    minimum: 1,
    maximum: 2,
    free: 1,
    members: ["oat", "shot"],
  };
  const grouped = { ...item, details: { ...item.details, groups: [group] } };
  const price = (extras) => estimateUnit(grouped, { ...row, extras });
  assert.equal(price({}), undefined);
  assert.equal(price({ shot: 1 }), 6000);
  assert.equal(price({ shot: 2 }), 7000);
  assert.equal(price({ shot: 1, oat: 1 }), 7000);
  assert.equal(price({ oat: 1, shot: 1 }), 7000);
  assert.equal(price({ oat: 1, shot: 2 }), undefined);
});

test("stale rows keep quantity and unaffected choices until approval", () => {
  const before = {
    ...row,
    size: "retired",
    quantity: 3,
    extras: { caramel: 1, shot: 3, cinnamon: 1, old: 1 },
  };
  const proposed = reviewChoices(item, before);
  assert.deepEqual(proposed.dropped, ["retired", "caramel", "old"]);
  assert.deepEqual(proposed.reduced, ["shot"]);
  assert.deepEqual(proposed.row, {
    ...row,
    size: "",
    quantity: 3,
    extras: { shot: 2, cinnamon: 1 },
  });
  assert.equal(estimateUnit(item, proposed.row), undefined);
  assert.equal(before.extras.shot, 3);
  assert.equal(before.size, "retired");
  assert.equal(reviewChoices({ ...item, orderable: false }, before), undefined);
  assert.equal(reviewChoices({ ...item, id: "another" }, before), undefined);
});
test("a newly conflicting pair remains editable without choosing a winner", () => {
  const details = { ...item.details, conflicts: [["shot", "oat"]] };
  const revised = { ...item, details };
  const before = { ...row, extras: { oat: 1, shot: 1 } };
  const proposed = reviewChoices(revised, before);
  assert.deepEqual(choiceConflict(details, proposed.row.extras), [
    "shot",
    "oat",
  ]);
  assert.equal(estimateUnit(revised, proposed.row), undefined);
  delete proposed.row.extras.shot;
  assert.equal(estimateUnit(revised, proposed.row), 7500);
  assert.equal(before.extras.shot, 1);
});
