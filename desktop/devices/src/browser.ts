/** Local diagnostic only. No hardware result is inferred from browser completion. */
export async function playAlert(signal: AbortSignal): Promise<void> {
  signal.throwIfAborted();
  const context = new AudioContext();
  let timer: number | undefined;
  try {
    const tone = context.createOscillator();
    const gain = context.createGain();
    tone.frequency.value = 820;
    tone.connect(gain).connect(context.destination);
    const t = context.currentTime;
    gain.gain.setValueAtTime(0, t);
    gain.gain.linearRampToValueAtTime(0.12, t + 0.015);
    gain.gain.exponentialRampToValueAtTime(0.0001, t + 0.38);
    await new Promise<void>((resolve, reject) => {
      signal.addEventListener("abort", () => reject(new Error("Cancelled")), {
        once: true,
      });
      timer = window.setTimeout(
        () => reject(new Error("Audio unavailable")),
        2500,
      );
      tone.onended = () => resolve();
      tone.start(t);
      tone.stop(t + 0.4);
      void context.resume().catch(reject);
    });
  } finally {
    window.clearTimeout(timer);
    await context.close();
  }
}

export function requestPrint(openDialog: () => void): "unconfirmed" {
  openDialog();
  return "unconfirmed";
}
