#!/usr/bin/env bash
# Salt-okunur Python bağımlılık taraması (lead için). Argüman almaz.
#   bash scripts/py-audit.sh
# Hedef Docker Compose çalışma zamanıdır: Dockerfile'daki `FROM python:X.Y-... AS runtime`
# (Linux/CPython) ve `uv sync --no-dev --extra container` paket kümesi. Koşullu
# bağımlılıklar taramayı başlatan makinenin Python'una göre değil, bu hedefe göre
# değerlendirilir. Yalnız tüm hedef ailesinde (her X.Y.z patch, x86_64 ve aarch64) değeri
# belli olan koşul biçimleri desteklenir (X.Y sınırlı python_version/python_full_version,
# sabit platform/implementation alanları); patch eşitliği/ara patch sınırı, mimariye göre
# değişen veya bilinmeyen alan (platform_release, platform_version, extra...) ya da
# desteklenmeyen biçim varsa hedef doğrulanamadı sayılır ve tarama yapılmaz. Geliştirme paketleri (dev extra)
# ayrı bölümde raporlanır; Compose imajında yoktur.
# backend/uv.lock değiştirilmez (`uv export --locked` kilit eskiyse hata verir, yazmaz).
# Ara dosyalar ignored tmp/dep-audit/ altındadır. Açık bulunursa veya hedef
# doğrulanamazsa exit != 0.
set -euo pipefail

