import { fileURLToPath } from "node:url";
import sharp from "sharp";
import { mkdir, writeFile } from "node:fs/promises";
const target = process.argv[2] === "menu" ? "../menu" : ".";
const dir = new URL(`${target}/dist/site/media/`, import.meta.url);
await mkdir(dir, { recursive: true });
for (const name of ["latte", "cappuccino", "croissant", "cheesecake"]) {
  const file = new URL(
    "../../CafeSys-Handoff/assets/" + name + ".png",
    import.meta.url,
  );
  for (const width of [96, 160, 320, 480]) {
    const image = sharp(fileURLToPath(file));
    if (target === "../menu") {
      // Extend only the studio backdrop of the four square handoff photographs.
      const margin = Math.round(width * 0.69);
      const banner = await image
        .clone()
        .resize({
          width,
          height: width,
          fit: "inside",
          withoutEnlargement: true,
        })
        .extend({
          left: margin,
          right: margin,
          top: 0,
          bottom: 0,
          extendWith: "copy",
        })
        .webp({ quality: 80 })
        .toBuffer();
      await writeFile(new URL(name + "-wide-" + width + ".webp", dir), banner);
      const edge = Math.round(width * 0.235);
      image.extend({
        left: edge,
        right: edge,
        top: 0,
        bottom: 0,
        extendWith: "copy",
      });
    }
    const buffer = await image
      .resize({ width, height: width, fit: "inside", withoutEnlargement: true })
      .webp({ quality: 80 })
      .toBuffer();

    await writeFile(new URL(name + "-" + width + ".webp", dir), buffer);
  }
}
