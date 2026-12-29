// SPDX-License-Identifier: GPL-3.0-or-later
// Ported to C# from Recompia (https://github.com/Dittobyte/Recompia, commit 06614e66), nvn_spirv_frag_fetch.cpp: texture reads of a fragment shader move to the path that uses them.
//
// The translator reads a texture where the original shader did and keeps the result in local variables, often long before a branch that may not need it. The read moves together with
// what hangs on it in its block: the shuffles, extracts and bitcasts of its result, the stores to local variables, reloads of those variables, and the arithmetic that only computes
// its coordinates. The new place is the start of the nearest block that dominates every use. In a loop, a value only the next round needs moves to the loop's continue block (a "latch"
// move), which a last round that leaves early never reaches.
//
// Proven before a read moves, otherwise it stays:
//  - the variables are local, only loaded and stored whole, and not Volatile, Coherent or NonUniform;
//  - no value that moves is used by anything that stays, and every load that can see a moved store comes after the new place;
//  - the old block dominates the new one, and the new one cannot run twice for one run of the old one: it sees the values of the latest run;
//  - no variable that the moved code reads is written between the two places;
//  - a read with implicit derivatives moves only between blocks outside loops that always run together, in a module that never ends or demotes an invocation and has no switch.
// Moving has to pay as well: what stays live up to the new place must not be wider than what no longer has to be.
using System;
using System.Collections.Generic;
using System.Linq;
using static Spv;

sealed class SpvFetchSink
{
    struct Site { public int Block, Inst; public Site(int b, int i) { Block = b; Inst = i; } }
    sealed class Move   // what one texture read takes along
    {
        public int From = -1, To = -1, Read; public bool Latch;
        public SortedSet<int> Insts = new();
        public HashSet<uint> Values = new(), Shared = new(), LiveOutputs = new(), Kept = new();   // results of Insts; the outputs that other blocks store as well; the outputs used outside Insts; values computed by what stays
        public SortedSet<uint> Outputs = new();              // variables stored by Insts
        public SortedDictionary<uint, int> Inputs = new();   // variables loaded by Insts -> the first load
        public bool[] Between;                               // by block: on a way from From to To
    }
    sealed class Users { public readonly SortedSet<int> Insts = new(); public readonly HashSet<uint> Values = new(), Shared = new(); public readonly SortedSet<uint> Outputs = new(); public bool Latch; }   // the instructions that hang on one value

    const uint ImageOperandsLod = 2; static readonly List<Site> None = new();
    readonly uint[] _w; List<Inst> _insts; readonly SpvGraph _graph = new(); uint _bound;
    bool _splitsQuads;                          // OpKill and the like, or a switch (cases may fall through), anywhere in the module
    uint[] _components, _pointee; bool[] _isTexture, _isLocal;   // by type id; by variable id; by id: a UniformConstant variable, a variable of the function
    int[] _continueOf, _defBlock, _defInst;     // by block: for a loop's first block its continue block, else -1; by id, -1: not a value of the function
    readonly Dictionary<uint, List<Site>> _stores = new(), _loads = new(), _uses = new();   // of a local variable; of a value
    bool[] _moved, _readByMove;                 // by instruction; by variable: an input of an accepted move, so its stores have to stay
    readonly Dictionary<uint, int> _movedTo = new(); readonly List<Move> _moves = new();   // variable -> the block its store moved to
    SpvFetchSink(uint[] w) { _w = w; }

    static List<Site> Sites(Dictionary<uint, List<Site>> map, uint id) => map.TryGetValue(id, out var l) ? l : None;
    static void Push(Dictionary<uint, List<Site>> map, uint id, Site s) { if (!map.TryGetValue(id, out var l)) map[id] = l = new(); l.Add(s); }
    bool Valid(uint id) => id > 0 && id < _bound;
    uint W(int inst, int k) => _w[_insts[inst].At + k];
    bool IsLocalStore(int i) => _insts[i].Op == OpStore && _insts[i].Len == 3 && Valid(W(i, 1)) && _isLocal[W(i, 1)];
    uint Width(uint type) => Valid(type) ? _components[type] : 1;

