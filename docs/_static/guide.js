const menu = document.querySelector(".menu");
menu.hidden = false;
menu.addEventListener("click", () => {
    menu.setAttribute("aria-expanded", String(menu.getAttribute("aria-expanded") !== "true"));
});

// A pasted console session should contain only the user's input.
for (const block of document.querySelectorAll("article .highlight pre")) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "copy";
    button.textContent = "Copy";
    button.setAttribute("aria-label", "Copy code");
    button.addEventListener("click", async () => {
        const lines = block.textContent.trimEnd().split("\n");
        let code = lines;
        if (lines[0].startsWith(">>> ")) {
            code = lines.filter(line => /^(>>> |\.\.\.( |$))/.test(line))
                        .map(line => line.slice(4));
        } else if (lines[0].startsWith("$ ")) {
            code = lines.filter(line => line.startsWith("$ ")).map(line => line.slice(2));
        }
        try {
            await navigator.clipboard.writeText(code.join("\n"));
            button.textContent = "Copied";
        } catch {
            button.textContent = "Select manually";
        }
        setTimeout(() => { button.textContent = "Copy"; }, 1800);
    });
    block.parentElement.append(button);
}
