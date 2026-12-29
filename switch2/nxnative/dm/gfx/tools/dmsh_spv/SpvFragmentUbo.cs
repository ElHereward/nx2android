// SPDX-License-Identifier: GPL-3.0-or-later
// Ported to C# from Recompia (https://github.com/Dittobyte/Recompia, commit 06614e66), nvn_spirv_frag_ubo.cpp: the words of one vec4 of a uniform block that a fragment shader reads
// become one load. An array element is read word by word, each at its own byte offset b = (element << n) + constant, as data[b >> 4][(b >> 2) & 3] (SpvVertexUbo.cs says what that
// costs). A word that stays alone keeps its scalar load and gets the constant component and the simpler vec4 index. Beyond Known and Origin:
//  - reads become one load only inside one block and when nothing but plain loads uses their chains; a uniform block does not change while the shader runs;
//  - (e << n) + add loses its shifts only when the largest e it can have does not overflow;
//  - an operation that may run at reduced precision proves nothing.
// Two rules are about cost only: reads are not joined for two words that are not neighbours, or when a block this one dominates reads words of that vec4 that are not read here.
using System;
using System.Collections.Generic;
using System.Numerics;
using static Spv;

sealed class SpvFragmentUbo
{
    const int Nowhere = int.MaxValue; const uint GlslUMin = 38, GlslSMin = 39;
    struct Id
    {
        public bool Int32, Float32, Constant, Relaxed, Special, Local;   // a 32-bit integer / float type; a 32-bit integer constant; RelaxedPrecision; volatile, coherent, non-uniform or through a group; an integer local variable only loaded and stored whole
        public uint Type, Value, Vec4, Word;   // a value's type; a constant's value; a uniform block struct { vec4 data[]; }: the types of a vec4 and of its components
        public int Def, Block, Stores, StoreBlock;   // the instruction in the main function that defines the id, and its block; of a local variable: how many stores, and the block of the last one
    }
    sealed class Group { public readonly List<(int Chain, uint Comp, bool Computed)> Reads = new(); public uint Comps; public int FirstLoad = Nowhere; }   // reads of one vec4 in one block, in order

    readonly uint[] _w; List<Inst> _insts; Id[] _ids; Value[] _value; readonly SpvGraph _graph = new();
    readonly Dictionary<uint, (uint Storage, uint Pointee)> _pointers = new(); readonly Dictionary<uint, uint> _uniformPtr = new(); readonly Dictionary<(uint, uint), uint> _constId = new();
    readonly Dictionary<uint, List<int>> _loads = new();   // chain to a word of a block -> its loads; only chains with no use but plain loads in their own block
    uint _glsl; int _firstFn, _mainBeg, _mainEnd;
    readonly SortedDictionary<(int Block, uint Ubo, uint Base, uint Add), Group> _groups = new(); readonly List<(int Chain, uint Comp, bool Computed)> _single = new();
    // the changes: new constants and types, words before or in place of an instruction, and chains that go with their names
    uint _bound; readonly List<uint> _decls = new(); readonly Dictionary<int, List<uint>> _before = new(); readonly Dictionary<int, uint[]> _replace = new(); readonly HashSet<uint> _gone = new();
    SpvFragmentUbo(uint[] w) { _w = w; }

    bool Valid(uint id) => id > 0 && id < _ids.Length;
    bool IsInt(uint id) => _ids[_ids[id].Type].Int32;
    static bool IsChain(Inst i) => (i.Op == OpAccessChain || i.Op == OpInBoundsAccessChain) && i.Len == 7;