    bool ReadModule()
    {
        var w = _w; if (w.Length < 5 || w[3] == 0 || w[3] > MaxBound || (_insts = Decode(w)) == null) return false;
        _bound = w[3]; _components = new uint[_bound]; Array.Fill(_components, 1u); _pointee = new uint[_bound]; _isTexture = new bool[_bound]; _isLocal = new bool[_bound];
        var special = new bool[_bound]; var localPointer = new bool[_bound]; var pointerTo = new uint[_bound]; uint entry = 0; int first = 0, last = 0;
        for (int i = 0; i < _insts.Count; ++i)
        {
            int at = _insts[i].At, len = _insts[i].Len; uint op = _insts[i].Op;
            if (op == OpGroupDecorate) return false;
            if (op == OpKill || op == OpTerminateInvocation || op == OpDemoteToHelperInvocation || op == OpSwitch) _splitsQuads = true;
            else if (op == OpEntryPoint && len >= 4 && w[at + 1] == ModelFragment) entry = w[at + 2];
            else if (op == OpDecorate && len >= 3 && Valid(w[at + 1])) { if (w[at + 2] == DecorationVolatile || w[at + 2] == DecorationCoherent || w[at + 2] == DecorationNonUniform) special[w[at + 1]] = true; }
            else if (op == OpTypeVector && len == 4 && Valid(w[at + 1])) _components[w[at + 1]] = w[at + 3];
            else if (op == OpTypePointer && len == 4 && Valid(w[at + 1]) && Valid(w[at + 3])) { pointerTo[w[at + 1]] = w[at + 3]; localPointer[w[at + 1]] = w[at + 2] == StorageFunction; }
            else if (op == OpVariable && len >= 4 && Valid(w[at + 1]) && Valid(w[at + 2]) && !special[w[at + 2]])
            {
                if (w[at + 3] == StorageUniformConstant) _isTexture[w[at + 2]] = true;
                if (len == 4 && w[at + 3] == StorageFunction && localPointer[w[at + 1]] && first != 0 && last == 0) { _isLocal[w[at + 2]] = true; _pointee[w[at + 2]] = pointerTo[w[at + 1]]; }
            }
            else if (op == OpFunction && len == 5 && w[at + 2] == entry) first = i;
            else if (op == OpFunctionEnd && first != 0 && last == 0) last = i;
        }
        return entry != 0 && last != 0 && _graph.Build(w, _insts, first, last, true);
    }

    // A loop's first block is its header, or the block after a header that holds nothing.
    void FindContinueBlocks()
    {
        var bs = _graph.Blocks; _continueOf = new int[bs.Count]; Array.Fill(_continueOf, -1);
        for (int b = 0; b < bs.Count; ++b) for (int i = bs[b].Beg + 1; i < bs[b].End; ++i) if (_insts[i].Op == OpLoopMerge && _insts[i].Len >= 4 && Valid(W(i, 2))) _continueOf[b] = _graph.BlockOf[W(i, 2)];
        for (int b = 0; b < bs.Count; ++b)
        {
            if (_continueOf[b] >= 0 || bs[b].Preds.Count != 1) continue;
            int header = bs[b].Preds[0]; var h = bs[header];
            if (h.End - h.Beg == 3 && _insts[h.Beg + 1].Op == OpLoopMerge && _insts[h.Beg + 2].Op == OpBranch) _continueOf[b] = _continueOf[header];
        }
    }

    void FindUses()
    {
        _defBlock = new int[_bound]; Array.Fill(_defBlock, -1); _defInst = new int[_bound]; Array.Fill(_defInst, _insts.Count); var bs = _graph.Blocks; var w = _w;
        for (int b = 0; b < bs.Count; ++b) for (int i = bs[b].Beg + 1; i < bs[b].End; ++i)
            if (_insts[i].Op != OpVariable && HasResult(_insts[i].Op) && _insts[i].Len >= 3 && Valid(W(i, 2))) { _defBlock[W(i, 2)] = b; _defInst[W(i, 2)] = i; }
        void Use(uint id, Site s) { if (Valid(id) && _defBlock[id] >= 0) Push(_uses, id, s); }
        for (int b = 0; b < bs.Count; ++b) for (int i = bs[b].Beg + 1; i < bs[b].End; ++i)
        {
            int at = _insts[i].At, len = _insts[i].Len; uint op = _insts[i].Op; if (op == OpVariable) continue; var s = new Site(b, i);
            if (IsLocalStore(i)) { Push(_stores, w[at + 1], s); Use(w[at + 2], s); }
            else if (op == OpLoad && len == 4 && Valid(w[at + 3]) && _isLocal[w[at + 3]]) Push(_loads, w[at + 3], s);
            else for (int k = HasResult(op) ? 3 : 1; k < len; ++k)
            {
                if (!IsId(op, len, k)) continue;
                if (Valid(w[at + k]) && _isLocal[w[at + k]]) _isLocal[w[at + k]] = false;   // its address goes elsewhere: not followed any more
                else Use(w[at + k], s);
            }
        }
    }

