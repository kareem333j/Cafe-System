import { last, forget, usePosition, restoreScroll } from "./position.js";
import { PublicLink } from "./PublicLink.js";
import { SignIn } from "../features/identity/SignIn.js";
import { BranchFields } from "../features/tenancy/BranchFields.js";
import {
  lazy,
  Suspense,
  Component,
  type ReactNode,
  useState,
  useEffect,
  useRef,
  type FormEvent,
} from "react";
import { createRoot } from "react-dom/client";
import { brand } from "@cafe/ui-tokens";
import type {
  ManagementGrant,
  OperatingSettings,
  PlaceSetup,
  SetupChange,
} from "@cafe/contracts";
import { api, Failure } from "../features/tenancy/api.js";
import {
  AdminShell,
  isFinance,
  type FinancePage,
  type AdminPage,
} from "./AdminShell.js";
import { ar as t, backupText } from "./ar.js";

const webOwner = document.documentElement.dataset.owner === "true";
if ("cafeNavigation" in window)
  document.documentElement.dataset.station = "true";
const Floor = lazy(() =>
  import("../features/floor/Floor.js").then((mod) => ({ default: mod.Floor })),
);
const ReceiptDesigner = lazy(() =>
  import("../features/printing/ReceiptDesigner.js").then((mod) => ({
    default: mod.ReceiptDesigner,
  })),
);
const Catalog = lazy(() =>
  import("../features/catalog/Catalog.js").then((mod) => ({
    default: mod.Catalog,
  })),
);
const Sales = lazy(() =>
  import("./Sales.js").then((mod) => ({ default: mod.Sales })),
);
const Finance = lazy(() => import("../features/reporting/Finance.js"));
const Payroll = lazy(() => import("../features/payroll/Payroll.js"));
const Team = lazy(() =>
  import("./Team.js").then((mod) => ({ default: mod.Team })),
);
class WorkspaceBoundary extends Component<
  { children: ReactNode },
  { failed: boolean }
> {
  override state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  override render() {
    if (this.state.failed)
      return (
        <section role="alert">
          <p>{t.offline}</p>
          <button type="button" onClick={() => location.reload()}>
            {t.reload}
          </button>
        </section>
      );
    return this.props.children;
  }
}

for (const [name, color] of Object.entries(brand))
  document.documentElement.style.setProperty("--" + name, color);