    // Types, constants and uniform blocks. False: not a fragment module.
    bool Declarations()
    {
        var w = _w; if (w.Length < 5 || w[3] == 0 || w[3] > MaxBound || (_insts = Decode(w)) == null) return false;
        _ids = new Id[w[3]]; for (int i = 0; i < _ids.Length; ++i) { _ids[i].Def = Nowhere; _ids[i].Block = -1; _ids[i].StoreBlock = -1; }
        var vec4 = new Dictionary<uint, uint>(); var array = new Dictionary<uint, uint>(); var member0 = new Dictionary<uint, uint>();
        var block = new HashSet<uint>(); var offset0 = new HashSet<uint>(); var stride16 = new HashSet<uint>(); uint entry = 0;
        for (; _firstFn < _insts.Count && _insts[_firstFn].Op != OpFunction; ++_firstFn)
        {
            int at = _insts[_firstFn].At, len = _insts[_firstFn].Len; uint op = _insts[_firstFn].Op;
            if (op == OpEntryPoint && len >= 4 && w[at + 1] == ModelFragment) entry = w[at + 2];
            if (len < 2 || !Valid(w[at + 1])) continue;
            uint x = w[at + 1];
            if (op == OpExtInstImport && len >= 5 && w[at + 2] == 0x4c534c47 && w[at + 3] == 0x6474732e && w[at + 4] == 0x3035342e) _glsl = x;   // "GLSL.std.450"
            else if (op == OpGroupDecorate) { for (int k = 2; k < len; ++k) if (Valid(w[at + k])) _ids[w[at + k]].Special = true; }
            else if (op == OpDecorate && len >= 3)
            {
                uint d = w[at + 2];
                if (d == DecorationRelaxedPrecision) _ids[x].Relaxed = true;
                else if (d == DecorationBlock) block.Add(x);
                else if (d == DecorationVolatile || d == DecorationCoherent || d == DecorationNonUniform) _ids[x].Special = true;
                else if (d == DecorationArrayStride && len >= 4 && w[at + 3] == 16) stride16.Add(x);
            }
            else if (op == OpMemberDecorate && len >= 5 && w[at + 2] == 0 && w[at + 3] == DecorationOffset && w[at + 4] == 0) offset0.Add(x);
            else if (op == OpTypeInt && len == 4 && w[at + 2] == 32) _ids[x].Int32 = true;
            else if (op == OpTypeFloat && len >= 3 && w[at + 2] == 32) _ids[x].Float32 = true;
            else if (op == OpTypeVector && len == 4 && w[at + 3] == 4) vec4[x] = w[at + 2];
            else if (op == OpTypeArray && len == 4) array[x] = w[at + 2];
            else if (op == OpTypeStruct && len >= 3) member0[x] = w[at + 2];
            else if (op == OpTypePointer && len == 4) { _pointers[x] = (w[at + 2], w[at + 3]); if (w[at + 2] == StorageUniform) _uniformPtr[w[at + 3]] = x; }
            else if (op == OpConstant && len == 4 && Valid(w[at + 2]) && _ids[x].Int32)
            { ref Id c = ref _ids[w[at + 2]]; c.Constant = true; c.Type = x; c.Value = w[at + 3]; _constId[(x, w[at + 3])] = w[at + 2]; }
            else if (op == OpVariable && len >= 4 && Valid(w[at + 2]) && w[at + 3] == StorageUniform && !_ids[w[at + 2]].Special)
            {
                uint type = _pointers.GetValueOrDefault(x).Pointee, data = member0.GetValueOrDefault(type), element = array.GetValueOrDefault(data), word = vec4.GetValueOrDefault(element);
                if (block.Contains(type) && offset0.Contains(type) && stride16.Contains(data) && Valid(word) && (_ids[word].Int32 || _ids[word].Float32)) { _ids[w[at + 2]].Vec4 = element; _ids[w[at + 2]].Word = word; }
            }
        }
        for (int i = _firstFn; entry != 0 && i < _insts.Count && _mainEnd == 0; ++i)
        {
            if (_insts[i].Op == OpFunction && _insts[i].Len == 5 && w[_insts[i].At + 2] == entry) _mainBeg = i;
            else if (_insts[i].Op == OpFunctionEnd && _mainBeg != 0) _mainEnd = i;
        }
        return _mainEnd != 0;
    }

