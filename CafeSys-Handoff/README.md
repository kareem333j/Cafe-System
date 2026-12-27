# Cafe System design handoff

This [Figma snapshot](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL) from 27 December 2026 contains 210 frames and 206 recorded connections. All examples use demo data.

## Browse the design

Extract the package and open [index.html](index.html) locally. Search by frame ID or interface text. Use the PDF for review and Figma to inspect components and interactions. If your PDF viewer ignores page links, enter the page number from the index. The full package includes the importable CafeSys.fig source and three PDFs, each numbered from page 1.

Start on design page 3 with **S** for tables and accounts, then **V** for the menu, customization and cart. Q1 through Q4 simulate the same components with different table numbers. Implement them once. Use **M** for administration, **O** for operations and **T** for printing. Page 1 includes earlier flows, components and a receipt. Resolve discrepancies using the following rules and the files in `spec/`.

## Acceptance scenarios

- [S01 · Table QR, account required](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=11-157) — Use the table number encoded in the QR code. Never offer a table switch. Offer registration or sign-in when required.
- [S05 · Table QR, active session](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=11-161) — Open the menu directly.
- [S06 · Shared QR](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=11-162) — Start with no table selected. Show only available tables, then check the session after selection.
- [S09 · Shared QR, active session](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=12-375) — Keep the selected table through order tracking. Tables 1, 6, 8 and 10 are examples only.
- [O07 · Floor map](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=4-3759) — The first saved order occupies the table. Scanning or selecting a table does not reserve it.
- [O07a · Confirm checkout](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=12-4492) — Authorized staff close the visit after settlement. A failed or cancelled checkout leaves the table occupied.
- [S10 · Table 12 after checkout](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=12-376) — Return table 12 to the list only after successful checkout. Keep previous orders private.
- [S12 · Concurrent first orders](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=12-4696) — Reject the second competing order and refresh availability.
- [S11 · No available tables](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=12-4695) — Offer refresh and assistance.
- [S04 · Connection lost](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=11-160) — Allow retry. A network failure does not imply session expiry.
- [V02 · Iced latte](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=5-4679) — Show the entire product on a continuous background. Keep the price clear of the product. Store options and notes separately for each item.
- [V11 · Order ready](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=5-4997) — Isolate orders by customer even at the same table. Test across branches and businesses.

## For developers and AI assistants

1. Read `spec/AGENTS.md`, the plan, design and engineering documents, and `acceptance.json`. Acceptance scenarios describe proposed tests. They do not establish that the application passes them.
2. Find a frame in `index.json` or search `screens.jsonl` (one frame per line). Follow `path` to the detailed JSON. Start with `screens/11-162.json` and resolve `links[].to` in the index. Names alone may be ambiguous.
3. Use `interactions.json` or the CSV for recorded interactions. The `nearbyText` field is a hint inferred from text inside button bounds. Check the specifications for behavior missing from the prototype.
4. The `box` values are x, y, width and height in pixels relative to the parent. Top-level positions use canvas coordinates. Apply `transform` for rotation. Keep Arabic text in logical order. Check layer colors against `tokens.json` and `brand.css`. The six components are in `components.json`. Use the four images in `assets/` as references and avoid shipping full-size originals.
5. Validate prices, availability and access on the server. Test latte prices of 60, 70, 85 and 75, a total of 115 with a croissant and 130 for two differently configured drinks.

## Export limits

The data covers visible layers, text, basic styles and links. Refer to the FIG source for precise vectors, masks, effects and hidden layers. Fonts are excluded. Some frames are standalone images or static states. Structural checks cannot verify server, payment or printing behavior.

On page 17 of the first PDF, the standalone Mascot measures about 232 × 234, while its Figma frame measures 300 × 300. Use the JSON dimensions for implementation.