document.title = t.title;
const blank = (): OperatingSettings => ({
  name: "",
  address: "",
  opens: "",
  closes: "",
  day_start: "",
  timezone: "Africa/Cairo",
  closed_dates: [],
  version: 0,
});
type Pending = { scope: string; data: SetupChange; key: string };
function App() {
  const [operations, setOperations] = useState(false);
  const [finance, setFinance] = useState<FinancePage>();
  const [hr, setHr] = useState(false);
  const [team, setTeam] = useState(false);
  const [receiptOpen, setReceiptOpen] = useState(false);
  const [overview, showOverview] = useState(true);
  const [floor, setFloor] = useState(false);
  const [catalog, setCatalog] = useState(false);
  const [grants, setGrants] = useState<ManagementGrant[]>([]),
    [scope, setScope] = useState(""),
    [place, setPlace] = useState<PlaceSetup>(),
    [form, setForm] = useState(blank),
    [dirty, setDirty] = useState(false),
    [date, setDate] = useState(""),
    [editing, setEditing] = useState(false),
    [name, setName] = useState(""),
    [message, setMessage] = useState(""),
    [busy, setBusy] = useState(true),
    [success, setSuccess] = useState(false),
    [retry, setRetry] = useState<"load" | "save" | "logout" | "">("");
  const lock = useRef(false),
    pending = useRef<Pending | null>(null);
  const changed = dirty || editing || !!date;
  function choose(value?: OperatingSettings) {
    setForm(
      value
        ? { ...value, timezone: value.timezone || "Africa/Cairo" }
        : blank(),
    );
    setDirty(false);
    setDate("");
    setEditing(false);
    setMessage("");
    setSuccess(false);
    pending.current = null;
  }
  function clear() {
    forget();
    setTeam(false);
    setHr(false);
    setFinance(undefined);
    setReceiptOpen(false);
    showOverview(true);
    setFloor(false);
    setCatalog(false);
    setPlace(undefined);
    setScope("");
    setGrants([]);
    choose();
  }
  async function load(id: string, selected?: string) {
    const data = await api.load(id);
    setGrants((rows) =>
      rows.map((row) => (row.id === id ? { ...row, name: data.name } : row)),
    );
    setScope(id);
    setPlace(data);
    if (!data.branches.length) showOverview(false);
    setName(data.name);
    const branch = data.branches.find((b) => b.id === selected);
    choose(branch ?? data.branches[0]);
    return !!branch;
  }
  async function init() {
    const { grants: rows, operations: allowed } = await api.session();
    setOperations(allowed === true);
    if (!rows.length) {
      if (webOwner) {
        location.replace("/owner/");
        return;
      }
      clear();
      return;
    }
    setGrants(rows);
    const grant = rows.find((g) => g.id === (scope || last.scope)) ?? rows[0]!;
    const restoring = !scope && grant.id === last.scope;
    const found = await load(
      grant.id,
      restoring ? last.catalogBranch || last.branch : form.id,
    );
    if (
      restoring &&
      found &&
      last.page &&
      [
        "overview",
        "branches",
        "team",
        "partners",
        "supplies",
        "campaigns",
        "payroll",
        "catalog",
        "floor",
        "receipt",
      ].includes(last.page)
    ) {
      const previous =
        last.page === "partners"
          ? ["purchase", "loss"].includes(last.financePage ?? "")
            ? "supplies"
            : ["ad", "renewal"].includes(last.financePage ?? "")
              ? "campaigns"
              : "partners"
          : last.page;
      display(previous as AdminPage);
      restoreScroll();
    } else forget();
  }
  async function run(
    operation: () => Promise<void>,
    kind: "load" | "save" | "logout" | "login" = "load",
  ) {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    setMessage("");
    setSuccess(false);
    setRetry("");
    try {
      await operation();
    } catch (e) {
      const status = e instanceof Failure ? e.status : 0;
      if (kind === "logout") {
        clear();
        setMessage(t.recheck);
        setRetry("logout");
      } else if (status === 403) {
        clear();
        setMessage(t.denied);
        setRetry("load");
      } else if (status === 401) setMessage(t.loginFail);
      else if (status === 429) setMessage(t.rate);
      else if (status === 400) {
        setMessage(t.invalid);
        pending.current = null;
      } else if (status === 409) {
        setMessage(t.conflict);
        setRetry("load");
        pending.current = null;
      } else {
        const save = kind === "save";
        setMessage(save ? t.uncertain : t.offline);
        setRetry(save ? "save" : "load");
      }
    } finally {
      setBusy(false);
      lock.current = false;
    }
  }
  useEffect(() => {
    void run(init);
  }, []);
  useEffect(() => {
    if (!changed) return;
    function warn(e: BeforeUnloadEvent) {
      e.preventDefault();
    }
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [changed]);
  const leave = () => !changed || window.confirm(t.unsaved);
  function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const f = event.currentTarget;
    const data = new FormData(f);
    const password = f.elements.namedItem("password");
    if (password instanceof HTMLInputElement) password.value = "";
    void run(async () => {
      forget();
      const result = await api.login(
        String(data.get("username")),
        String(data.get("password")),
      );
      if (result.workspace === "pos") {
        location.replace("/pos/");
        return;
      }
      if (result.workspace !== "manage") throw new Failure(403);
      await init();
    }, "login");
  }
  function signOut() {
    void run(async () => {
      await api.logout();
      if (webOwner) {
        location.replace("/owner/");
        return;
      }
      clear();
      await init();
    }, "logout");
  }
  function commit(data?: SetupChange) {
    if (lock.current || retry === "load") return;
    if (data) pending.current = { scope, data, key: crypto.randomUUID() };
    const command = pending.current;
    if (!command) return;
    void run(async () => {
      const result = await api.save(command.scope, command.data, command.key);
      await load(command.scope, result.id ?? form.id);
      setSuccess(true);
      setMessage(t.saved);
    }, "save");
  }
  function change(patch: Partial<OperatingSettings>) {
    setForm({ ...form, ...patch });
    setDirty(true);
    setMessage("");
    setSuccess(false);
  }
  const same = !!form.opens && form.opens === form.closes;
  const frozen = busy || !!retry;
  const msg = (
    <div role="status" className={success ? "notice good" : "notice"}>
      {message}
      {retry && (
        <button
          type="button"
          disabled={busy}
          onClick={() =>
            retry === "logout"
              ? signOut()
              : retry === "save"
                ? commit()
                : void run(init)
          }
        >
          {retry === "load" && place ? t.reload : t.retry}
        </button>
      )}
    </div>
  );
  const activePage: AdminPage =
    finance && form.id && place?.owner
      ? finance
      : hr && form.id && place?.owner
        ? "payroll"
        : team && form.id && place?.owner
          ? "team"
          : floor && form.id
            ? "floor"
            : catalog && form.id
              ? "catalog"
              : receiptOpen && form.id
                ? "receipt"
                : overview
                  ? "overview"
                  : "branches";

  usePosition(place ? { scope, branch: form.id ?? "", page: activePage } : {});
  if (!place && webOwner)
    return (
      <main className="owner-loading">
        {busy ? t.loading : msg}
        <a href="/owner/">{t.reload}</a>
      </main>
    );
  if (!place)
    return <SignIn signIn={signIn} msg={msg} frozen={frozen} busy={busy} />;

  const subscription = place.owner && place.plan && (
    <section className="license-summary">
      <strong>{place.plan === "standard" ? t.singleBranch : t.proPlan}</strong>
      {place.proPending && (
        <>
          <p>{t.upgradeHint}</p>
          <button
            type="button"
            disabled={frozen || changed}
            onClick={() => commit({ action: "accept_pro" })}
          >
            {t.upgradePlan}
          </button>
        </>
      )}
    </section>
  );
  function navigate(next: AdminPage) {
    if (next === activePage) return;
    if (activePage === "branches" && changed && !leave()) return;
    const month = document.querySelector<HTMLInputElement>(
      ".fn input[type=month]",
    )?.value;
    forget();
    if (month && (isFinance(next) || next === "overview"))
      last.financeMonth = month;
    display(next);
  }
  function display(next: AdminPage) {
    setFinance(isFinance(next) ? next : undefined);
    setHr(next === "payroll");
    setTeam(next === "team");
    setFloor(next === "floor");
    setCatalog(next === "catalog");
    setReceiptOpen(next === "receipt");
    showOverview(next === "overview");
  }

  const enabled = place.branches.filter((b) => b.order_policy?.enabled).length;
  const configured = place.branches.filter((b) => b.order_policy).length;
  const title = form.name || t.new;

  let content = null;
  if (isFinance(activePage) && form.id) {
    content = (
      <Finance
        section={activePage}
        key={scope + form.id}
        path={scope + "/partners/" + form.id}
        company={place.name}
      />
    );
  } else if (activePage === "payroll" && form.id) {
    content = (
      <Payroll
        key={scope + form.id}
        path={scope + "/payroll/" + form.id}
        company={place.name}
      />
    );
  } else if (activePage === "team" && form.id) {
    content = (
      <Team
        branch={form.name}
        path={scope + "/team/" + form.id}
        exit={() => setTeam(false)}
      />
    );
  } else if (activePage === "floor" && form.id) {
    content = (
      <Floor
        scope={scope}
        branch={form.id}
        title={form.name}
        tenant={place.name}
        back={(next) => {
          setFloor(false);
          showOverview(next === "overview");
          setCatalog(next === "catalog");
        }}
        logout={signOut}
        denied={() => {
          clear();
          setMessage(t.denied);
        }}
      />
    );
  } else if (activePage === "catalog" && form.id) {
    content = (
      <Catalog
        place={place}
        initial={form.id}
        scope={scope}
        back={(id, next) => {
          showOverview(next === "overview");
          setFloor(next === "floor");
          choose(place.branches.find((b) => b.id === id));
          setCatalog(false);
        }}
        logout={signOut}
        denied={() => {
          clear();
          setMessage(t.denied);
        }}
      />
    );
  } else if (activePage === "receipt" && form.id) {
    content = (
      <ReceiptDesigner
        grantId={scope}
        branchId={form.id}
        branchName={form.name}
        tenantName={place.name}
        back={() => setReceiptOpen(false)}
        denied={() => {
          clear();
          setMessage(t.denied);
        }}
      />
    );
  } else {
    content = (
      <div className="layout dashboard">
        {overview ? (
          <main className="overview">
            <header>
              <div>
                <h1>{t.overview}</h1>
                <p>
                  {place.name} / {t.allBranches}
                </p>
              </div>
              <div className="overview-actions">
                {place.owner && (
                  <button
                    type="button"
                    disabled={frozen}
                    onClick={() =>
                      document
                        .querySelector<HTMLDialogElement>("#backups")
                        ?.showModal()
                    }
                  >
                    {backupText.title}
                  </button>
                )}
                <button
                  className="primary"
                  disabled={frozen}
                  onClick={() => showOverview(false)}
                >
                  {t.openBranch} · {title}
                </button>
              </div>
            </header>
            {msg}
            {subscription}
            <div className="stats">
              {[
                [t.allBranches, place.branches.length],
                [t.active, enabled],
                [t.configured, configured],
                [t.review, place.branches.length - configured],
              ].map(([label, value]) => (
                <section key={label}>
                  <p>{label}</p>
                  <strong>{value}</strong>
                </section>
              ))}
            </div>
            {place.owner && form.id && (
              <Finance
                key={"summary" + scope + form.id}
                path={scope + "/partners/" + form.id}
                company={place.name}
                open={(period) => {
                  navigate("partners");
                  last.financeMonth = period;
                }}
              />
            )}
            {place.owner && form.id && (
              <Sales
                key={scope + form.id}
                path={scope + "/sales/" + form.id}
                name={title}
                zone={form.timezone}
              />
            )}
            {place.owner && form.id && (
              <PublicLink
                key={scope + form.id}
                path={scope + "/public-menu/" + form.id}
                name={title}
              />
            )}
            <section>
              <h2>{t.branchSummary}</h2>
              {place.branches.map((b) => (
                <div className="line" key={b.id}>
                  <strong>{b.name}</strong>
                  <bdi>
                    {b.opens || "—"} – {b.closes || "—"}
                  </bdi>
                  <span>
                    {b.order_policy
                      ? b.order_policy.enabled
                        ? t.active
                        : t.inactive
                      : t.pending}
                  </span>
                  <button
                    disabled={frozen}
                    onClick={() => {
                      forget();
                      choose(b);
                      showOverview(false);
                    }}
                  >
                    {t.openBranch}
                  </button>
                </div>
              ))}
            </section>
          </main>
        ) : (
          <main>
            <header>
              <div>
                <h1>{t.edit}</h1>
                <p>
                  {place.name} / {title}
                </p>
              </div>
              <button
                className="primary"
                form="branch"
                disabled={frozen || !dirty || same || editing || !!date}
              >
                {busy ? t.saving : t.save}
              </button>
            </header>
            {msg}
            {subscription}
            <div className="grid">
              <form
                id="branch"
                onSubmit={(e) => {
                  e.preventDefault();
                  if (dirty && !same && !date && !editing) commit(form);
                }}
              >
                <h2>{t.details}</h2>
                <BranchFields
                  owner={place.owner}
                  form={form}
                  change={change}
                  date={date}
                  setDate={setDate}
                  same={same}
                  disabled={frozen || editing}
                />
              </form>
              <section>
                <h2>{t.ready}</h2>
                <div className="line">
                  <span>{t.tenant}</span>
                  <strong>{place.name}</strong>
                  {place.owner && !editing && (
                    <button
                      disabled={dirty || frozen}
                      onClick={() => {
                        setEditing(true);
                        setName(place.name);
                        setMessage("");
                      }}
                    >
                      {t.rename}
                    </button>
                  )}
                </div>
                {editing && (
                  <form
                    className="rename"
                    onSubmit={(e) => {
                      e.preventDefault();
                      commit({ tenant_name: name, version: place.version });
                    }}
                  >
                    <fieldset disabled={frozen}>
                      <label>
                        {t.renameHint}
                        <input
                          value={name}
                          name="tenant"
                          required
                          maxLength={160}
                          onChange={(e) => setName(e.target.value)}
                        />
                      </label>
                      <p>{t.placeImpact}</p>
                      <button className="primary">{t.saveName}</button>
                      <button type="button" onClick={() => setEditing(false)}>
                        {t.cancel}
                      </button>
                    </fieldset>
                  </form>
                )}
                <div className="line">
                  {t.selected}
                  <strong>{title}</strong>
                </div>
                <div className="line">
                  {t.hours}
                  <bdi>
                    {form.opens || "—"} – {form.closes || "—"}
                  </bdi>
                </div>
                <div className="line">
                  {t.serviceRate}
                  <span>{form.order_policy?.service || t.pending}</span>
                </div>
                <div className="line">
                  {t.taxRate}
                  <span>{form.order_policy?.tax || t.pending}</span>
                </div>
                <div className="line">
                  {t.devices}
                  <span>{t.test}</span>
                </div>
                <div className="note">
                  {dirty && <b>{t.draft}</b>}
                  <p>{t.impact}</p>
                </div>
              </section>
            </div>
          </main>
        )}
      </div>
    );
  }

  return (
    <AdminShell
      onOperations={
        operations
          ? () => {
              if (leave()) location.replace("/pos/");
            }
          : null
      }
      page={activePage}
      place={place}
      grants={grants}
      scope={scope}
      branchId={form.id}
      frozen={frozen}
      onNavigate={navigate}
      onScopeChange={(id) => {
        if (leave()) {
          forget();
          void run(async () => {
            await load(id);
          });
        }
      }}
      onBranchChange={(id) => {
        const nextBranch = place.branches.find((b) => b.id === id);
        if (nextBranch && leave()) {
          forget();
          choose(nextBranch);
          if (!webOwner && activePage === "overview") showOverview(false);
        }
      }}
      onCreateBranch={() => {
        if (leave()) {
          choose();
          setTeam(false);
          setHr(false);
          setFinance(undefined);
          setFloor(false);
          setCatalog(false);
          setReceiptOpen(false);
          showOverview(false);
        }
      }}
      onLogout={() => {
        if (leave()) signOut();
      }}
    >
      <WorkspaceBoundary key={activePage}>
        <Suspense fallback={<p role="status">{t.loading}</p>}>
          {content}
        </Suspense>
      </WorkspaceBoundary>
    </AdminShell>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
