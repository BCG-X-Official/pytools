// Customisations of the documentation pages, in plain JavaScript: Sphinx no longer
// loads jQuery since Sphinx 6.

// containers for the version selector: "#navbar-end" in pydata-sphinx-theme < 0.13,
// ".navbar-header-items__end" (header) and ".sidebar-header-items__end" (sidebar on
// narrow screens) in later versions
const VERSION_SELECTOR_CONTAINERS = [
    "#navbar-end",
    ".navbar-header-items__end",
    ".sidebar-header-items__end",
].join(", ");

document.addEventListener("DOMContentLoaded", function() {
    document.querySelectorAll("a.reference.external").forEach(function(link) {
        link.setAttribute("target", "_blank");
    });
    DOCUMENTATION_OPTIONS.VERSION = DOCS_VERSIONS.current;
    buildVersionSelector();
});


const buildVersionSelector = function() {

    const activeDocsVersion = getActiveDocsVersion();

    document.querySelectorAll(VERSION_SELECTOR_CONTAINERS).forEach(function(container) {
        const versionDropdown = document.createElement("div");
        versionDropdown.className = "navbar-end-item navbar-item";

        const versionSelector = document.createElement("select");
        versionSelector.setAttribute("aria-label", "Documentation version");
        versionSelector.addEventListener("change", function() {
            // look up the version in DOCS_VERSIONS by its index, rather than
            // navigating to a URL built from the text of the DOM
            navigateToDocsVersion(DOCS_VERSIONS.all[versionSelector.selectedIndex]);
        });

        DOCS_VERSIONS.all.forEach(function(docsVersion) {
            const option = document.createElement("option");
            option.textContent = "Version: " + docsVersion;
            option.value = docsVersion;
            option.selected = docsVersion.startsWith(activeDocsVersion);
            versionSelector.appendChild(option);
        });

        versionDropdown.appendChild(versionSelector);
        container.appendChild(versionDropdown);
    });
}

const getActiveDocsVersion = function() {
    const currentLocation = window.location + "";
    if (currentLocation.indexOf("docs-version") === -1) {
        return DOCS_VERSIONS.current;
    } else {
        const rExp = /.*docs-version\/(\d-\d.*)\/.*/g;
        const matches = rExp.exec(currentLocation);
        if (matches && matches.length > 1) {
            // convert back from URL to real version string
            return matches[1].split("-").join(".");
        } else {
            return DOCS_VERSIONS.current;
        }
    }
}

const navigateToDocsVersion = function(targetVersion) {
    // only navigate to versions of the form <major>.<minor>[...]
    const versionMatch = /^(\d+)\.(\d+)/.exec(targetVersion || "");
    if (!versionMatch) {
        return;
    }
    const currentLocation = window.location + "";
    const subUrl = "docs-version/" + versionMatch[1] + "-" + versionMatch[2] + "/index.html";

    if (currentLocation.indexOf("docs-version/") > 0) {
        const startIndex = currentLocation.indexOf("docs-version/");
        window.location = currentLocation.substring(0, startIndex) + subUrl;
    } else {
        // relative path from the current page to the documentation root, which
        // Sphinx >= 7.2 stores in the "data-content_root" attribute of <html>
        // (only accepted if it is a plain relative path such as "./" or "../../")
        const contentRoot = document.documentElement.dataset.content_root || "";
        const relativeRoot = /^(\.\/|(\.\.\/)+)?$/.test(contentRoot) ? contentRoot : "";
        window.location = relativeRoot + subUrl;
    }
}
