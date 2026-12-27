import { playAlert, requestPrint } from "@cafe/devices";
import { ar } from "./ar.js";

export function mountDevices(
  get: <T extends HTMLElement = HTMLElement>(id: string) => T,
) {
  const root = get("devices"),
    dialog = get<HTMLDialogElement>("preview-pane"),
    sound = get<HTMLButtonElement>("sound-test"),
    paper = get<HTMLSelectElement>("paper");
  const soundAnswer = get("sound-answer"),
    printAnswer = get("print-answer"),
    soundState = get("sound-state"),
    printState = get("print-state"),
    paperState = get("paper-state");
  let active: AbortController | undefined;
  function resetPaper() {
    get("ticket").dataset.width = paper.value;
    printAnswer.hidden = true;
    printState.textContent = ar.printHint;
    paperState.textContent = ar.notTested;
  }
  paper.onchange = resetPaper;
  get("preview").onclick = () => dialog.showModal();
  get("close-preview").onclick = () => dialog.close();
  get("print-test").onclick = () => {
    printAnswer.hidden = true;
    try {
      requestPrint(() => window.print());
      paperState.textContent = printState.textContent = ar.printAsk;
      printAnswer.hidden = false;
    } catch {
      printState.textContent = paperState.textContent = ar.printFail;
    }
  };
  function acknowledgePrint(ok: boolean) {
    printAnswer.hidden = true;
    const label = paper.value === "58" ? ar.small : ar.wide;
    paperState.textContent = printState.textContent = ok
      ? ar.printOk + " · " + label
      : ar.printFail;
    if (ok) dialog.close();
  }
  get("clear").onclick = () => acknowledgePrint(true);
  get("unclear").onclick = () => acknowledgePrint(false);
  sound.onclick = async () => {
    if (sound.disabled) return;
    sound.disabled = true;
    soundAnswer.hidden = true;
    soundState.textContent = ar.playing;
    const controller = new AbortController();
    active = controller;
    try {
      await playAlert(controller.signal);
      if (controller.signal.aborted) return;
      soundState.textContent = ar.soundAsk;
      soundAnswer.hidden = false;
      get("heard").focus();
    } catch {
      if (!controller.signal.aborted) soundState.textContent = ar.soundFail;
    } finally {
      if (active === controller) {
        sound.disabled = false;
        active = undefined;
      }
    }
  };
  function heard(ok: boolean) {
    soundState.textContent = ok ? ar.soundOk : ar.soundFail;
    soundAnswer.hidden = true;
    sound.focus();
  }
  get("heard").onclick = () => heard(true);
  get("silent").onclick = () => heard(false);
  return (enabled: boolean) => {
    root.hidden = !enabled;
    if (enabled) return;
    active?.abort();
    active = undefined;
    sound.disabled = false;
    soundState.textContent = ar.notTested;
    soundAnswer.hidden = true;
    dialog.close();
    resetPaper();
  };
}
