# SPDX-License-Identifier: GPL-3.0-or-later
"""The native build's top-level asm blocks assemble for each Mac target and for Linux x86-64, and macOS arm64 stubs
that make a stack frame say so to the unwinder."""

import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
if not shutil.which("clang") or not shutil.which("llvm-dwarfdump"):
    print("mac stub unwind: no clang / llvm-dwarfdump, skipped")
    sys.exit(0)


def asm_blocks(text):
    out = []
    for m in re.finditer(r"__asm__\s*\(", text):
        i, depth, j = m.end(), 1, m.end()
        while depth:
            c = text[j]
            if c == '"':
                j += 1
                while text[j] != '"':
                    j += 2 if text[j] == "\\" else 1
            elif c == "(":
                depth += 1
            elif c == ")":
                depth -= 1
            j += 1
        lits = re.findall(r'"((?:\\.|[^"\\])*)"', text[i : j - 1])
        out.append(bytes("".join(lits), "utf-8").decode("unicode_escape"))
    return out


def unit_asm(target, d):
    fake = pathlib.Path(d) / ("sys-" + target)
    fake.mkdir()
    for _ in range(100):
        pre = subprocess.run(
            [
                "clang",
                "-E",
                "-P",
                "-w",
                f"--target={target}",
                "-isystem",
                str(fake),
                str(ROOT / "preload" / "wyzcord_native.c"),
            ],
            capture_output=True,
            text=True,
        )
        m = re.search(r"'([^']+)' file not found", pre.stderr)
        if not m:
            break
        (fake / m.group(1)).parent.mkdir(parents=True, exist_ok=True)
        (fake / m.group(1)).touch()
    # not the asm("name") labels on declarations
    top = re.sub(r"\)\s*__asm__\s*\(", ") __label__(", top_level(pre.stdout))
    return "\n".join(asm_blocks(top))


def top_level(text):
    """Everything inside { } blanked."""
    out, depth, j = [], 0, 0
    while j < len(text):
        c = text[j]
        if c in "\"'":
            k = j + 1
            while text[k] != c:
                k += 2 if text[k] == "\\" else 1
            if depth == 0:
                out.append(text[j : k + 1])
            j = k + 1
            continue
        depth += (c == "{") - (c == "}")
        if depth == 0:
            out.append(";" if c == "}" else c)
        j += 1
    return "".join(out)


per_target, framed = {}, {}
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
    for target in ("x86_64-apple-macos13", "arm64-apple-macos13", "arm64e-apple-macos13", "x86_64-linux-gnu"):
        a = unit_asm(target, d)
        s = pathlib.Path(d) / f"{target}.s"
        s.write_text(a + "\n")
        r = subprocess.run(
            ["clang", f"--target={target}", "-c", str(s), "-o", str(s.with_suffix(".o"))],
            capture_output=True,
            text=True,
        )
        assert r.returncode == 0, (target, r.stderr[:3000])
        per_target[target] = len(re.findall(r"^\s*\w+:", a, re.M))
        if "apple" in target and "arm64" in target:
            starts = a.count("stp x29, x30, [sp, #-")
            assert a.count(".cfi_startproc") == a.count(".cfi_endproc") == starts >= 9, target
            o = str(s.with_suffix(".o"))
            dump = subprocess.run(["llvm-dwarfdump", "--eh-frame", o], capture_output=True, text=True).stdout
            dump += subprocess.run(["llvm-objdump", "--unwind-info", o], capture_output=True, text=True).stdout
            entries = len(re.findall(r"\bFDE\b", dump)) + len(re.findall(r"start:\s+0x", dump))
            assert entries >= starts, (target, entries, starts)
            framed[target] = starts
        if target.startswith("arm64e"):
            # arm64e signs our function pointers but not Phoenix's code: a stub that reaches a trampoline with a plain
            # br/blr needs the pointer stored without its signature (RAW), else braaz/blraaz
            c_src = "\n".join(
                f.read_text(encoding="utf-8") for d in ("preload", "plugins") for f in (ROOT / d).rglob("*.[ch]")
            )
            c_src += "\n".join(f.read_text(encoding="utf-8") for f in (ROOT / "macos").glob("*.[ch]"))
            for m in re.finditer(
                r"adrp x16, _(\w+)@PAGE\n(?:(?!adrp|\bbr|\bblr|braaz|blraaz).)*?\b(bl?r) x16\b", a, re.S
            ):
                assert re.search(m.group(1) + r"(\[\w+\])? = (\(\w+\))?RAW\(", c_src), (
                    f"{m.group(1)} is reached with a plain {m.group(2)} on arm64e: store it with RAW()"
                )

print(f"mac stub unwind ok (framed stubs: {framed}; asm labels assembled per target: {per_target})")
