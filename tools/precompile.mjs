// 產生瀏覽器版時用（build_site.py）：在 Pyodide 裡先把 Python 程式編譯好，手機不用每次開啟都重編（啟動時間少約六成）。
// 用法：node precompile.mjs py資料夾 程式.zip 輸出程式.zip 輸出標準程式庫.zip。要用 Pyodide 自己的 Python 編，版本才會一樣
import fs from "node:fs";
import { pathToFileURL } from "node:url";
const [, , dir, app, outApp, outStd] = process.argv;
const { loadPyodide } = await import(pathToFileURL(`${dir}/pyodide.mjs`).href);
const py = await loadPyodide({ indexURL: `${dir}/` });
await py.loadPackage("numpy", { messageCallback() {} });
py.FS.writeFile("/app.zip", fs.readFileSync(app));
py.FS.writeFile("/std.zip", fs.readFileSync(`${dir}/python_stdlib.zip`));
py.runPython(`
import importlib._bootstrap_external as ext
import importlib.util, pathlib, sysconfig, zipfile

def pyc(data, path):
    """不比對原始檔時間的 .pyc（PEP 552 unchecked）"""
    return ext._code_to_hash_pyc(compile(data, path, "exec", dont_inherit=True), importlib.util.source_hash(data), False)

pack = lambda path: zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED)
cached = lambda name: importlib.util.cache_from_source(name)
with zipfile.ZipFile("/app.zip") as src, pack("/out.zip") as out:  # 解開到 /：app/ 是遊戲，numpy 的 .pyc 放回它旁邊
    for i in src.infolist():
        data = src.read(i)
        out.writestr("app/" + i.filename, data)
        if i.filename.endswith(".py"):
            out.writestr(cached("app/" + i.filename), pyc(data, "/app/" + i.filename))
    for f in pathlib.Path(sysconfig.get_paths()["purelib"], "numpy").rglob("*.py"):
        if "tests" not in f.parts:
            out.writestr(cached(str(f)).lstrip("/"), pyc(f.read_bytes(), str(f)))
home = next(p for p in __import__("sys").path if p.endswith(".zip"))
with zipfile.ZipFile("/std.zip") as src, pack("/stdout.zip") as out:  # zip 裡沒有 __pycache__，.pyc 直接取代 .py
    for i in src.infolist():
        data = src.read(i)
        if i.filename.endswith(".py"):
            out.writestr(i.filename + "c", pyc(data, f"{home}/{i.filename}"))
        else:
            out.writestr(i, data)
`);
fs.writeFileSync(outApp, py.FS.readFile("/out.zip"));
fs.writeFileSync(outStd, py.FS.readFile("/stdout.zip"));
