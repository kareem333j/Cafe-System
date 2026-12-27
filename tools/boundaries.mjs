import { posix as paths } from "node:path";
export const allowed = {
  "frontend/menu": ["contracts", "ui-tokens"],
  "frontend/admin": ["contracts", "ui-tokens"],
  "backend/core": ["contracts"],
  "backend/api": ["core", "contracts"],
  "backend/worker": ["core"],
  "desktop/pos": ["contracts", "ui-tokens", "devices"],
  "desktop/devices": [],
  "shared/contracts": [],
  "shared/ui-tokens": [],
  "shared/config": [],
};
const layers = {
  domain: ["domain"],
  application: ["domain", "application"],
  transport: ["application", "transport"],
  infrastructure: ["domain", "application", "infrastructure"],
};
export function violation(file, source) {
  const unit = file.split("/").slice(0, 2).join("/");
  if (!Object.hasOwn(allowed, unit)) return;
  const [, owner, layer] =
    file.match(/^backend\/core\/src\/modules\/([^/]+)\/([^/]+)/) || [];
  if (!source.startsWith(".")) {
    if (source.startsWith("@cafe/") && !allowed[unit].includes(source.slice(6)))
      return "Disallowed workspace dependency";
    if (layer === "domain") return "Domain imports must be local";
    if (unit === "shared/contracts" && source.startsWith("node:"))
      return "Contracts must be browser-safe";
    return;
  }
  const resolved = paths.normalize(paths.join(paths.dirname(file), source));
  if (!resolved.startsWith(unit + "/src/"))
    return "Use a public package export";
  if (layer && Object.hasOwn(layers, layer)) {
    const [, target, targetLayer] =
      resolved.match(/^backend\/core\/src\/modules\/([^/]+)\/([^/]+)/) || [];
    if (owner !== target) return "Use a port and wire it at composition time";
    if (!layers[layer].includes(targetLayer))
      return "Layer direction violation";
  }
}
export default {
  meta: { schema: [], messages: { boundary: "{{reason}}: {{source}}" } },
  create(context) {
    function inspect(node) {
      const source = node.source?.value;
      if (typeof source !== "string") return;
      const file = paths.relative(
        context.cwd.replaceAll("\\", "/"),
        context.filename.replaceAll("\\", "/"),
      );
      const reason = violation(file, source);
      if (reason)
        context.report({
          node,
          messageId: "boundary",
          data: { reason, source },
        });
    }
    return {
      ImportDeclaration: inspect,
      ExportAllDeclaration: inspect,
      ExportNamedDeclaration: inspect,
      ImportExpression: inspect,
    };
  },
};
