"use strict";
function keepInvitation() {
    const newPage = new URL("../go/",location.href);
    newPage.hash = location.hash;
    document.getElementById("compat-download").href = newPage.href;
}
keepInvitation();
window.addEventListener("hashchange",keepInvitation);
