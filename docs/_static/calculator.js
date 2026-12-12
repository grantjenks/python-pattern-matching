const samples = JSON.parse(document.getElementById("examples").textContent);
const form = document.getElementById("differentiate");
const {expression, variable} = form.elements;
const presets = document.getElementById("presets");
const progress = document.getElementById("progress");
const answer = document.getElementById("answer");
const trace = document.getElementById("trace");
const workerURL = new URL("worker.js", document.currentScript.src);
let worker;
let timer;

function message(text) {
    progress.hidden = !text;
    progress.textContent = text;
    answer.hidden = Boolean(text);
}

function display(data) {
    message("");
    document.getElementById("question").textContent = data.variable
        ? `d/d${data.variable} (${data.expression})`
        : data.expression;
    document.querySelector(".before").hidden = !data.variable;
    document.getElementById("raw").textContent = data.raw;
    document.getElementById("result").textContent = data.result;

    const rows = trace.querySelector("tbody");
    rows.replaceChildren();
    for (const [rule, before, after] of data.steps) {
        const row = rows.insertRow();
        for (const value of [before, rule, after]) row.insertCell().textContent = value;
    }
    const count = data.steps.length;
    trace.hidden = count === 0;
    trace.querySelector("summary").textContent =
        `${count} simplification ${count === 1 ? "step" : "steps"}`;
}

function cancelPending() {
    if (timer) {
        clearTimeout(timer);
        timer = undefined;
        worker.terminate();
        worker = undefined;
    }
}

function unavailable() {
    cancelPending();
    message("Python could not load. Try a preset or download symbolic.py to run the example locally.");
}

function run(simplify = false) {
    cancelPending();
    const input = expression.value.trim();
    const name = simplify ? null : variable.value.trim();
    if (!input || (!simplify && !name)) {
        message("Enter an expression and, for a derivative, a variable.");
        return;
    }
    const sample = samples.find(item => item.input === input && item.variable === name);
    for (const button of presets.children) {
        button.setAttribute("aria-pressed", String(button.textContent === sample?.label));
    }
    if (sample) {
        display(sample);
        return;
    }

    message(worker ? "Calculating…" : "Loading Python in your browser…");
    try {
        worker ??= new Worker(workerURL, {type: "module"});
        worker.onerror = unavailable;
        worker.onmessage = ({data}) => {
            clearTimeout(timer);
            timer = undefined;
            if (data.error) message(data.error);
            else display(data);
        };
        timer = setTimeout(unavailable, 60000);
        worker.postMessage({input, name: name ?? ''});
    } catch {
        unavailable();
    }
}

for (const sample of samples) {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = sample.label;
    button.addEventListener("click", () => {
        expression.value = sample.input;
        variable.value = sample.variable || "x";
        run(!sample.variable);
    });
    presets.append(button);
}
form.addEventListener("submit", event => {
    event.preventDefault();
    run(event.submitter?.value === "simplify");
});
presets.firstChild.click();
document.getElementById("calculator").hidden = false;