    // The main function: its blocks, where each value is defined, and how the local variables and the chains are used. False: malformed.
    bool Body()
    {
        var w = _w;
        for (int i = _mainBeg; i < _mainEnd; ++i)   // from here on every id of the function is a safe index
        {
            int at = _insts[i].At, len = _insts[i].Len; uint op = _insts[i].Op;
            if (HasResult(op) && (len < 3 || !Valid(w[at + 1]) || !Valid(w[at + 2]))) return false;
            for (int k = 1; k < len; ++k) if (IsId(op, len, k) && w[at + k] >= _ids.Length) return false;
        }
        if (!_graph.Build(w, _insts, _mainBeg, _mainEnd, false)) return false;
        for (int b = 0; b < _graph.Blocks.Count; ++b) for (int i = _graph.Blocks[b].Beg + 1; i < _graph.Blocks[b].End; ++i)
        {
            int at = _insts[i].At; uint op = _insts[i].Op;
            if (op == OpVariable)
            {
                bool p = _pointers.TryGetValue(w[at + 1], out var pt); ref Id v = ref _ids[w[at + 2]];
                v.Local = _insts[i].Len == 4 && w[at + 3] == StorageFunction && !v.Special && p && pt.Storage == StorageFunction && Valid(pt.Pointee) && _ids[pt.Pointee].Int32;
            }
            else if (HasResult(op))
            {
                ref Id v = ref _ids[w[at + 2]]; v.Type = w[at + 1]; v.Def = i; v.Block = b;
                if (IsChain(_insts[i]) && _ids[w[at + 3]].Vec4 != 0 && !v.Special) _loads.TryAdd(w[at + 2], new());
            }
        }
        for (int b = 0; b < _graph.Blocks.Count; ++b) for (int i = _graph.Blocks[b].Beg + 1; i < _graph.Blocks[b].End; ++i)
        {
            int at = _insts[i].At, len = _insts[i].Len; uint op = _insts[i].Op; if (op == OpVariable) continue;
            bool plainLoad = op == OpLoad && len == 4;
            for (int k = 1; k < len; ++k)
            {
                if (!IsId(op, len, k)) continue;
                uint x = w[at + k]; ref Id id = ref _ids[x];
                if (id.Local && op == OpStore && len == 3 && k == 1) { ++id.Stores; id.StoreBlock = b; }
                else if (!plainLoad) id.Local = false;
                if (!_loads.TryGetValue(x, out var chain) || (id.Def == i && k == 2)) continue;
                if (plainLoad && id.Block == b && w[at + 1] == _ids[w[_insts[id.Def].At + 3]].Word) chain.Add(i); else _loads.Remove(x);
            }
        }
        return true;
    }

    // Value id can be used in block b right before instruction at.
    bool Available(uint id, int b, int at) => _graph.Dominates(_ids[id].Block, b) && (_ids[id].Block != b || _ids[id].Def < at);

    // The main function's reachable instructions, definitions before uses, with _value[id] kept up to date through integer copies and local variables. A load gets what was stored last
    // in its own block, or by the variable's only store when that store's block dominates it.
    void FollowValues()
    {
        var w = _w; var here = new Dictionary<uint, Value>(); var only = new Dictionary<uint, Value>();
        foreach (int b in _graph.Order)
        {
            here.Clear();
            for (int i = _graph.Blocks[b].Beg + 1; i < _graph.Blocks[b].End; ++i)
            {
                int at = _insts[i].At, len = _insts[i].Len; uint op = _insts[i].Op;
                if (op == OpFunctionCall) here.Clear();
                else if (op == OpStore && len == 3 && _ids[w[at + 1]].Local) { here[w[at + 1]] = _value[w[at + 2]]; if (_ids[w[at + 1]].Stores == 1) only[w[at + 1]] = _value[w[at + 2]]; }
                else if (op == OpLoad && len >= 4 && _ids[w[at + 3]].Local)
                {
                    var v = _ids[w[at + 3]];
                    if (here.TryGetValue(w[at + 3], out var h)) _value[w[at + 2]] = h;
                    else if (v.Stores == 1 && v.StoreBlock != b && _graph.Dominates(v.StoreBlock, b)) _value[w[at + 2]] = only.GetValueOrDefault(w[at + 3]);
                }
                else if ((op == OpBitcast || op == OpCopyObject) && len == 4 && IsInt(w[at + 2]) && IsInt(w[at + 3])) _value[w[at + 2]] = _value[w[at + 3]];
                else if (IsChain(_insts[i])) Match(b, i);
                else Evaluate(i);
            }
        }
    }

