"use strict";
const element = id => document.getElementById(id);
let activeToken = "";
let manifest;
function message(value, bad = false) {
    element("status").textContent = value;
    element("status").toggleAttribute("data-error", bad);
}
function tokenFrom(value) {
    const text = value.trim();
    if (/^[0-9a-f]{32}$/i.test(text)) return text.toLowerCase();
    const match = text.match(/[?&]i=([0-9a-f]{32})(?![0-9a-z])/i);
    return match ? match[1].toLowerCase() : "";
}
function select(value) {
    activeToken = tokenFrom(value);
    const available = !!(window.isSecureContext && window.crypto && window.crypto.subtle);
    element("download").disabled = !(activeToken && available && manifest);
    element("download-chat").disabled = element("download").disabled;
    if (!available) message("请在电脑上的 Edge、Chrome、Safari 或 Firefox 中打开，或使用本机 Codex 按安装步骤接收。", true);
    else if (!activeToken) {
        element("recover").open = true;
        message("这条链接缺少邀请码。请在下方粘贴发送者给的完整链接或邀请码。", true);
    } else message("邀请已识别，可以下载。");
}
async function readFile(url, size) {
    const response = await fetch(url, {credentials:"omit",referrerPolicy:"no-referrer"});
    if (!response.ok) throw new Error("下载服务暂时不可用，请重试，或请发送者直接转发完整安装包。");
    if (!response.body || !response.body.getReader) return new Uint8Array(await response.arrayBuffer());
    const reader = response.body.getReader();
    const output = new Uint8Array(size);
    let pos = 0;
    for (;;) {
        const {done,value} = await reader.read();
        if (done) break;
        if (pos + value.length > size) throw new Error("文件大小与版本记录不一致，请刷新页面。");
        output.set(value,pos); pos += value.length;
        message("正在下载 " + Math.floor(100*pos/size) + "%");
    }
    if (pos !== size) throw new Error("下载中断，请重试。");
    return output;
}
async function hash(data) {
    return Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",data)), b=>b.toString(16).padStart(2,"0")).join("");
}
async function openSealed(keyBytes, bytes) {
    const key = await crypto.subtle.importKey("raw",keyBytes,"AES-GCM",false,["decrypt"]);
    return crypto.subtle.decrypt({name:"AES-GCM",iv:bytes.slice(0,12)},key,bytes.slice(12));
}
async function start() {
    const res = await fetch("./release.json",{credentials:"omit",referrerPolicy:"no-referrer"});
    if (!res.ok) throw new Error();
    manifest = await res.json();
    const legacy = new URLSearchParams(location.hash.slice(1)).get("k");
    if (!tokenFrom(location.href) && legacy && /^[A-Za-z0-9_-]{43}$/.test(legacy)) {
        const decode = s => Uint8Array.from(atob(s.replace(/-/g,"+").replace(/_/g,"/")), c=>c.charCodeAt(0));
        const recovered = await openSealed(decode(legacy),decode(manifest.legacy_ticket));
        select(new TextDecoder().decode(recovered));
    } else select(location.href);
}
element("check").addEventListener("click",()=>select(element("invite").value));
async function downloadBundle(chat) {
    const button = element(chat ? "download-chat" : "download");
    element("download-chat").disabled = element("download").disabled = true;
    try {
        message("正在连接下载服务…");
        let data = manifest;
        if (chat) {
            const response = await fetch("./chat.json",{credentials:"omit",referrerPolicy:"no-referrer"});
            if (!response.ok) throw new Error("暂时读取不到对话框包资料，请稍后重试。");
            data = await response.json();
        }
        const transfer = await readFile(chat ? "./chat-transfer.zip" : "./transfer.zip",data.transfer_bytes);
        if (transfer.length !== data.transfer_bytes || await hash(transfer) !== data.transfer_sha256) throw new Error("下载文件校验失败，请重试。");
        const key = await crypto.subtle.digest("SHA-256",new TextEncoder().encode("MAXx-3.2.0-invite/"+activeToken));
        const clear = await openSealed(key,transfer.slice(data.offset,data.offset+data.sealed_bytes));
        if (await hash(clear) !== data.kit_sha256) throw new Error("安装包校验失败，请重新下载。");
        const url = URL.createObjectURL(new Blob([clear],{type:"application/zip"}));
        const a = document.createElement("a");
        a.href = url; a.download = chat ? "MAXx-3.2.0-Chat.zip" : "MAXx-3.2.0-Setup.zip"; a.textContent = "保存完整安装包";
        const previous = element("save-link"); if (previous) { URL.revokeObjectURL(previous.href); previous.remove(); }
        a.id = "save-link"; element("status").after(a); a.click();
        message("完整安装包已校验。如果浏览器未自动保存，请点“保存完整安装包”。");
    } catch (e) {
        message(e.name === "OperationError" ? "邀请码与安装包不匹配。请复制完整链接或重新输入邀请码。" : (e.message || "下载失败，请重试。"),true);
    } finally { button.disabled = !activeToken; element("download-chat").disabled = element("download").disabled = !activeToken; }
}
element("download").addEventListener("click",()=>downloadBundle(false));
element("download-chat").addEventListener("click",()=>downloadBundle(true));
start().catch(()=>{ message("无法读取邀请或版本资料。请重新打开完整链接，或请发送者转发安装包。",true); element("recover").open = true; });
