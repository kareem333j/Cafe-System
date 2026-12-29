# Customer menu — Menu and customization

Managers publish menus and customers choose products, sizes and modifiers.

[Backend module](../../../../../backend/core/src/modules/catalog/README.md) · [Data contracts](../../../../../shared/contracts/src/catalog/README.md)

## Menu filters

Comma-separated exclusions match substrings in the branch's original declaration and milk alternatives. An active exclusion hides missing declarations, matching products, their banner and their basket suggestions. This text search cannot establish ingredient absence. Terms live only in the current menu view. They do not change the saved basket, favorites, order history or server data.

[Mobile filter review](../../../../../docs/design/review/filters.png)

## Design frames

- [C04 — Menu](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=1-16) · [Frame data 1:16](../../../../../CafeSys-Handoff/screens/1-16.json)
- [C06 — Iced latte](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=1-17) · [Frame data 1:17](../../../../../CafeSys-Handoff/screens/1-17.json)
- [Shared QR / Table 1 / C04 — Menu](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=12-2261) · [Frame data 12:2261](../../../../../CafeSys-Handoff/screens/12-2261.json)
- [Shared QR / Table 1 / C06 — Iced latte](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=12-2365) · [Frame data 12:2365](../../../../../CafeSys-Handoff/screens/12-2365.json)
- [Shared QR / Table 6 / C04 — Menu](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=12-2757) · [Frame data 12:2757](../../../../../CafeSys-Handoff/screens/12-2757.json)
- [Shared QR / Table 6 / C06 — Iced latte](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=12-2861) · [Frame data 12:2861](../../../../../CafeSys-Handoff/screens/12-2861.json)
- [Shared QR / Table 8 / C04 — Menu](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=12-3253) · [Frame data 12:3253](../../../../../CafeSys-Handoff/screens/12-3253.json)
- [Shared QR / Table 8 / C06 — Iced latte](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=12-3357) · [Frame data 12:3357](../../../../../CafeSys-Handoff/screens/12-3357.json)
- [Shared QR / Table 10 / C04 — Menu](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=12-3749) · [Frame data 12:3749](../../../../../CafeSys-Handoff/screens/12-3749.json)
- [Shared QR / Table 10 / C06 — Iced latte](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=12-3853) · [Frame data 12:3853](../../../../../CafeSys-Handoff/screens/12-3853.json)
- [C05 — Menu search](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=4-1915) · [Frame data 4:1915](../../../../../CafeSys-Handoff/screens/4-1915.json)
- [C07 — Customize coffee](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=4-1943) · [Frame data 4:1943](../../../../../CafeSys-Handoff/screens/4-1943.json)
- [V01 — Menu search](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=5-4636) · [Frame data 5:4636](../../../../../CafeSys-Handoff/screens/5-4636.json)
- [V02 — Iced latte options](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=5-4679) · [Frame data 5:4679](../../../../../CafeSys-Handoff/screens/5-4679.json)
- [V03 — Iced latte customization](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=5-4721) · [Frame data 5:4721](../../../../../CafeSys-Handoff/screens/5-4721.json)
- [V04 — Iced latte with notes](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=5-4764) · [Frame data 5:4764](../../../../../CafeSys-Handoff/screens/5-4764.json)
- [V08 — Sold-out item](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=5-4902) · [Frame data 5:4902](../../../../../CafeSys-Handoff/screens/5-4902.json)
- [V14 — Favorites](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=5-5098) · [Frame data 5:5098](../../../../../CafeSys-Handoff/screens/5-5098.json)
- [V16 — Croissant](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=5-5166) · [Frame data 5:5166](../../../../../CafeSys-Handoff/screens/5-5166.json)
- [C17b — Favorites](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=4-2281) · [Frame data 4:2281](../../../../../CafeSys-Handoff/screens/4-2281.json)
- [C21 — Loading menu](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=4-2403) · [Frame data 4:2403](../../../../../CafeSys-Handoff/screens/4-2403.json)
- [Q1 / Table 1 / V01 — Menu search](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=12-466) · [Frame data 12:466](../../../../../CafeSys-Handoff/screens/12-466.json)
- [Q1 / Table 1 / V02 — Iced latte options](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=12-509) · [Frame data 12:509](../../../../../CafeSys-Handoff/screens/12-509.json)
- [Q1 / Table 1 / V03 — Iced latte customization](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=12-555) · [Frame data 12:555](../../../../../CafeSys-Handoff/screens/12-555.json)
- [Q1 / Table 1 / V04 — Iced latte with notes](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=12-602) · [Frame data 12:602](../../../../../CafeSys-Handoff/screens/12-602.json)
- [Q1 / Table 1 / V16 — Croissant](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=12-683) · [Frame data 12:683](../../../../../CafeSys-Handoff/screens/12-683.json)
- [Q2 / Table 6 / V01 — Menu search](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=12-918) · [Frame data 12:918](../../../../../CafeSys-Handoff/screens/12-918.json)
- [Q2 / Table 6 / V02 — Iced latte options](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=12-961) · [Frame data 12:961](../../../../../CafeSys-Handoff/screens/12-961.json)
- [Q2 / Table 6 / V03 — Iced latte customization](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=12-1007) · [Frame data 12:1007](../../../../../CafeSys-Handoff/screens/12-1007.json)
- [Q2 / Table 6 / V04 — Iced latte with notes](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=12-1054) · [Frame data 12:1054](../../../../../CafeSys-Handoff/screens/12-1054.json)
- [Q2 / Table 6 / V16 — Croissant](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=12-1135) · [Frame data 12:1135](../../../../../CafeSys-Handoff/screens/12-1135.json)
- [Q3 / Table 8 / V01 — Menu search](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=12-1370) · [Frame data 12:1370](../../../../../CafeSys-Handoff/screens/12-1370.json)
- [Q3 / Table 8 / V02 — Iced latte options](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=12-1413) · [Frame data 12:1413](../../../../../CafeSys-Handoff/screens/12-1413.json)
- [Q3 / Table 8 / V03 — Iced latte customization](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=12-1459) · [Frame data 12:1459](../../../../../CafeSys-Handoff/screens/12-1459.json)
- [Q3 / Table 8 / V04 — Iced latte with notes](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=12-1506) · [Frame data 12:1506](../../../../../CafeSys-Handoff/screens/12-1506.json)
- [Q3 / Table 8 / V16 — Croissant](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=12-1587) · [Frame data 12:1587](../../../../../CafeSys-Handoff/screens/12-1587.json)
- [Q4 / Table 10 / V01 — Menu search](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=12-1822) · [Frame data 12:1822](../../../../../CafeSys-Handoff/screens/12-1822.json)
- [Q4 / Table 10 / V02 — Iced latte options](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=12-1865) · [Frame data 12:1865](../../../../../CafeSys-Handoff/screens/12-1865.json)
- [Q4 / Table 10 / V03 — Iced latte customization](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=12-1911) · [Frame data 12:1911](../../../../../CafeSys-Handoff/screens/12-1911.json)
- [Q4 / Table 10 / V04 — Iced latte with notes](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=12-1958) · [Frame data 12:1958](../../../../../CafeSys-Handoff/screens/12-1958.json)
- [Q4 / Table 10 / V16 — Croissant](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=12-2039) · [Frame data 12:2039](../../../../../CafeSys-Handoff/screens/12-2039.json)
