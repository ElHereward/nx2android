// SPDX-License-Identifier: GPL-3.0-or-later
// Ported to C# from Recompia (https://github.com/Dittobyte/Recompia, commit 06614e66), runtime/src/gfx/nvn/nvn_spirv_graph.h and .cpp: opcode names, a module's instruction
// list, which operands are ids, and the block graph of one function with dominators and loop depths. The port writes what the original writes, word for word.
using System;
using System.Collections.Generic;
using System.Numerics;

static class Spv
{
    public const uint Magic = 0x07230203, MaxBound = 1u << 22;
    public const uint OpName = 5, OpMemberName = 6, OpString = 7, OpLine = 8, OpExtension = 10, OpExtInstImport = 11, OpExtInst = 12, OpMemoryModel = 14, OpEntryPoint = 15,
        OpExecutionMode = 16, OpCapability = 17, OpTypeBool = 20, OpTypeInt = 21, OpTypeFloat = 22, OpTypeVector = 23, OpTypeArray = 28, OpTypeStruct = 30, OpTypePointer = 32,
        OpConstant = 43, OpConstantComposite = 44, OpFunction = 54, OpFunctionEnd = 56, OpFunctionCall = 57, OpVariable = 59, OpLoad = 61, OpStore = 62, OpCopyMemory = 63,
        OpAccessChain = 65, OpInBoundsAccessChain = 66, OpArrayLength = 68, OpDecorate = 71, OpMemberDecorate = 72, OpGroupDecorate = 74, OpVectorExtractDynamic = 77,
        OpVectorShuffle = 79, OpCompositeConstruct = 80, OpCompositeExtract = 81, OpCompositeInsert = 82, OpCopyObject = 83, OpSampledImage = 86, OpImageSampleImplicitLod = 87,
        OpImageSampleExplicitLod = 88, OpImageSampleDrefImplicitLod = 89, OpImageSampleDrefExplicitLod = 90, OpImageSampleProjDrefImplicitLod = 93, OpImageSampleProjDrefExplicitLod = 94,
        OpImageFetch = 95, OpImageGather = 96, OpImageDrefGather = 97, OpImageRead = 98, OpImageWrite = 99, OpImage = 100, OpImageQuerySamples = 107, OpConvertFToU = 109, OpBitcast = 124,
        OpIAdd = 128, OpISub = 130, OpShiftRightLogical = 194, OpShiftLeftLogical = 196, OpBitwiseOr = 197, OpBitwiseXor = 198, OpBitwiseAnd = 199, OpFwidthCoarse = 215,
        OpAtomicLoad = 227, OpAtomicExchange = 229, OpAtomicXor = 242, OpPhi = 245, OpLoopMerge = 246, OpSelectionMerge = 247, OpLabel = 248, OpBranch = 249, OpBranchConditional = 250,
        OpSwitch = 251, OpKill = 252, OpImageSparseSampleImplicitLod = 305, OpImageSparseSampleDrefImplicitLod = 307, OpImageSparseSampleDrefExplicitLod = 308,
        OpImageSparseSampleProjDrefImplicitLod = 311, OpImageSparseSampleProjDrefExplicitLod = 312, OpImageSparseFetch = 313, OpImageSparseGather = 314, OpImageSparseDrefGather = 315,
        OpImageSparseTexelsResident = 316, OpNoLine = 317, OpDecorateId = 332, OpGroupNonUniformElect = 333, OpGroupNonUniformIAdd = 349, OpGroupNonUniformLogicalXor = 364,
        OpGroupNonUniformQuadSwap = 366, OpCopyLogical = 400, OpTerminateInvocation = 4416, OpDemoteToHelperInvocation = 5380, OpDecorateString = 5632;
    public const uint DecorationRelaxedPrecision = 0, DecorationBlock = 2, DecorationArrayStride = 6, DecorationVolatile = 21, DecorationCoherent = 23, DecorationOffset = 35,
        DecorationNonUniform = 5300, StorageUniformConstant = 0, StorageUniform = 2, StorageFunction = 7, ModelVertex = 0, ModelFragment = 4;

    public struct Inst { public int At, Len; public uint Op; }   // At: word index

    public static uint Head(uint op, uint len) => (len << 16) | op;   // an instruction's first word

    // The instruction list of a module; null when its words do not add up.
    public static List<Inst> Decode(uint[] w)
    {
        if (w.Length < 5 || w[0] != Magic) return null;
        var l = new List<Inst>(w.Length / 4);
        for (int i = 5; i < w.Length;)
        {
            int len = (int)(w[i] >> 16); if (len == 0 || len > w.Length - i) return null;
            l.Add(new Inst { At = i, Op = w[i] & 0xffff, Len = len }); i += len;
        }
        return l;
    }

