import { loadPyodide } from "./pyodide/pyodide.mjs";

async function start() {
    const [python, source] = await Promise.all([
        loadPyodide({indexURL: new URL("./pyodide/", import.meta.url).href}),
        fetch(new URL("./example.zip", import.meta.url))
    ]);
    if (!source.ok) throw new Error("Unable to load the Python example");
    python.unpackArchive(await source.arrayBuffer(), "zip");
    // User input crosses the Python boundary as arguments, never as code.
    return python.runPython(`
import json
from symbolic import explain

def calculate(text, variable):
    try:
        return json.dumps(explain(text, variable or None))
    except ValueError as error:
        return json.dumps({"error": str(error)})

calculate
`);
}

const ready = start();
self.onmessage = async ({data}) => {
    try {
        const calculate = await ready;
        self.postMessage(JSON.parse(calculate(data.input, data.name)));
    } catch {
        self.postMessage({error: "Could not run the example. Try reloading the page or running symbolic.py locally."});
    }
};
