// `npm run build`: next build with a larger Node heap.
//
// The production build (webpack with Sentry source maps) needs close to 2 GB
// of heap, Node's default limit on the GitHub runners, so it ran out of memory
// there (CI frontend-build, the e2e boot and the production deploy all run
// `npm run build`). NODE_OPTIONS reaches Next's build workers too. A heap size
// already set in NODE_OPTIONS is kept as it is.
import { spawn } from "node:child_process";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const next = require.resolve("next/dist/bin/next");
const options = process.env.NODE_OPTIONS || "";
const env = { ...process.env };
if (!/--max-old-space-size/.test(options)) env.NODE_OPTIONS = `${options} --max-old-space-size=4096`.trim();

const child = spawn(process.execPath, [next, "build", ...process.argv.slice(2)], { stdio: "inherit", env });
child.on("exit", (code, signal) => process.exit(signal ? 1 : code ?? 1));
