// SPDX-License-Identifier: GPL-3.0-or-later
// Ported to C# from Recompia (https://github.com/Dittobyte/Recompia, commit 06614e66), nvn_spirv_ubo_vec4.cpp: uniform block reads of a vertex shader whose vec4 index is computed.
//
// The translator declares a constant buffer as struct { vec4 data[]; } and reads a 32-bit word at byte offset b as data[b >> 4][(b >> 2) & 3]. For a table of matrices b is
// (element << 6) + constant: the component is a constant, but the module does not say so, and a mobile compiler that cannot prove it (Mesa's ir3 on Adreno) loads the vec4 and
// selects the component at run time, once for each word. The rewrite names the constant component, and the words of one vec4 read in one block become one vec4 load.
// What is proven, per 32-bit value: bits known to be 0 or 1 (Known), and the value as (base + add) >> shift, where base has its low 4 bits clear and add is a multiple of 4 (Origin).
// Both follow SSA values through a module, and a local variable only inside one block. 32-bit wrap-around does not matter: base gives no carry from the low 4 bits.
using System;
using System.Collections.Generic;
using static Spv;

sealed class SpvVertexUbo
{
    readonly uint[] _w; List<Inst> _insts; int _firstFn;
    readonly Dictionary<uint, uint> _intConst = new();                  // 32-bit integer constant -> value
    readonly Dictionary<(uint, uint), uint> _constId = new();           // (type, value) -> id
    readonly Dictionary<uint, uint> _uniformPtr = new();                // pointee type -> Uniform pointer type
    readonly Dictionary<uint, uint> _typeOf = new();                    // 32-bit integer value -> its type
    readonly Dictionary<uint, (uint Vec4, uint Elem)> _blocks = new();  // uniform block { vec4 data[] } -> (vec4 type, its element type)
    readonly Dictionary<uint, bool> _locals = new();                    // 32-bit integer local variable -> only loaded and stored whole
    readonly Dictionary<uint, int> _chains = new();                     // access chain into one of _blocks -> instruction
    readonly Dictionary<uint, List<int>> _loads = new();                // such a chain -> its loads; no entry: used in another way or place
    SpvVertexUbo(uint[] w) { _w = w; }