    // Every way from one block to the function's end goes through the other one.
    bool AlwaysReaches(int from, int to)
    {
        var seen = new bool[_graph.Blocks.Count]; var work = new Stack<int>(); work.Push(from); seen[from] = true;
        while (work.Count > 0)
        {
            int b = work.Pop(); if (b == to) continue;
            if (_graph.Blocks[b].Succs.Count == 0) return false;
            foreach (int s in _graph.Blocks[b].Succs) if (!seen[s]) { seen[s] = true; work.Push(s); }
        }
        return true;
    }

    // A fetch or sample with no image operands but a level of detail.
    bool IsMovableRead(int b, int i)
    {
        uint op = _insts[i].Op; int len = _insts[i].Len; bool isImplicit = op == OpImageSampleImplicitLod;
        if (op != OpImageFetch && op != OpImageSampleExplicitLod && !(isImplicit && !_splitsQuads && _graph.LoopDepth[b] == 0)) return false;
        return Valid(W(i, 2)) && (len == 5 || (len == 6 && W(i, 5) == 0) || (len == 7 && !isImplicit && W(i, 5) == ImageOperandsLod));
    }

    // The variable has other stores, but this one comes before them and before every load.
    bool IsSharedOutput(uint v, int b, int store)
    {
        bool After(Site s) => s.Block != b && _graph.Dominates(b, s.Block);
        return Sites(_stores, v).TrueForAll(s => s.Inst == store || After(s)) && Sites(_loads, v).TrueForAll(After);
    }

    // The store is for the next round of a loop: every load is earlier in the same block, every other store before the loop.
    bool IsLatchOutput(uint v, int b, int store)
    {
        if (_continueOf[b] < 0 || _graph.LoopDepth[b] != 1) return false;
        var ld = Sites(_loads, v);
        return ld.Count > 0 && ld.TrueForAll(s => s.Block == b && s.Inst < store) && Sites(_stores, v).TrueForAll(s => s.Inst == store || (s.Block != b && !_graph.Dominates(b, s.Block)));
    }

    // Everything that hangs on a value, down to the stores. False when some of it cannot move. reload: the value is a variable loaded again.
    bool Follow(uint value, int b, bool reload, Users found)
    {
        var work = new Stack<uint>(); work.Push(value); found.Values.Add(value);
        while (work.Count > 0)
        {
            var users = Sites(_uses, work.Pop()); if (users.Count == 0) return false;
            foreach (var s in users)
            {
                if (s.Block != b || _moved[s.Inst]) return false;
                uint op = _insts[s.Inst].Op;
                if (IsLocalStore(s.Inst) && !_readByMove[W(s.Inst, 1)])
                {
                    uint v = W(s.Inst, 1);
                    if (Sites(_stores, v).Count != 1)
                    {
                        if (reload ? !IsSharedOutput(v, b, s.Inst) : !IsLatchOutput(v, b, s.Inst)) return false;
                        if (reload) found.Shared.Add(v); else found.Latch = true;
                    }
                    found.Insts.Add(s.Inst); found.Outputs.Add(v);
                }
                else if ((op == OpVectorShuffle || op == OpCompositeExtract || op == OpBitcast) && _insts[s.Inst].Len >= 4 && Valid(W(s.Inst, 2)))
                { if (!found.Insts.Add(s.Inst)) continue; found.Values.Add(W(s.Inst, 2)); work.Push(W(s.Inst, 2)); }
                else return false;
            }
        }
        return found.Outputs.Count > 0;
    }

    // Loads of a moved variable later in the same block, when all that hangs on them can move too. Those can feed further ones.
    void AddReloads(Move m)
    {
        bool added = true;
        for (int round = 0; round < 3 && added; ++round)
        {
            added = false;
            foreach (uint v in m.Outputs.ToArray())
            {
                if (m.Shared.Contains(v)) continue;
                int store = Sites(_stores, v)[0].Inst;   // the only one
                foreach (var load in Sites(_loads, v))
                {
                    if (load.Block != m.From || load.Inst < store || _moved[load.Inst] || m.Insts.Contains(load.Inst)) continue;
                    var found = new Users(); if (!Follow(W(load.Inst, 2), m.From, true, found)) continue;
                    m.Insts.Add(load.Inst); m.Insts.UnionWith(found.Insts); m.Values.UnionWith(found.Values); m.Shared.UnionWith(found.Shared);
                    foreach (uint o in found.Outputs) added |= m.Outputs.Add(o);
                }
            }
        }
    }