    void Evaluate(int i)
    {
        var w = _w; int at = _insts[i].At, len = _insts[i].Len; uint op = _insts[i].Op;
        if (!HasResult(op) || !IsInt(w[at + 2]) || _ids[w[at + 2]].Relaxed) return;
        ref Value r = ref _value[w[at + 2]];
        if (op == OpExtInst && len == 7 && w[at + 3] == _glsl && (w[at + 4] == GlslUMin || w[at + 4] == GlslSMin))
        {
            bool second = _ids[w[at + 6]].Constant; if (!second && !_ids[w[at + 5]].Constant) return;
            uint k = _ids[second ? w[at + 6] : w[at + 5]].Value, max = ~_value[second ? w[at + 5] : w[at + 6]].Bits.Zero;
            if (w[at + 4] == GlslSMin && ((k | max) >> 31) != 0) return;   // a signed minimum is an unsigned one only without negative operands
            uint limit = Math.Min(max, k); r.Bits.Zero = limit != 0 ? ~(~0u >> BitOperations.LeadingZeroCount(limit)) : ~0u; return;
        }
        if (len != 5) return;
        Value a = _value[w[at + 3]], b = _value[w[at + 4]]; bool byConst = _ids[w[at + 4]].Constant; uint c = _ids[w[at + 4]].Value;
        if (op == OpBitwiseAnd) r.Bits = new Known(a.Bits.Zero | b.Bits.Zero, a.Bits.One & b.Bits.One);
        else if (op == OpBitwiseOr) r.Bits = new Known(a.Bits.Zero & b.Bits.Zero, a.Bits.One | b.Bits.One);
        else if (op == OpBitwiseXor) r.Bits = new Known((a.Bits.Zero & b.Bits.Zero) | (a.Bits.One & b.Bits.One), (a.Bits.Zero & b.Bits.One) | (a.Bits.One & b.Bits.Zero));
        else if (op == OpShiftLeftLogical && byConst && c < 32)
        {
            r.Bits = new Known((a.Bits.Zero << (int)c) | ((1u << (int)c) - 1), a.Bits.One << (int)c);
            if (c >= 4) r.From = new Origin(w[at + 2], 0, 0);
        }
        else if (op == OpShiftRightLogical && byConst && c < 32)
        {
            r.Bits = new Known((a.Bits.Zero >> (int)c) | ~(~0u >> (int)c), a.Bits.One >> (int)c);
            if (a.From.Base != 0 && (c == 2 || c == 4) && a.From.Shift + (int)c <= 4) r.From = new Origin(a.From.Base, a.From.Add, a.From.Shift + (int)c);
        }
        else if (op == OpIAdd && (byConst || _ids[w[at + 3]].Constant))
        {
            uint x = byConst ? w[at + 3] : w[at + 4], add = byConst ? c : _ids[w[at + 3]].Value; var v = byConst ? a : b;
            r.Bits = AddConstant(v.Bits, add); if ((add & 3) != 0) return;
            if (v.From.Base != 0 && v.From.Shift == 0) r.From = new Origin(v.From.Base, v.From.Add + add, 0);
            else if ((v.Bits.Zero & 15) == 15 && IsInt(x) && _ids[x].Block >= 0) r.From = new Origin(x, add, 0);
        }
    }

    void Match(int block, int i)
    {
        var w = _w; int at = _insts[i].At; var ubo = _ids[w[at + 3]];
        if (ubo.Vec4 == 0 || !_pointers.TryGetValue(w[at + 1], out var p) || p != (StorageUniform, ubo.Word)) return;
        if (!_ids[w[at + 4]].Constant || _ids[w[at + 4]].Value != 0 || !IsInt(w[at + 6])) return;
        var comp = _value[w[at + 6]].Bits; if ((comp.Zero | comp.One) != ~0u || comp.One > 3) return;
        var read = (i, comp.One, !_ids[w[at + 6]].Constant); var vec4 = _value[w[at + 5]].From;
        if (vec4.Base != 0 && vec4.Shift == 4 && _graph.Dominates(_ids[vec4.Base].Block, block) && _loads.TryGetValue(w[at + 2], out var loads) && loads.Count > 0)
        {
            var key = (block, w[at + 3], vec4.Base, vec4.Add & ~15u); if (!_groups.TryGetValue(key, out var g)) _groups[key] = g = new();
            g.Reads.Add(read); g.Comps |= 1u << (int)comp.One; g.FirstLoad = Math.Min(g.FirstLoad, loads[0]);
        }
        else if (read.Item3) _single.Add(read);
    }

    bool Joins((int Block, uint Ubo, uint Base, uint Add) key, Group group)
    {
        uint comps = group.Comps; int count = BitOperations.PopCount(comps);
        if (count < 2 || (count == 2 && (comps & (comps >> 1)) == 0) || !Available(key.Base, key.Block, group.FirstLoad)) return false;
        foreach (var (o, g) in _groups)
            if (o.Ubo == key.Ubo && o.Base == key.Base && o.Add == key.Add && o.Block != key.Block && (g.Comps & ~comps) != 0 && _graph.Dominates(key.Block, o.Block)) return false;
        return true;
    }

    uint Constant(uint type, uint value)
    {
        if (_constId.TryGetValue((type, value), out uint id)) return id;
        _constId[(type, value)] = id = _bound++; _decls.AddRange([Head(OpConstant, 4), type, id, value]); return id;
    }
    List<uint> Before(int at) { if (!_before.TryGetValue(at, out var l)) _before[at] = l = new(); return l; }

