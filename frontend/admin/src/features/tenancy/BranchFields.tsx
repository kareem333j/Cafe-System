import type { OperatingSettings } from "@cafe/contracts";
import { ar as t } from "../../app/ar.js";
const zones = Intl.supportedValuesOf("timeZone");
type Props = {
  owner: boolean;
  form: OperatingSettings;
  change: (patch: Partial<OperatingSettings>) => void;
  date: string;
  setDate: (date: string) => void;
  same: boolean;
  disabled: boolean;
};
export function BranchFields({
  owner,
  form,
  change,
  date,
  setDate,
  same,
  disabled,
}: Props) {
  const policy = form.order_policy;
  return (
    <fieldset disabled={disabled}>
      {!form.id && <p>{t.empty}</p>}
      <fieldset disabled={!owner}>
        <legend>{t.pricing}</legend>
        {policy && typeof policy.enabled === "boolean" ? (
          <>
            <p>{t.explain}</p>
            {(["discount", "service", "tax"] as const).map((k) => (
              <label key={k}>
                {k === "discount"
                  ? t.discount
                  : k === "service"
                    ? t.serviceRate
                    : t.taxRate}
                <input
                  name={k}
                  required
                  inputMode="decimal"
                  dir="ltr"
                  pattern="(100([.]0{1,2})?|[0-9]{1,2}([.][0-9]{1,2})?)"
                  value={policy[k]}
                  onChange={(e) =>
                    change({ order_policy: { ...policy, [k]: e.target.value } })
                  }
                />
              </label>
            ))}
            {(["tax_service", "enabled"] as const).map((k) => (
              <label key={k}>
                <input
                  style={{ width: "auto" }}
                  type="checkbox"
                  name={k}
                  checked={policy[k]}
                  onChange={(e) =>
                    change({
                      order_policy: { ...policy, [k]: e.target.checked },
                    })
                  }
                />
                {k === "enabled" ? t.enable : t.taxService}
              </label>
            ))}
          </>
        ) : (
          <>
            <p>{t.paused}</p>
            {owner && (
              <button
                type="button"
                onClick={() =>
                  change({
                    order_policy: {
                      enabled: false,
                      discount: "",
                      service: "",
                      tax: "",
                      tax_service: false,
                    },
                  })
                }
              >
                {t.choosePolicy}
              </button>
            )}
          </>
        )}
      </fieldset>
      <label>
        {t.name}
        <input
          name="name"
          required
          maxLength={160}
          value={form.name}
          onChange={(e) => change({ name: e.target.value })}
        />
      </label>
      <label>
        {t.address}
        <input
          name="address"
          required
          maxLength={300}
          value={form.address}
          onChange={(e) => change({ address: e.target.value })}
        />
      </label>
      <div className="pair">
        {(["opens", "closes"] as const).map((k) => (
          <label key={k}>
            {k === "opens" ? t.from : t.to}
            <input
              type="time"
              required
              name={k}
              value={form[k]}
              onChange={(e) => change({ [k]: e.target.value })}
            />
          </label>
        ))}
      </div>
      <p className={same ? "bad" : ""}>
        {same
          ? t.same
          : form.closes && form.closes < form.opens
            ? t.overnight
            : t.schedule}
      </p>
      <label>
        {t.day}
        <input
          type="time"
          name="day_start"
          required
          value={form.day_start}
          onChange={(e) => change({ day_start: e.target.value })}
        />
      </label>
      <label>
        {t.timezone}
        <input
          dir="ltr"
          name="timezone"
          required
          list="zones"
          value={form.timezone}
          onChange={(e) => change({ timezone: e.target.value })}
        />
      </label>
      <datalist id="zones">
        {zones.map((z) => (
          <option key={z}>{z}</option>
        ))}
      </datalist>
      <p>{t.zoneHint}</p>
      <div className="pair dates">
        <label>
          {t.dates}
          <input
            type="date"
            name="closed"
            value={date}
            onChange={(e) => setDate(e.target.value)}
          />
        </label>
        <button
          type="button"
          disabled={!date}
          onClick={() => {
            change({
              closed_dates: [...new Set([...form.closed_dates, date])].sort(),
            });
            setDate("");
          }}
        >
          {t.add}
        </button>
      </div>
      {form.closed_dates.map((d) => (
        <button
          className="chip"
          key={d}
          type="button"
          aria-label={t.remove + " " + d}
          onClick={() =>
            change({
              closed_dates: form.closed_dates.filter((x) => x !== d),
            })
          }
        >
          {d} ×
        </button>
      ))}
    </fieldset>
  );
}