[[ $# -eq 0 ]] || { echo "Kullanım: bash scripts/py-audit.sh (argüman yok)" >&2; exit 2; }

PIP_AUDIT_VERSION="2.10.1"
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"
fail() { echo "py-audit: HEDEF DOĞRULANAMADI: $*; tarama yapılmadı, sonuç temiz sayılmaz" >&2; exit 1; }
[[ ! -L tmp && ! -L tmp/dep-audit ]] || fail "symlink tmp dizini desteklenmez"
dir="$root/tmp/dep-audit"
mkdir -p "$dir"

export_set() {  # $1 extra, $2 output
  uv export --directory backend --locked --no-dev --extra "$1" --format requirements-txt \
    --no-emit-project --quiet --output-file "$2"
}
export_set container "$dir/runtime-export.txt"
export_set dev "$dir/dev-export.txt"

# Marker değerlendirmesi pip-audit ortamındaki packaging ile; hedef Dockerfile'dan okunur.
# BEGIN TARGET FILTER
filter_code=$(cat <<'PY'
import re
import sys

from packaging.requirements import Requirement


def target(dockerfile):
    bases = re.findall(r"(?mi)^FROM\s+python:(\d+\.\d+)[-\w.]*\s+AS\s+runtime\s*$", dockerfile)
    if len(bases) != 1:
        raise SystemExit("Dockerfile'da tek 'FROM python:X.Y... AS runtime' bulunamadı")
    return bases[0]


# Conservative marker evaluation: only forms whose value is fixed for every target
# (all X.Y.z patches, x86_64 and aarch64) are supported; anything else is unresolved.
STATIC = {"sys_platform": "linux", "platform_system": "Linux", "os_name": "posix",
          "implementation_name": "cpython", "platform_python_implementation": "CPython"}
MACHINES = ("x86_64", "aarch64")
OPS = {"<": lambda a, b: a < b, "<=": lambda a, b: a <= b, ">": lambda a, b: a > b,
       ">=": lambda a, b: a >= b, "==": lambda a, b: a == b, "!=": lambda a, b: a != b}
TOKEN = re.compile(
    r"""\s*(?:(?P<paren>[()])|(?P<bool>and|or)\b"""
    r"""|(?P<var>[a-z_]+)\s*(?P<op><=|>=|==|!=|<|>)\s*(?P<q>['"])(?P<value>[^'"]*)(?P=q))"""
)


class Unresolved(Exception):
    pass


def atom(var, op, value, version):
    if var in STATIC or var == "platform_machine":
        if op not in ("==", "!="):
            raise Unresolved(f"{var} {op}")
        values = (STATIC[var],) if var in STATIC else MACHINES
        results = {OPS[op](v, value) for v in values}
        if len(results) != 1:
            raise Unresolved(f"{var} mimariye göre değişiyor")
        return results.pop()
    if var in ("python_version", "python_full_version"):
        if not re.fullmatch(r"\d+\.\d+", value):
            raise Unresolved(f"{var} {op} {value!r}: yalnız X.Y sınırı desteklenir")
        target = tuple(map(int, version.split(".")))
        bound = tuple(map(int, value.split(".")))
        if var == "python_full_version":
            # X.Y means X.Y.0: equality, or <=/> at the target minor, depends on the patch.
            if op in ("==", "!=") or (bound == target and op in ("<=", ">")):
                raise Unresolved(f"{var} {op} {value!r} patch sürümüne göre değişiyor")
        return OPS[op](target, bound)
    raise Unresolved(f"{var} hedefte belirlenemiyor")


def evaluate(marker, version):
    tokens, pos = [], 0
    while pos < len(marker.rstrip()):
        match = TOKEN.match(marker, pos)
        if match is None:
            raise Unresolved(f"desteklenmeyen biçim: {marker[pos:]!r}")
        tokens.append(match)
        pos = match.end()
    tokens.append(None)
    index = 0

    def peek():
        tok = tokens[index]
        return tok and (tok["paren"] or tok["bool"])

    def primary():
        nonlocal index
        tok = tokens[index]
        if tok is None or tok["bool"] or tok["paren"] == ")":
            raise Unresolved(f"desteklenmeyen biçim: {marker!r}")
        index += 1
        if tok["paren"] == "(":
            result = either()
            if peek() != ")":
                raise Unresolved(f"desteklenmeyen biçim: {marker!r}")
            index += 1
            return result
        return atom(tok["var"], tok["op"], tok["value"], version)

    def both():  # Every atom is evaluated (no short-circuit), so each must be resolvable.
        nonlocal index
        result = primary()
        while peek() == "and":
            index += 1
            result = primary() & result
        return result

    def either():
        nonlocal index
        result = both()
        while peek() == "or":
            index += 1
            result = both() | result
        return result

    result = either()
    if tokens[index] is not None:
        raise Unresolved(f"desteklenmeyen biçim: {marker!r}")
    return result


def entries(text):
    joined = re.sub(r"\\\n", " ", text)
    for line in joined.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        spec, _, hashes = line.partition(" --hash=")
        yield Requirement(spec.strip()), ("--hash=" + hashes) if hashes else ""


def select(text, version, skip=frozenset()):
    kept, dropped = [], []
    for req, hashes in entries(text):
        name = req.name.lower().replace("_", "-")
        try:
            needed = req.marker is None or evaluate(str(req.marker), version)
        except Unresolved as exc:
            raise SystemExit(f"{name}: koşul hedefte belirlenemiyor ({exc})") from None
        if not needed:
            dropped.append(name)
        elif name not in skip:
            req.marker = None
            kept.append((name, f"{req} {hashes}".strip()))
    return kept, dropped


def main(dockerfile, runtime_in, dev_in, runtime_out, dev_out):
    version = target(open(dockerfile, encoding="utf-8").read())
    runtime, r_drop = select(open(runtime_in, encoding="utf-8").read(), version)
    dev, _ = select(open(dev_in, encoding="utf-8").read(), version, {n for n, _ in runtime})
    if not runtime:
        raise SystemExit("çalışma zamanı paket kümesi boş")
    for path, items in ((runtime_out, runtime), (dev_out, dev)):
        with open(path, "w", encoding="utf-8") as out:
            out.writelines(line + "\n" for _, line in items)
    print(f"Hedef: Docker Compose çalışma zamanı — Linux CPython {version} "
          f"(Dockerfile runtime: python:{version}), x86_64 ve aarch64; "
          "paket kümesi: uv.lock --no-dev --extra container")
    print(f"Çalışma zamanı: {len(runtime)} paket; hedefte gerekmeyen: "
          f"{', '.join(r_drop) or 'yok'}")
    print(f"Geliştirme (dev extra, imajda yok): {len(dev)} ek paket")


main(*sys.argv[1:])
PY
)
# END TARGET FILTER

audit() {
  uvx --from "pip-audit==$PIP_AUDIT_VERSION" "$@"
}
audit python -I -c "$filter_code" Dockerfile "$dir/runtime-export.txt" "$dir/dev-export.txt" \
  "$dir/runtime-target.txt" "$dir/dev-target.txt" || fail "hedef paket kümesi çıkarılamadı"

status=0
echo "== Çalışma zamanı (Compose) taraması"
audit pip-audit --requirement "$dir/runtime-target.txt" --require-hashes --disable-pip \
  --progress-spinner off --format json || status=1
echo
echo "== Geliştirme paketleri taraması (Compose imajında yok)"
if [[ -s "$dir/dev-target.txt" ]]; then
  audit pip-audit --requirement "$dir/dev-target.txt" --require-hashes --disable-pip \
    --progress-spinner off --format json || status=1
else
  echo "ek geliştirme paketi yok"
fi
exit "$status"
