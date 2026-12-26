const fs = require("fs");
const path = require("path");

const root = path.resolve(__dirname, "..");
const source = path.join(root, "frontend");
const output = path.join(root, "public");

fs.rmSync(output, {recursive: true, force: true});
fs.mkdirSync(output, {recursive: true});
for (const file of fs.readdirSync(source)) {
  fs.copyFileSync(path.join(source, file), path.join(output, file));
}