    // A vertex module's types, constants and variables. False: another stage, or no uniform block of the translator's form.
    bool Declarations()
    {
        var vec4 = new Dictionary<uint, uint>(); var array = new Dictionary<uint, uint>(); var member0 = new Dictionary<uint, uint>(); var pointee = new Dictionary<uint, uint>();
        var scalar = new HashSet<uint>(); var stride16 = new HashSet<uint>(); var block = new HashSet<uint>(); var offset0 = new HashSet<uint>(); var integer = new HashSet<uint>();
        bool vertex = false; var w = _w;
        for (int i = 0; i < _insts.Count; ++i)
        {
            int at = _insts[i].At, len = _insts[i].Len; uint op = _insts[i].Op;
            if (op == OpFunction) { _firstFn = i; break; }
            if (op == OpEntryPoint && len >= 4) { if (w[at + 1] != ModelVertex) return false; vertex = true; }
            else if (op == OpGroupDecorate) return false;   // a group may decorate a chain this rewrite removes; the translator writes none
            else if (op == OpTypeInt && len == 4 && w[at + 2] == 32) { integer.Add(w[at + 1]); scalar.Add(w[at + 1]); }
            else if (op == OpTypeFloat && len == 3 && w[at + 2] == 32) scalar.Add(w[at + 1]);
            else if (op == OpTypeVector && len == 4 && w[at + 3] == 4 && scalar.Contains(w[at + 2])) vec4[w[at + 1]] = w[at + 2];
            else if (op == OpTypeArray && len == 4) array[w[at + 1]] = w[at + 2];
            else if (op == OpTypeStruct && len >= 3) member0[w[at + 1]] = w[at + 2];
            else if (op == OpDecorate && len == 3 && w[at + 2] == DecorationBlock) block.Add(w[at + 1]);
            else if (op == OpDecorate && len == 4 && w[at + 2] == DecorationArrayStride && w[at + 3] == 16) stride16.Add(w[at + 1]);
            else if (op == OpMemberDecorate && len == 5 && w[at + 2] == 0 && w[at + 3] == DecorationOffset && w[at + 4] == 0) offset0.Add(w[at + 1]);
            else if (op == OpTypePointer && len == 4) { pointee[w[at + 1]] = w[at + 3]; if (w[at + 2] == StorageUniform) _uniformPtr[w[at + 3]] = w[at + 1]; }
            else if (op == OpConstant && len == 4 && integer.Contains(w[at + 1]))
            { _intConst[w[at + 2]] = w[at + 3]; _constId[(w[at + 1], w[at + 3])] = w[at + 2]; _typeOf[w[at + 2]] = w[at + 1]; }
            else if (op == OpVariable && len >= 4 && w[at + 3] == StorageUniform)
            {
                uint st = pointee.GetValueOrDefault(w[at + 1]);
                if (!block.Contains(st) || !offset0.Contains(st) || !member0.TryGetValue(st, out uint arr)) continue;
                if (stride16.Contains(arr) && array.TryGetValue(arr, out uint el) && vec4.TryGetValue(el, out uint word)) _blocks[w[at + 2]] = (el, word);
            }
        }
        if (!vertex || _blocks.Count == 0 || _firstFn == 0) return false;
        for (int i = _firstFn; i < _insts.Count; ++i)
        {
            int at = _insts[i].At, len = _insts[i].Len; uint op = _insts[i].Op;
            if (op == OpVariable && len >= 4 && w[at + 3] == StorageFunction && integer.Contains(pointee.GetValueOrDefault(w[at + 1]))) _locals[w[at + 2]] = true;
            else if ((op == OpAccessChain || op == OpInBoundsAccessChain) && len == 7 && _blocks.ContainsKey(w[at + 3])) _chains[w[at + 2]] = i;
            else if (len >= 4 && integer.Contains(w[at + 1]) && (op == OpLoad || op == OpBitcast || op == OpIAdd || (op >= OpShiftRightLogical && op <= OpBitwiseAnd))) _typeOf[w[at + 2]] = w[at + 1];
        }
        return _chains.Count > 0;
    }

    // Words that hold numbers, not ids, in the instructions every module is full of.
    static bool Literal(uint op, int j) => (op == OpExtInst && j == 4) || (op == OpCompositeExtract && j > 3) || (op == OpVectorShuffle && j > 4);

    // How the local variables and the chains are used. Any other word that equals the id counts as a use this rewrite does not know: at worst a read stays as it is.
    void Uses()
    {
        var blockOf = new Dictionary<uint, uint>(); var other = new HashSet<uint>(); uint label = 0; var w = _w;   // blockOf: chain -> label of its block
        for (int i = 0; i < _firstFn; ++i) if (_insts[i].Op == OpDecorate && _insts[i].Len == 3 && w[_insts[i].At + 2] == DecorationNonUniform) other.Add(w[_insts[i].At + 1]);
        for (int i = _firstFn; i < _insts.Count; ++i)
        {
            int at = _insts[i].At, len = _insts[i].Len; uint op = _insts[i].Op;
            if (op == OpLabel) { label = w[at + 1]; continue; }
            if (op == OpVariable) continue;
            for (int j = 1; j < len; ++j)
            {
                if (Literal(op, j)) continue;
                uint x = w[at + j]; bool plainLoad = op == OpLoad && len == 4 && j == 3;
                if (!plainLoad && !(op == OpStore && len == 3 && j == 1) && _locals.ContainsKey(x)) _locals[x] = false;
                if (!_chains.TryGetValue(x, out int c)) continue;
                if (c == i && j == 2) blockOf[x] = label;
                else if (plainLoad && blockOf.TryGetValue(x, out uint l) && l == label && w[at + 1] == _blocks[w[_insts[c].At + 3]].Elem && !other.Contains(w[at + 2]))
                { if (!_loads.TryGetValue(x, out var ls)) _loads[x] = ls = new(); ls.Add(i); }
                else other.Add(x);
            }
        }
        foreach (uint id in other) _loads.Remove(id);
    }

