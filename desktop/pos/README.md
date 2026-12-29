# Branch POS

Handle branch orders, preparation, delivery, shifts, and receipts. The shell connects the UI to device capabilities. Send sales commands to the API so the server controls pricing, payments, and visit closure.

[Architecture](../../docs/architecture.md) · [Implementation roadmap](../../docs/roadmap.md)

## Staff entry

The RTL screen follows [O01](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=4-3522) through branch confirmation. Compare the Edge captures of [sign-in](../../docs/design/pos/login.png), [branch selection](../../docs/design/pos/branches.png) and [confirmation](../../docs/design/pos/confirmed.png). The [pre-shift device checks](src/features/printing/README.md) cover sound, sample printing and reconnect recovery. Opening a cash drawer and starting a shift are pending.

From the repository root, install the locked dependencies and configure a [development database](../../backend/README.md). Use an active non-admin employee with a readable branch grant. Run migrations on that development database before starting the preview.

~~~sh
pnpm install --frozen-lockfile --ignore-scripts
uv sync --directory backend --locked
uv run --directory backend --locked python manage.py migrate
pnpm dev:desktop
~~~

Open [the local preview](http://localhost:8000/pos/) on this machine. Keep the localhost hostname for secure cookies. The preview serves the POS and API together. Serve the built desktop/pos/dist/site directory and API on the same HTTPS origin for integration. The build prints total asset bytes and a compressed estimate including the two local Alexandria font subsets. No native shell is required for this preview.

## Browser test

Run the following against a disposable test database. The test generates its own staff credentials and grants. On Windows it uses Edge if installed in its standard location. Set POS_BROWSER_PATH to override the browser executable. Otherwise install the Playwright browser first.

~~~sh
pnpm build:desktop
uv run --directory backend --locked playwright install chromium
uv run --directory backend --locked python manage.py test tests.test_pos
~~~

Set POS_CAPTURE=1 for that test to refresh the synthetic screenshots and both PDF samples. Keep the deployment cookie settings enabled. The client reads CSRF from the current cookie before each POST and verifies the [branch selection](../../shared/contracts/src/identity/README.md) before showing confirmation.

## Counter

Use an employee with branch receiving rights. Choose the cashier preset for preparation, handoff and cash collection. Open a shift, select a ticket or enter a manual order, then advance the entire order from the live board. Ready tickets stay unpaid until collected. Supply the signed-in employee's password to close the shift. Access invoices from the side menu even while viewing preparation. See the [operating rules](../../docs/adr/0024-counter.md).

## Features

- [Payments and refunds](src/features/billing/README.md)
- [Tables and visits](src/features/floor/README.md)
- [Cart and orders](src/features/orders/README.md)
- [Preparation stations](src/features/preparation/README.md)
- [Printing and devices](src/features/printing/README.md)
- [Shifts and cash drawers](src/features/shifts/README.md)

## Selling from the live board

Use F2 to focus product search, F4 to search customer history and F8 to review the current basket. These shortcuts are disabled while dialogs are open. Choose a simple item to increment it, or customize sizes, extras and notes. Required choices open automatically. Use the plus and minus controls in the basket to adjust quantity. Confirm the server total before submitting. On narrow screens the fixed shortcuts jump between products, basket and queues. Each queue retains its filter across refreshes.
