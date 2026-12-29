import { el } from "../catalog/display.js";
import { helpText as h, o } from "./ar.js";
type Kind = "water" | "help" | "bill";
type Data = { paid: boolean; rated: boolean; pending: Kind[] };
export function services(root: HTMLElement, key: string, served: boolean) {
  const modal = el("dialog"),
    body = el("section");
  modal.className = "cart service-sheet";
  modal.setAttribute("aria-label", h.title);
  function button(label: string, run: () => void) {
    const b = el("button", label);
    b.type = "button";
    b.onclick = run;
    return b;
  }
  modal.append(
    el("h2", h.title),
    body,
    button(o.backTrack, () => modal.close()),
  );
  root.append(modal);
  const controller = new AbortController();
  modal.onclose = () => {
    controller.abort();
    modal.remove();
  };
  modal.showModal();
  async function request(payload?: object, id = crypto.randomUUID()) {
    body.replaceChildren(el("p", "…"));
    try {
      const response = await fetch("/api/v1/customer/service/", {
        cache: "no-store",
        mode: "same-origin",
        redirect: "error",
        signal: AbortSignal.any([
          controller.signal,
          AbortSignal.timeout(12000),
        ]),
        headers: {
          "X-Order-Key": key,
          ...(payload
            ? {
                "Content-Type": "application/json",
                "Idempotency-Key": id,
                "X-CSRFToken":
                  document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/)?.[1] ??
                  "",
              }
            : {}),
        },
        ...(payload ? { method: "POST", body: JSON.stringify(payload) } : {}),
      });
      if (response.status === 409 && payload) {
        void request();
        return;
      }
      if (!response.ok) throw Error();
      const data: Data = await response.json();
      if (!modal.open) return;
      body.replaceChildren();
      if (data.paid) body.append(el("b", h.paid));
      else
        for (const kind of ["water", "help", "bill"] as const) {
          const b = button(h[kind], () => void request({ kind }));
          if (data.pending.includes(kind)) {
            b.disabled = true;
            b.append(" · " + h.pending);
          }
          body.append(b);
        }
      if (data.rated) body.append(el("p", h.rated));
      else if (served) {
        let stars = 0;
        const row = el("div"),
          note = el("input"),
          submit = button(
            h.send,
            () =>
              void request({ kind: "rating", stars, note: note.value.trim() }),
          );
        submit.disabled = true;
        note.placeholder = h.note;
        note.setAttribute("aria-label", h.note);
        note.maxLength = 250;
        const choices = [1, 2, 3, 4, 5].map((n) => {
          const b = button("★", () => {
            stars = n;
            submit.disabled = false;
            choices.forEach((v, i) => {
              v.classList.toggle("lit", i < n);
              v.setAttribute("aria-pressed", String(i + 1 === n));
            });
          });
          b.setAttribute("aria-label", n + " " + h.score);
          b.setAttribute("aria-pressed", "false");
          return b;
        });
        row.append(...choices);
        body.append(el("h3", h.rating), row, note, submit);
      }
    } catch {
      if (modal.open)
        body.replaceChildren(
          el("p", h.error),
          button(o.retry, () => void request(payload, id)),
        );
    }
  }
  void request();
}
