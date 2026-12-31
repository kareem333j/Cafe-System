import type { FormEvent, ReactNode } from "react";
import { ar as t, stationName } from "../../app/ar.js";
export function SignIn({
  signIn,
  msg,
  busy,
  frozen,
}: {
  signIn: (e: FormEvent<HTMLFormElement>) => void;
  msg: ReactNode;
  busy: boolean;
  frozen: boolean;
}) {
  return (
    <main className="signin">
      <form onSubmit={signIn}>
        {!("cafeNavigation" in window) && (
          <div className="mark">
            {stationName && (
              <img src="/station-logo.png" width="38" height="38" alt="" />
            )}
            <span>{stationName || t.brand}</span>
          </div>
        )}
        <h1>{t.login}</h1>
        <p>{t.hint}</p>
        {msg}
        <fieldset disabled={frozen}>
          <label>
            {t.username}
            <input
              id="username"
              name="username"
              autoComplete="username"
              required
              maxLength={150}
            />
          </label>
          <label>
            {t.password}
            <input
              id="password"
              name="password"
              type="password"
              autoComplete="current-password"
              required
              maxLength={1024}
            />
          </label>
          <button className="primary">{busy ? t.loading : t.enter}</button>
        </fieldset>
      </form>
    </main>
  );
}
