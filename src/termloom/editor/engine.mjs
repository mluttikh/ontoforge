// The engine on the command line: reads a project as JSON on stdin ({settings, files, external, paths,
// prefixes}; see checkProject in checks.js) and writes what it finds as JSON on stdout. termloom's Python
// code runs it (engine.py), so `termloom validate`, the website build and the editor share one
// implementation of the checks.
import { checkProject } from "./checks.js";

let input = "";
for await (const chunk of process.stdin) input += chunk;
process.stdout.write(JSON.stringify(checkProject(JSON.parse(input))));
