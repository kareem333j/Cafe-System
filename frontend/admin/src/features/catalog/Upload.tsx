import type { PhotoReview } from "@cafe/contracts";
import { useEffect, useState, useRef } from "react";
import { Failure, request } from "../tenancy/api.js";
import { m } from "./ar.js";
import { Picture } from "./fields.js";

type Props = {
  path: string;
  initial: string;
  value: string;
  change: (image: string) => void;
  review: (active: boolean) => void;
  denied: () => void;
};
type Job = { id: string } | { file: File; key: string };
export function Upload({
  path,
  initial,
  value,
  change,
  review,
  denied,
}: Props) {
  const [job, setJob] = useState<Job>(),
    [result, setResult] = useState<PhotoReview>(),
    [message, show] = useState(""),
    [error, fail] = useState(false),
    [dark, toggle] = useState(false),
    [low, reduce] = useState(false),
    [mode, select] = useState("full");
  const serial = useRef(0);
  useEffect(
    () => () => {
      serial.current++;
    },
    [],
  );
  function close() {
    serial.current++;
    setJob(undefined);
    setResult(undefined);
    show("");
    fail(false);
    review(false);
  }
  async function run(task: Job) {
    const token = ++serial.current;
    setJob(task);
    review(true);
    fail(false);
    setResult(undefined);
    select("full");
    try {
      let info: PhotoReview;
      if ("file" in task) {
        const f = task.file;
        if (
          f.size > 8388608 ||
          !f.size ||
          !["image/png", "image/jpeg", "image/webp"].includes(f.type)
        )
          throw new Failure(400);
        const form = new FormData();
        form.append("photo", f, "product");
        show(m.uploading);
        info = await request<PhotoReview>(path, form, task.key);
      } else {
        show(m.processing);
        info = await request<PhotoReview>(path + "/" + task.id);
      }
      if (serial.current !== token) return;
      for (
        let i = 0;
        i < 25 && (info.status === "queued" || info.status === "working");
        i++
      ) {
        show(m.processing);
        await new Promise((resolve) => setTimeout(resolve, 1200));
        if (serial.current !== token) return;
        info = await request<PhotoReview>(path + "/" + info.id);
        if (serial.current !== token) return;
      }
      if (info.status === "failed") {
        if ("file" in task) setJob({ ...task, key: crypto.randomUUID() });
        throw new Failure(400);
      }
      if (info.status !== "ready") {
        setJob({ id: info.id });
        show(m.waiting);
        fail(true);
        return;
      }
      setResult(info);
      show("");
    } catch (e) {
      if (token !== serial.current) return;
      if (e instanceof Failure && e.status === 403) {
        denied();
        return;
      }
      show(e instanceof Failure && e.status === 400 ? m.wrong : m.offline);
      fail(true);
    }
  }
  const ready = result?.status === "ready" ? result : undefined;
  const modes = ready?.files["cut-96.webp"] ? ["full", "cut"] : ["full"];
  return (
    <div className="upload">
      {!job && (
        <>
          <label>
            {m.upload}
            <input
              type="file"
              accept="image/png,image/jpeg,image/webp"
              onChange={(e) => {
                const file = e.target.files?.[0];
                e.target.value = "";
                if (file) void run({ file, key: crypto.randomUUID() });
              }}
            />
          </label>
          <p>{m.limits}</p>
          <div className="actions">
            {value.includes(":") && (
              <button
                type="button"
                onClick={() => void run({ id: value.split(":")[0]! })}
              >
                {m.again}
              </button>
            )}
            {value !== initial && (
              <button type="button" onClick={() => change(initial)}>
                {m.undo}
              </button>
            )}
          </div>
        </>
      )}
      {job && (
        <>
          <div className="editor-top">
            <h3>{m.compare}</h3>
            <button type="button" onClick={close}>
              {m.cancel}
            </button>
          </div>
          {message && <p role="status">{message}</p>}
          {error && (
            <button type="button" onClick={() => void run(job)}>
              {m.retry}
            </button>
          )}
        </>
      )}
      {ready && (
        <>
          <p>
            {ready.width} × {ready.height} ·{" "}
            {ready.transparent
              ? m.transparent
              : modes.length === 1
                ? m.uncertain
                : m.review}
          </p>
          <div className="actions">
            <button type="button" onClick={() => toggle(!dark)}>
              {dark ? m.light : m.dark}
            </button>
            <label className="tick">
              <input
                type="checkbox"
                checked={low}
                onChange={(e) => reduce(e.target.checked)}
              />
              {m.saveData}
            </label>
          </div>
          <div className={"compare" + (dark ? " dark" : "")}>
            {modes.map((v) => (
              <div key={v}>
                <Picture
                  path={path}
                  item={{ name: m.photo, image: ready.id + ":" + v }}
                  width={320}
                  low={low}
                />
                <button
                  type="button"
                  className={mode === v ? "selected" : ""}
                  aria-pressed={mode === v}
                  onClick={() => select(v)}
                >
                  {v === "cut" ? m.cut : m.full}
                </button>
              </div>
            ))}
          </div>
          <h3>{m.sizePreview}</h3>
          <div className={"samples" + (dark ? " dark" : "")}>
            {[96, 160, 320].map((w, i) => {
              const file = ready.files[mode + "-" + w + ".webp"]!;
              return (
                <div key={mode + w}>
                  <Picture
                    path={path}
                    item={{ name: m.photo, image: ready.id + ":" + mode }}
                    width={w}
                    low={low}
                  />
                  <p>
                    {m.previewSizes[i]} · {file.width} × {file.height} ·{" "}
                    {file.bytes} {m.bytes} {file.over && m.large}
                  </p>
                </div>
              );
            })}
          </div>
          <button
            type="button"
            className="primary"
            onClick={() => {
              change(ready.id + ":" + mode);
              close();
            }}
          >
            {mode === "full" ? m.approved : m.useCut}
          </button>
        </>
      )}
    </div>
  );
}