    // Operand k (1: the word after the first) of an instruction is an id the instruction reads or defines, not a literal.
    public static bool IsId(uint op, int len, int k)
    {
        if (k < 1 || k >= len) return false;
        switch (op)
        {
            case OpName: case OpMemberName: case OpString: case OpLine: case OpExtension: case OpExtInstImport: case OpMemoryModel: case OpExecutionMode: case OpCapability:
            case OpConstant: case OpConstantComposite: case OpDecorate: case OpMemberDecorate: case OpNoLine: return false;   // never looked into by the rewrites
            case OpLoad: case OpCompositeExtract: return k == 3;
            case OpStore: case OpCopyMemory: case OpLoopMerge: return k <= 2;
            case OpVectorShuffle: case OpCompositeInsert: return k == 3 || k == 4;
            case OpExtInst: return k == 3 || k >= 5;
            case OpSelectionMerge: return k == 1;
            case OpBranchConditional: return k <= 3;
            case OpSwitch: return k <= 2 || (k >= 4 && (k & 1) == 0);
            case OpImageSampleDrefImplicitLod: case OpImageSampleDrefExplicitLod: case OpImageSampleProjDrefImplicitLod: case OpImageSampleProjDrefExplicitLod: case OpImageGather:
            case OpImageDrefGather: case OpImageSparseSampleDrefImplicitLod: case OpImageSparseSampleDrefExplicitLod: case OpImageSparseSampleProjDrefImplicitLod:
            case OpImageSparseSampleProjDrefExplicitLod: case OpImageSparseGather: case OpImageSparseDrefGather: return k != 6;   // the image operand mask
            case OpImageWrite: return k != 4;
        }
        if ((op >= OpImageSampleImplicitLod && op <= OpImageRead) || (op >= OpImageSparseSampleImplicitLod && op <= OpImageSparseFetch)) return k != 5;
        if (op >= OpGroupNonUniformIAdd && op <= OpGroupNonUniformLogicalXor) return k != 4;   // the group operation
        return true;
    }

    // The instruction has a result type (operand 1) and a result (operand 2).
    public static bool HasResult(uint op) => op == OpExtInst || op == OpFunctionCall || op == OpVariable || op == OpLoad || (op >= OpAccessChain && op <= OpArrayLength) ||
        (op >= OpVectorExtractDynamic && op <= OpImageQuerySamples && op != OpImageWrite) || (op >= OpConvertFToU && op <= OpFwidthCoarse) || op == OpAtomicLoad ||
        (op >= OpAtomicExchange && op <= OpAtomicXor) || op == OpPhi || (op >= OpImageSparseSampleImplicitLod && op <= OpImageSparseTexelsResident) ||
        (op >= OpGroupNonUniformElect && op <= OpGroupNonUniformQuadSwap) || op == OpCopyLogical;

    public struct Known { public uint Zero, One; public Known(uint zero, uint one) { Zero = zero; One = one; } }   // bits known to be 0, bits known to be 1

    // x + c: a bit is known where x's bit is and where the smallest and the largest x carry the same into it.
    public static Known AddConstant(Known x, uint c)
    {
        uint lo = x.One + c, hi = ~x.Zero + c, known = (x.Zero | x.One) & ~((lo ^ x.One) ^ (hi ^ ~x.Zero));
        return new Known(known & ~lo, known & lo);
    }

    public struct Origin { public uint Base, Add; public int Shift; public Origin(uint b, uint a, int s) { Base = b; Add = a; Shift = s; } }   // (Base + Add) >> Shift; Base 0: nothing known
    public struct Value { public Known Bits; public Origin From; }
}

// The blocks of one function. Block 0 is its first; everything about dominators holds for reachable blocks only.
sealed class SpvGraph
{
    public sealed class Block { public int Beg, End; public readonly List<int> Succs = new(), Preds = new(); }   // instruction indices: the label, one past the terminator
    public readonly List<Block> Blocks = new();
    public int[] BlockOf;                    // label id -> block, -1: none
    public readonly List<int> Order = new(); // reachable blocks in reverse postorder
    public bool[] Reachable;
    public int[] Idom;                       // immediate dominator, -1: none
    public int[] LoopDepth;                  // filled on request only
    ulong[] _dom; int _words;                // one bit set of _words words per block
    const int MaxBlocks = 8192;              // the dominator search is quadratic in the worst case

    public bool Dominates(int d, int b) => b >= 0 && d >= 0 && Reachable[b] && Reachable[d] && ((_dom[b * _words + d / 64] >> (d & 63)) & 1) != 0;

    public int CommonDominator(List<int> bs)   // the nearest one, -1 when a block is unreachable
    {
        if (bs.Count == 0) return -1;
        foreach (int b in bs) if (b < 0 || !Reachable[b]) return -1;
        int cur = bs[0];
        foreach (int b in bs) while (cur >= 0 && !Dominates(cur, b)) cur = Idom[cur];
        return cur;
    }

