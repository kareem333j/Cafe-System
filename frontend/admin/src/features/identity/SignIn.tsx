import type { FormEvent, ReactNode } from "react";
import { ar as t } from "../../app/ar.js";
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
        <div className="mark">{t.brand}</div>
        <h1>{t.login}</h1>
        <p>{t.hint}</p>
        {msg}
        <fieldset disabled={frozen}>
          <label>
            {t.username}
            <input
              name="username"
              autoComplete="username"
              required
              maxLength={150}
            />
          </label>
          <label>
            {t.password}
            <input
              name="password"
              type="password"
              autoComplete="current-password"
              required
              maxLength={1024}
            />
          </label>
          <label>
            {t.token}
            <input
              name="token"
              autoComplete="one-time-code"
              inputMode="numeric"
              pattern="[0-9]{6}"
              required
              maxLength={6}
            />
          </label>
          <button className="primary">{busy ? t.loading : t.enter}</button>
        </fieldset>
      </form>
    </main>
  );
}