    bool FindDestination(Move m)
    {
        if (m.Latch) { m.To = _continueOf[m.From]; m.LiveOutputs = new(m.Outputs); }
        else
        {
            var blocks = new List<int>();
            void Need(Site s, uint v) { if (!_graph.Reachable[s.Block]) return; blocks.Add(s.Block); m.LiveOutputs.Add(v); }
            foreach (uint v in m.Outputs)
            {
                foreach (var load in Sites(_loads, v)) { if (m.Insts.Contains(load.Inst)) continue; if (load.Block == m.From) return false; Need(load, v); }
                if (!m.Shared.Contains(v)) continue;
                foreach (var store in Sites(_stores, v)) if (!m.Insts.Contains(store.Inst)) Need(store, v);
            }
            m.To = _graph.CommonDominator(blocks);
        }
        if (m.To < 0 || m.To == m.From || !_graph.Dominates(m.From, m.To)) return false;
        var depth = _graph.LoopDepth;
        if (_insts[m.Read].Op == OpImageSampleImplicitLod && (m.Latch || depth[m.To] != 0 || !AlwaysReaches(m.From, m.To))) return false;
        return m.Latch ? depth[m.To] == depth[m.From] : depth[m.To] <= depth[m.From];
    }

    static bool IsAddressMath(uint op) => op is OpCompositeConstruct or OpCompositeExtract or OpVectorShuffle or OpBitcast or OpIAdd or OpISub or OpShiftRightLogical or OpShiftLeftLogical or OpBitwiseAnd;

    // What the moved code reads: computations only it uses move too, other values have to be there at the new place.
    bool AddInputs(Move m)
    {
        var work = new Stack<uint>(); work.Push(W(m.Read, 3)); work.Push(W(m.Read, 4)); if (_insts[m.Read].Len == 7) work.Push(W(m.Read, 6));
        foreach (int i in m.Insts) if (_insts[i].Op == OpVectorShuffle && _insts[i].Len >= 5) for (int k = 3; k <= 4; ++k) if (!m.Values.Contains(W(i, k))) work.Push(W(i, k));
        var seen = new HashSet<uint>();
        while (work.Count > 0)
        {
            uint id = work.Pop(); if (!Valid(id) || !seen.Add(id) || _defBlock[id] < 0) continue;
            int def = _defInst[id], len = _insts[def].Len; uint op = _insts[def].Op;
            if (_defBlock[id] == m.From)
            {
                if (_moved[def]) return false;
                bool load = op == OpLoad && len == 4 && Valid(W(def, 3)) && (_isTexture[W(def, 3)] || _isLocal[W(def, 3)]);
                if ((load || (op == OpImage && len == 4) || IsAddressMath(op)) && Sites(_uses, id).TrueForAll(s => m.Insts.Contains(s.Inst)))
                {
                    m.Insts.Add(def); m.Values.Add(id);
                    if (load && _isLocal[W(def, 3)]) m.Inputs[W(def, 3)] = m.Inputs.TryGetValue(W(def, 3), out int l) ? Math.Min(l, def) : def;
                    else if (!load) for (int k = 3; k < len; ++k) if (IsId(op, len, k)) work.Push(W(def, k));
                    continue;
                }
            }
            else if (!_graph.Dominates(_defBlock[id], m.To)) return false;
            if (op == OpSampledImage) return false;   // has to be used in the block that makes it
            m.Kept.Add(id);
        }
        foreach (uint id in m.Values) if (!Sites(_uses, id).TrueForAll(s => m.Insts.Contains(s.Inst))) return false;
        return true;
    }

    bool InputsUnchanged(Move m)
    {
        m.Between = new bool[_graph.Blocks.Count]; var work = new Stack<int>(); work.Push(m.To);
        while (work.Count > 0) foreach (int p in _graph.Blocks[work.Pop()].Preds) { if (!_graph.Reachable[p] || p == m.From || m.Between[p]) continue; m.Between[p] = true; work.Push(p); }
        if (m.Between[m.To]) return false;   // could run again without the old block
        foreach (var (v, load) in m.Inputs)
        {
            if (_movedTo.TryGetValue(v, out int to) && !_graph.Dominates(to, m.To)) return false;
            foreach (var s in Sites(_stores, v)) if (m.Between[s.Block] || (s.Block == m.From && s.Inst > load)) return false;
        }
        return true;
    }