    // The rewritten module, or null when nothing changes.
    public static uint[] Run(uint[] w) => new SpvVertexUbo(w).Rewrite();

    uint[] Rewrite()
    {
        var w = _w; _insts = Decode(w); if (_insts == null || !Declarations()) return null;
        Uses();
        // the values, in module order (a definition comes before its uses there, OpPhi aside, which proves nothing here)
        var values = new Dictionary<uint, Value>(); var stored = new Dictionary<uint, Value>();   // SSA value; local variable -> the value last stored in this block
        foreach (var (id, c) in _intConst) values[id] = new Value { Bits = new Known(~c, c) };
        Value Val(uint id) => values.GetValueOrDefault(id);
        Origin From(uint id)
        {
            var v = Val(id);
            return v.From.Base != 0 || (v.Bits.Zero & 15) != 15 || !_typeOf.ContainsKey(id) || _intConst.ContainsKey(id) ? v.From : new Origin(id, 0, 0);
        }
        var groups = new SortedDictionary<(uint Label, uint Ubo, uint Base, uint Add), List<(int Chain, uint Comp)>>(); var single = new List<(int Chain, uint Comp)>(); uint label = 0;
        for (int i = _firstFn; i < _insts.Count; ++i)
        {
            int at = _insts[i].At, len = _insts[i].Len; uint op = _insts[i].Op;
            if (op == OpLabel) { label = w[at + 1]; stored.Clear(); continue; }
            if (op == OpStore && len == 3 && _locals.GetValueOrDefault(w[at + 1])) { stored[w[at + 1]] = new Value { Bits = Val(w[at + 2]).Bits, From = From(w[at + 2]) }; continue; }
            if (len == 7 && _chains.TryGetValue(w[at + 2], out int ci) && ci == i)
            {
                uint first = w[at + 4], vec = w[at + 5], comp = w[at + 6];
                if (!_intConst.TryGetValue(first, out uint f) || f != 0 || _intConst.ContainsKey(comp) || !_typeOf.ContainsKey(comp)) continue;
                var k = Val(comp).Bits; if ((k.Zero | k.One) != ~0u || k.One > 3) continue;
                var o = Val(vec).From;
                if (o.Base != 0 && o.Shift == 4 && _loads.ContainsKey(w[at + 2]))
                { var key = (label, w[at + 3], o.Base, o.Add & ~15u); if (!groups.TryGetValue(key, out var g)) groups[key] = g = new(); g.Add((i, k.One)); }
                else single.Add((i, k.One));
                continue;
            }
            if (len < 4 || !_typeOf.TryGetValue(w[at + 2], out uint ty) || ty != w[at + 1]) continue;
            Value r = default;
            if (op == OpLoad && len == 4) { if (stored.TryGetValue(w[at + 3], out var s)) r = s; }
            else if (op == OpBitcast && _typeOf.ContainsKey(w[at + 3])) r = new Value { Bits = Val(w[at + 3]).Bits, From = From(w[at + 3]) };
            else if (len == 5)
            {
                uint a = w[at + 3], b = w[at + 4]; Known ka = Val(a).Bits, kb = Val(b).Bits; bool byConst = _intConst.TryGetValue(b, out uint c);
                if (op == OpBitwiseAnd) r.Bits = new Known(ka.Zero | kb.Zero, ka.One & kb.One);
                else if (op == OpBitwiseOr) r.Bits = new Known(ka.Zero & kb.Zero, ka.One | kb.One);
                else if (op == OpShiftLeftLogical && byConst && c < 32) r.Bits = new Known((ka.Zero << (int)c) | ((1u << (int)c) - 1), ka.One << (int)c);
                else if (op == OpShiftRightLogical && byConst && c < 32)
                {
                    r.Bits = new Known((ka.Zero >> (int)c) | ~(~0u >> (int)c), ka.One >> (int)c);
                    var o = From(a); if (o.Base != 0 && (c == 2 || c == 4) && o.Shift + (int)c <= 4) r.From = new Origin(o.Base, o.Add, o.Shift + (int)c);
                }
                else if (op == OpIAdd && (byConst || _intConst.ContainsKey(a)))
                {
                    uint x = byConst ? a : b, add = byConst ? c : _intConst[a];
                    r.Bits = AddConstant(Val(x).Bits, add);
                    var o = From(x); if (o.Base != 0 && o.Shift == 0 && (add & 3) == 0) r.From = new Origin(o.Base, o.Add + add, 0);
                }
            }
            values[w[at + 2]] = r;
        }
        if (single.Count == 0 && groups.Count == 0) return null;

        uint bound = w[3]; var decls = new List<uint>();
        uint Constant(uint type, uint value)
        {
            if (_constId.TryGetValue((type, value), out uint id)) return id;
            _constId[(type, value)] = id = bound++; decls.AddRange([Head(OpConstant, 4), type, id, value]); return id;
        }
        var component = new Dictionary<int, uint>();             // chain -> constant that replaces its last index
        var before = new Dictionary<int, List<uint>>();          // instruction -> words to put before it
        var extract = new Dictionary<int, (uint Value, uint Comp)>();   // load -> (vec4 value, component)
        var gone = new HashSet<uint>();                          // chains nothing uses any more
        void NameComponent((int Chain, uint Comp) r) => component[r.Chain] = Constant(_typeOf[w[_insts[r.Chain].At + 6]], r.Comp);
        foreach (var r in single) NameComponent(r);
        foreach (var (key, rs) in groups)
        {
            uint comps = 0; int first = _insts.Count;
            foreach (var r in rs) { comps |= 1u << (int)r.Comp; foreach (int l in _loads[w[_insts[r.Chain].At + 2]]) first = Math.Min(first, l); }
            if ((comps & (comps - 1)) == 0) { foreach (var r in rs) NameComponent(r); continue; }   // one component only: a scalar load is the smaller one
            uint type = _typeOf[key.Base], vec4 = _blocks[key.Ubo].Vec4;
            if (!_uniformPtr.TryGetValue(vec4, out uint ptr)) { _uniformPtr[vec4] = ptr = bound++; decls.AddRange([Head(OpTypePointer, 4), ptr, StorageUniform, vec4]); }
            if (!before.TryGetValue(first, out var b)) before[first] = b = new();
            uint bytes = key.Base;
            if (key.Add != 0) { uint c = Constant(type, key.Add); bytes = bound++; b.AddRange([Head(OpIAdd, 5), type, bytes, key.Base, c]); }
            uint four = Constant(type, 4), index = bound++, chain = bound++, value = bound++;
            b.AddRange([Head(OpShiftRightLogical, 5), type, index, bytes, four]);
            b.AddRange([Head(OpAccessChain, 6), ptr, chain, key.Ubo, w[_insts[rs[0].Chain].At + 4], index]);
            b.AddRange([Head(OpLoad, 4), vec4, value, chain]);
            foreach (var r in rs) { uint id = w[_insts[r.Chain].At + 2]; gone.Add(id); foreach (int l in _loads[id]) extract[l] = (value, r.Comp); }
        }

        var o2 = new List<uint>(w.Length + decls.Count + 64); o2.AddRange(w.AsSpan(0, 5)); o2[3] = bound;
        for (int i = 0; i < _insts.Count; ++i)
        {
            int at = _insts[i].At, len = _insts[i].Len; uint op = _insts[i].Op;
            if (i == _firstFn) o2.AddRange(decls);
            if ((op == OpName || op == OpDecorate || op == OpDecorateId || op == OpDecorateString) && len > 1 && gone.Contains(w[at + 1])) continue;
            if ((op == OpAccessChain || op == OpInBoundsAccessChain) && len > 2 && gone.Contains(w[at + 2])) continue;
            if (before.TryGetValue(i, out var b)) o2.AddRange(b);
            if (extract.TryGetValue(i, out var e)) { o2.AddRange([Head(OpCompositeExtract, 5), w[at + 1], w[at + 2], e.Value, e.Comp]); continue; }
            o2.AddRange(w.AsSpan(at, len));
            if (component.TryGetValue(i, out uint cc)) o2[^1] = cc;
        }
        return o2.ToArray();
    }
}
