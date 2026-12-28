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
    const buffer = await sharp(fileURLToPath(file))
      .resize({ width, height: width, fit: "inside", withoutEnlargement: true })
      .webp({ quality: 80 })
      .toBuffer();

    await writeFile(new URL(name + "-" + width + ".webp", dir), buffer);
  }
}