    // The variable is live up to the continue block anyway, so reading it there costs no register.
    bool NextRoundNeeds(uint v, Move m)
    {
        bool Dominated(Site s) => s.Block != m.From && _graph.Dominates(m.From, s.Block);
        var st = Sites(_stores, v); var ld = Sites(_loads, v);
        if (st.Count > 0 && st.TrueForAll(s => s.Block != m.From && _graph.Dominates(s.Block, m.From))) return true;
        if (ld.Exists(Dominated)) return true;
        foreach (var load in ld)   // or copied to a variable that is
        {
            if (load.Block != m.From || m.Insts.Contains(load.Inst)) continue;
            foreach (var copy in Sites(_uses, W(load.Inst, 2)))
            {
                if (copy.Block != m.From || !IsLocalStore(copy.Inst)) continue;
                if (Sites(_loads, W(copy.Inst, 1)).Exists(s => (s.Block == m.From && s.Inst < copy.Inst) || Dominated(s))) return true;
            }
        }
        return false;
    }

    // Compares, in vector components, what need not stay live up to the new place with what now has to.
    bool Pays(Move m)
    {
        uint freed = 0, held = 0;
        foreach (uint v in m.LiveOutputs) freed += Width(_pointee[v]);
        freed = Math.Min(freed, 4);   // one read gives no more than that
        foreach (uint v in m.Inputs.Keys) if (!m.Latch || !NextRoundNeeds(v, m)) held += Width(_pointee[v]);
        foreach (uint id in m.Kept) held += Width(W(_defInst[id], 1));
        if (m.Latch) return held < freed;
        if (!AlwaysReaches(m.From, m.To)) return held <= freed;   // some pixels skip the read
        int depth = _graph.LoopDepth[m.From]; bool overLoop = depth > 0;   // nobody skips it: only worth it to keep registers free during a loop
        for (int b = 0; b < _graph.Blocks.Count; ++b) overLoop |= m.Between[b] && _graph.LoopDepth[b] > depth;
        return overLoop && held < freed;
    }

    Move Plan(int b, int read)
    {
        var found = new Users(); if (!Follow(W(read, 2), b, false, found) || (found.Latch && found.Outputs.Count != 1)) return null;
        var m = new Move { From = b, Read = read, Latch = found.Latch, Insts = found.Insts, Values = found.Values, Outputs = found.Outputs }; m.Insts.Add(read);
        if (!m.Latch) AddReloads(m);
        return FindDestination(m) && AddInputs(m) && InputsUnchanged(m) && Pays(m) ? m : null;
    }

    // The rewritten module, or null when nothing changes.
    public static uint[] Run(uint[] w)
    {
        var p = new SpvFetchSink(w); if (!p.ReadModule()) return null;
        p.FindContinueBlocks(); p.FindUses(); p.FindMoves();
        return p._moves.Count == 0 ? null : p.Rewrite();
    }

    void FindMoves()
    {
        _moved = new bool[_insts.Count]; _readByMove = new bool[_bound];
        foreach (int b in _graph.Order) for (int i = _graph.Blocks[b].Beg + 1; i < _graph.Blocks[b].End; ++i)
        {
            if (_moved[i] || !IsMovableRead(b, i)) continue;
            var m = Plan(b, i); if (m == null) continue;
            foreach (int k in m.Insts) _moved[k] = true;
            foreach (uint v in m.Inputs.Keys) _readByMove[v] = true;
            foreach (uint v in m.Outputs) _movedTo[v] = m.To;
            _moves.Add(m);
        }
    }

    uint[] Rewrite()
    {
        var before = new Dictionary<int, List<int>>();   // instruction -> the moved ones that go in front of it, in the order of the moves
        foreach (var m in _moves)
        {
            int at = _graph.Blocks[m.To].Beg + 1; while (at < _graph.Blocks[m.To].End && (_insts[at].Op == OpVariable || _insts[at].Op == OpPhi)) ++at;
            if (!before.TryGetValue(at, out var l)) before[at] = l = new(); l.AddRange(m.Insts);
        }
        var o = new List<uint>(_w.Length); o.AddRange(_w.AsSpan(0, 5)); void Copy(int i) => o.AddRange(_w.AsSpan(_insts[i].At, _insts[i].Len));
        for (int i = 0; i < _insts.Count; ++i) { if (before.TryGetValue(i, out var l)) l.ForEach(Copy); if (!_moved[i]) Copy(i); }
        return o.ToArray();
    }
}
