#!/usr/bin/env python3
# SPIR-V rewrites after the translation, for Adreno's compiler (dm/gfx/tools/dmsh_spv, from Recompia): the words of one vec4 of a constant buffer are read with one load and a constant
# component instead of one load and a run-time selection each, and a texture read moves to the path that uses it. The picture and the bindings stay the same, so a shader's reflection
# holds. Measured on an AYN Odin 2 Mini (Adreno 740) outdoors in Pokémon Pokopia: 12.9 -> 12.0 ms of GPU time a frame. shader_vk.py runs it on every bundle (--rewrite); a profile turns
# it off with `android_spv_rewrite 0`.
#   spv_rewrite.py <bundle> <out> --tool <dmsh_spv.dll> [--dotnet dotnet]    the same for a bundle that is already there, without translating again
import argparse, os, struct, subprocess, sys

STAGES = (0, 1)              # vertex and fragment: the only stages it knows
BATCH = 128 * 2 ** 20        # bytes of SPIR-V for one run of the tool (it holds a run in memory, twice)
HEAD = struct.Struct('<II')  # words, stage


def rewrite(entries, tool, dotnet='dotnet'):
    """entries [(key, stage, spv, refl)] -> (the same list with the rewritten SPIR-V in place, how many changed)"""
    out, todo, changed = list(entries), [i for i, e in enumerate(entries) if e[1] in STAGES], 0
    while todo:
        run, size = [], 0
        while todo and (not run or size + len(entries[todo[0]][2]) <= BATCH): run.append(todo.pop(0)); size += len(entries[run[-1]][2])
        p = subprocess.run([str(dotnet), str(tool)], input=b''.join(HEAD.pack(len(entries[i][2]) // 4, entries[i][1]) + entries[i][2] for i in run), capture_output=True)
        for l in p.stderr.decode('utf-8', 'replace').splitlines(): print(l if l.startswith('[RED] ') else f'dmsh_spv: {l}', flush=True)
        if p.returncode: raise RuntimeError(f'dmsh_spv ended with {p.returncode}')
        at = 0
        for i in run:
            words, stage = HEAD.unpack_from(p.stdout, at); at += HEAD.size; key, st, _, refl = entries[i]
            if stage != st: raise ValueError(f'dmsh_spv answered another shader than {key:016x}')
            if not words: continue
            spv = p.stdout[at:at + 4 * words]; at += 4 * words
            if len(spv) != 4 * words: raise ValueError(f'dmsh_spv: the answer ends inside shader {key:016x}')
            out[i] = (key, st, spv, refl); changed += 1
        if at != len(p.stdout): raise ValueError('dmsh_spv: more in the answer than was asked')
    return out, changed


def main():
    import dmsv
    ap = argparse.ArgumentParser(); ap.add_argument('bundle'); ap.add_argument('out'); ap.add_argument('--tool', required=True); ap.add_argument('--dotnet', default=os.environ.get('DOTNET', 'dotnet'))
    a = ap.parse_args()
    with dmsv.Bundle(a.bundle) as b: entries = [(e[0], e[1], bytes(b.spv(e)), bytes(b.refl(e))) for e in b.entries]
    entries, changed = rewrite(entries, a.tool, a.dotnet); dmsv.write(a.out, entries)
    print(f'{a.out}: {changed:,} of {len(entries):,} shaders rewritten')
    return 0


if __name__ == '__main__': sys.exit(main())
