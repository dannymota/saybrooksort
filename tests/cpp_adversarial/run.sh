#!/usr/bin/env bash
# Build and run the adversarial C++ suite for saybrook.hpp.
#   tests/cpp_adversarial/run.sh [quick|full]
# Binaries go to build/cpp_adversarial/. Every correctness test is built with
# ASan+UBSan (+ libc++ debug hardening) at -O0, -O2 and -O3, and once without sanitizers.
set -u
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
SRC="$ROOT/tests/cpp_adversarial"
OUT="$ROOT/build/cpp_adversarial"
MODE="${1:-quick}"
mkdir -p "$OUT"
CXX="${CXX:-clang++}"
SAN=(-fsanitize=address,undefined -fno-sanitize-recover=all -fno-omit-frame-pointer -D_LIBCPP_HARDENING_MODE=_LIBCPP_HARDENING_MODE_DEBUG)
WARN=(-Wall -Wextra -Wno-unused-parameter)
status=0

build() {  # name opt extra...
  local name="$1" opt="$2"; shift 2
  local tag="${opt#-}"; [ "$#" -gt 0 ] && tag="${tag}_san" || true
  "$CXX" -std=c++17 "$opt" -g "${WARN[@]}" "$@" "$SRC/$name.cpp" -o "$OUT/${name}_${tag}" || { echo "BUILD FAILED: $name $opt $*"; status=1; return 1; }
  echo "$OUT/${name}_${tag}"
}

run() {  # binary args...
  local bin="$1"; shift
  echo "--- $(basename "$bin") $*"
  ASAN_OPTIONS=detect_stack_use_after_return=1:strict_init_order=1 "$bin" "$@" || { echo "TEST FAILED: $(basename "$bin") $*"; status=1; }
}

for opt in -O0 -O2 -O3; do
  for t in t_diff t_types t_throw t_inconsistent; do
    b=$(build "$t" "$opt" "${SAN[@]}") || continue
    if [ "$t" = t_diff ] && [ "$opt" = -O0 ] && [ "$MODE" != full ]; then run "$b" quick; else run "$b" "$MODE"; fi
  done
done

# combined random fuzzer (types x modes x params x comparator behaviour)
b=$(build t_fuzz -O2 "${SAN[@]}") && if [ "$MODE" = full ]; then for s in 11 12 13; do run "$b" 20000 "$s"; done; else run "$b" 5000 1; fi

# randomized Python-vs-C++ identity over the Params space
echo "--- xcheck_params.py"
python3 "$SRC/xcheck_params.py" $([ "$MODE" = full ] && echo 1500 || echo 300) | tail -1 || status=1

# large-n correctness (sanitized -O2 up to 5e6, unsanitized -O2 up to 2e7)
b=$(build t_large -O2 "${SAN[@]}") && run "$b" san
b=$(build t_large -O2) && run "$b" "$MODE"

# seed-aware killer input for the fixed default seed (reports the comparison blow-up)
b=$(build t_seedkiller -O2) && run "$b"

# defect probes (expected to report defects until saybrook.hpp is fixed)
b=$(build t_bugprobes -O1 "${SAN[@]}") && for p in intcmp nbmax64k nbmax128k alpha0 k17 k2 k1 rawstring items_n1 indirect_moves inputs_n0; do run "$b" "$p"; done
echo "--- compile probe: trivially copyable, non-default-constructible element"
"$CXX" -std=c++17 -fsyntax-only "$SRC/t_compile_nodefault.cpp" 2>&1 | grep -m3 -E "error" || echo "compiles"

echo "--- compile probe: -fno-exceptions"
"$CXX" -std=c++17 -fno-exceptions -fsyntax-only "$SRC/t_compile_noexcept.cpp" 2>&1 | grep -m1 -E "error" || echo "compiles"

exit $status
