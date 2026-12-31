import type { PublishedMenu } from "@cafe/contracts";
import { desk as d, samplesAr } from "./ar.js";

export function sampleMenu(): PublishedMenu {
  const menu: PublishedMenu["menu"] = {
    branch: "demo",
    categories: [],
    items: [],
  };
  const prices = [65, 75, 55, 90];
  for (const [group, values] of samplesAr.samples.entries()) {
    const [name, image, ...names] = values;
    if (!name || !image) continue;
    const category = "sample-" + group;
    menu.categories.push({ id: category, name, version: 1 });
    for (const [n, title] of names.entries()) {
      const hot = group < 2;
      menu.items.push({
        id: category + "-" + n,
        category,
        version: 1,
        orderable: true,
        details: {
          name: title,
          image,
          notes: true,
          description: d.demoNote,
          allergens: "",
          station: hot ? "bar" : "kitchen",
          price: ((prices[group] ?? 65) + n * 5) * 100,
          state: "available",
          sizes: [],
          extras: samplesAr.sampleExtras
            .slice(hot ? 0 : 2, hot ? 3 : 5)
            .map((label, i) => ({
              name: label,
              price: 1000 + i * 500,
              available: true,
              limit: 2,
            })),
        },
      });
    }
  }
  menu.items.sort((a, b) => Number(a.id.slice(-1)) - Number(b.id.slice(-1)));
  return { id: "demo", version: 1, menu };
}