    // The function between instructions first (OpFunction) and last (OpFunctionEnd). False for a malformed block or a 64-bit switch.
    public bool Build(uint[] w, List<Spv.Inst> insts, int first, int last, bool loops)
    {
        uint bound = w[3]; bool Valid(uint id) => id > 0 && id < bound;
        var wide = new bool[bound]; var typeOf = new uint[bound];   // wide: 64-bit integer types, a switch on one has two-word literals
        foreach (var i in insts)
        {
            if (i.Op == Spv.OpTypeInt && i.Len == 4 && w[i.At + 2] == 64 && Valid(w[i.At + 1])) wide[w[i.At + 1]] = true;
            else if ((i.Op == Spv.OpConstant || Spv.HasResult(i.Op)) && i.Len >= 3 && Valid(w[i.At + 1]) && Valid(w[i.At + 2])) typeOf[w[i.At + 2]] = w[i.At + 1];
        }
        BlockOf = new int[bound]; Array.Fill(BlockOf, -1);
        for (int i = first + 1; i < last; ++i)
        {
            if (insts[i].Op != Spv.OpLabel || insts[i].Len != 2) continue;
            uint id = w[insts[i].At + 1]; if (!Valid(id) || BlockOf[id] >= 0) return false;
            if (Blocks.Count > 0) Blocks[^1].End = i;
            BlockOf[id] = Blocks.Count; Blocks.Add(new Block { Beg = i, End = last });
        }
        if (Blocks.Count == 0 || Blocks.Count > MaxBlocks) return false;
        for (int b = 0; b < Blocks.Count; ++b)
        {
            if (Blocks[b].End <= Blocks[b].Beg + 1) return false;
            var t = insts[Blocks[b].End - 1]; int at = t.At;
            void Edge(uint label)
            {
                int s = Valid(label) ? BlockOf[label] : -1;
                if (s < 0 || Blocks[b].Succs.Contains(s)) return;
                Blocks[b].Succs.Add(s); Blocks[s].Preds.Add(b);
            }
            if (t.Op == Spv.OpBranch && t.Len == 2) Edge(w[at + 1]);
            else if (t.Op == Spv.OpBranchConditional && t.Len >= 4) { Edge(w[at + 2]); Edge(w[at + 3]); }
            else if (t.Op == Spv.OpSwitch && t.Len >= 3)
            {
                if (Valid(w[at + 1]) && Valid(typeOf[w[at + 1]]) && wide[typeOf[w[at + 1]]]) return false;
                Edge(w[at + 2]); for (int k = 4; k < t.Len; k += 2) Edge(w[at + k]);
            }
        }
        Reachable = new bool[Blocks.Count]; Reachable[0] = true;
        var stack = new List<(int B, int Next)> { (0, 0) };
        while (stack.Count > 0)
        {
            var (b, next) = stack[^1];
            if (next == Blocks[b].Succs.Count) { Order.Add(b); stack.RemoveAt(stack.Count - 1); continue; }
            stack[^1] = (b, next + 1); int s = Blocks[b].Succs[next];
            if (!Reachable[s]) { Reachable[s] = true; stack.Add((s, 0)); }
        }
        Order.Reverse(); FindDominators(); if (loops) FindLoops();
        return true;
    }

    void FindDominators()
    {
        int n = Blocks.Count; _words = (n + 63) / 64;
        _dom = new ulong[n * _words]; Array.Fill(_dom, ~0ul); Array.Clear(_dom, 0, _words); _dom[0] = 1;
        var meet = new ulong[_words];
        for (bool changed = true; changed;)
        {
            changed = false;
            foreach (int b in Order)
            {
                if (b == 0) continue;
                Array.Fill(meet, ~0ul);
                foreach (int p in Blocks[b].Preds) if (Reachable[p]) for (int k = 0; k < _words; ++k) meet[k] &= _dom[p * _words + k];
                meet[b / 64] |= 1ul << (b & 63);
                var own = _dom.AsSpan(b * _words, _words);
                if (!meet.AsSpan().SequenceEqual(own)) { meet.CopyTo(own); changed = true; }
            }
        }
        var count = new int[n];   // of a block's dominators the nearest one has the most dominators of its own
        foreach (int b in Order) for (int k = 0; k < _words; ++k) count[b] += BitOperations.PopCount(_dom[b * _words + k]);
        Idom = new int[n]; Array.Fill(Idom, -1);
        foreach (int b in Order) foreach (int d in Order) if (d != b && Dominates(d, b) && (Idom[b] < 0 || count[d] > count[Idom[b]])) Idom[b] = d;
    }

    void FindLoops()
    {
        LoopDepth = new int[Blocks.Count]; var back = new SortedDictionary<int, List<int>>();   // loop header -> blocks that branch back to it
        foreach (int b in Order) foreach (int s in Blocks[b].Succs) if (Dominates(s, b)) { if (!back.TryGetValue(s, out var l)) back[s] = l = new(); l.Add(b); }
        foreach (var (header, tails) in back)
        {
            var inside = new bool[Blocks.Count]; var work = new Stack<int>();
            void Add(int b) { if (Reachable[b] && !inside[b]) { inside[b] = true; work.Push(b); } }
            inside[header] = true; foreach (int t in tails) Add(t);
            while (work.Count > 0) foreach (int p in Blocks[work.Pop()].Preds) Add(p);
            for (int b = 0; b < Blocks.Count; ++b) if (inside[b]) ++LoopDepth[b];
        }
    }
}