    // (base + add) >> 4 in front of instruction at.
    uint Vec4Index((int Block, uint Ubo, uint Base, uint Add) key, int at)
    {
        uint type = _ids[key.Base].Type;
        uint Emit(uint op, uint x, uint c) { uint by = Constant(type, c), id = _bound++; Before(at).AddRange([Head(op, 5), type, id, x, by]); return id; }
        int d = _insts[_ids[key.Base].Def].At;
        if (_insts[_ids[key.Base].Def].Op == OpShiftLeftLogical && _ids[_w[d + 4]].Constant)   // base = x << n
        {
            uint x = _w[d + 3], n = _ids[_w[d + 4]].Value; ulong max = ~_value[x].Bits.Zero;
            if (n >= 4 && n < 32 && !_ids[x].Relaxed && _ids[x].Type == type && Available(x, key.Block, at) && (max << (int)n) + key.Add < (1ul << 32))
            { uint element = n > 4 ? Emit(OpShiftLeftLogical, x, n - 4) : x; return key.Add != 0 ? Emit(OpIAdd, element, key.Add >> 4) : element; }
        }
        return Emit(OpShiftRightLogical, key.Add != 0 ? Emit(OpIAdd, key.Base, key.Add) : key.Base, 4);
    }

    void Join((int Block, uint Ubo, uint Base, uint Add) key, Group group)
    {
        uint vec4 = _ids[key.Ubo].Vec4;
        if (!_uniformPtr.TryGetValue(vec4, out uint pointer)) { _uniformPtr[vec4] = pointer = _bound++; _decls.AddRange([Head(OpTypePointer, 4), pointer, StorageUniform, vec4]); }
        uint index = Vec4Index(key, group.FirstLoad), chain = _bound++, whole = _bound++; var code = Before(group.FirstLoad);
        code.AddRange([Head(OpAccessChain, 6), pointer, chain, key.Ubo, _w[_insts[group.Reads[0].Chain].At + 4], index]);
        code.AddRange([Head(OpLoad, 4), vec4, whole, chain]);
        foreach (var read in group.Reads)
        {
            uint id = _w[_insts[read.Chain].At + 2]; _gone.Add(id);
            foreach (int load in _loads[id]) _replace[load] = [Head(OpCompositeExtract, 5), _w[_insts[load].At + 1], _w[_insts[load].At + 2], whole, read.Comp];
        }
    }

    // The read stays a scalar load; its component becomes a constant and, where index is not 0, its vec4 index that value.
    void NameComponent((int Chain, uint Comp, bool Computed) read, uint index)
    {
        var w = _w.AsSpan(_insts[read.Chain].At, 7);
        _replace[read.Chain] = [w[0], w[1], w[2], w[3], w[4], index != 0 ? index : w[5], Constant(_ids[w[6]].Type, read.Comp)];
    }

    // The rewritten module, or null when nothing changes.
    public static uint[] Run(uint[] w) => new SpvFragmentUbo(w).Rewrite();

    uint[] Rewrite()
    {
        if (!Declarations() || !Body()) return null;
        _value = new Value[_ids.Length]; for (int id = 1; id < _ids.Length; ++id) if (_ids[id].Constant) _value[id].Bits = new Known(~_ids[id].Value, _ids[id].Value);
        FollowValues(); if (_groups.Count == 0 && _single.Count == 0) return null;
        var w = _w; _bound = w[3];
        foreach (var read in _single) NameComponent(read, 0);
        foreach (var (key, group) in _groups)
        {
            if (Joins(key, group)) { Join(key, group); continue; }
            int first = group.Reads.FindIndex(r => r.Computed); if (first < 0) continue;
            uint index = Available(key.Base, key.Block, group.Reads[first].Chain) ? Vec4Index(key, group.Reads[first].Chain) : 0;
            foreach (var read in group.Reads) if (read.Computed) NameComponent(read, index);
        }
        if (_replace.Count == 0) return null;
        var o = new List<uint>(w.Length + _decls.Count + 64); o.AddRange(w.AsSpan(0, 5)); o[3] = _bound;
        for (int i = 0; i < _insts.Count; ++i)
        {
            int at = _insts[i].At, len = _insts[i].Len; uint op = _insts[i].Op;
            if (i == _firstFn) o.AddRange(_decls);
            if ((op == OpName || op == OpDecorate || op == OpDecorateId || op == OpDecorateString) && len >= 2 && _gone.Contains(w[at + 1])) continue;
            if (IsChain(_insts[i]) && _gone.Contains(w[at + 2])) continue;
            if (_before.TryGetValue(i, out var b)) o.AddRange(b);
            if (_replace.TryGetValue(i, out var r)) o.AddRange(r); else o.AddRange(w.AsSpan(at, len));
        }
        return o.ToArray();
    }
}
