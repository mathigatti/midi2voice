import { render, type Options } from "./core.js";

const scope = self as unknown as { onmessage: (e: MessageEvent<{ id: number; options: Options }>) => void; postMessage(m: unknown, move?: Transferable[]): void };
scope.onmessage = async ({ data: { id, options } }) => {
  try {
    const song = await render(options, (stage, part) => scope.postMessage({ id, stage, part }));
    scope.postMessage({ id, song }, [song.audio.buffer as ArrayBuffer]);
  } catch (error) {
    scope.postMessage({ id, error: error instanceof Error ? error.message : String(error) });
  }
};
