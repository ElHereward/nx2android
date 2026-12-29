// SPDX-License-Identifier: GPL-3.0-or-later
// Ported to C# from Recompia (https://github.com/Dittobyte/Recompia, commit 06614e66), nvn_spirv_unscaled.cpp: texture reads that do not ask for the texture's render scale.
//
// The translator's helpers for texelFetch coordinates and textureSize start with
//     float scale = support_buffer.render_scale[1 + i];     (or its absolute value)
//     if (scale == 1.0) return value;
// Here every scale is 1, always: vk_support_values (dm/android/gfx_vk_shader.c) writes them once into a buffer nothing changes; the 3D resolution does not use them. So the comparison
// becomes 1.0 == 1.0 and the driver drops the buffer load and the scaled paths. Nothing else of the module changes: one operand word a helper, no new ids.
using System;
using System.Collections.Generic;
using static Spv;

static class SpvUnscaled
{
    const uint OpFOrdEqual = 180, GlslFAbs = 4, One = 0x3f800000, RenderScaleMember = 5;
    struct Var { public uint Stores, Value, OtherUses; }

    static bool Is(uint[] w, int at, int len, string s)   // the literal string of the instruction's words from the third on
    {
        for (int k = 0; k <= s.Length; ++k)
        {
            if (k / 4 >= len - 2) return false;
            uint c = (w[at + 2 + k / 4] >> (8 * (k % 4))) & 0xff; if (c != (k < s.Length ? s[k] : 0u)) return false;
        }
        return true;
    }

    // The module rewritten; null: nothing to do
    public static uint[] Run(uint[] w)
    {
        var insts = Decode(w); if (insts == null) return null;
        uint table = 0, glsl = 0;
        var constant = new Dictionary<uint, uint>(); var loadedFrom = new Dictionary<uint, uint>(); var scalePtr = new HashSet<uint>(); var scale = new HashSet<uint>();
        var vars = new Dictionary<uint, Var>(); var compares = new List<int>(); var found = new List<int>();
        void FinishFunction()
        {
            foreach (int at in compares)
            {
                uint v = w[at + 3];
                if (loadedFrom.TryGetValue(v, out uint p) && vars.TryGetValue(p, out Var x) && x.Stores == 1 && x.OtherUses == 0) v = x.Value;
                if (scale.Contains(v)) found.Add(at);
            }
            loadedFrom.Clear(); scalePtr.Clear(); scale.Clear(); vars.Clear(); compares.Clear();
        }
        foreach (var i in insts)
        {
            int at = i.At, len = i.Len; uint op = i.Op;
            if (op == OpName && len >= 3 && Is(w, at, len, "support_buffer")) table = w[at + 1];
            else if (op == OpExtInstImport && len >= 3 && Is(w, at, len, "GLSL.std.450")) glsl = w[at + 1];
            else if (op == OpConstant && len == 4) constant[w[at + 2]] = w[at + 3];
            else if (op == OpFunction) FinishFunction();
            else if (op == OpVariable && len == 4 && w[at + 3] == StorageFunction) vars.TryAdd(w[at + 2], default);
            else if (op == OpAccessChain && len == 6 && table != 0 && w[at + 3] == table && constant.TryGetValue(w[at + 4], out uint member) && member == RenderScaleMember) scalePtr.Add(w[at + 2]);
            else if (op == OpLoad && len >= 4) { if (scalePtr.Contains(w[at + 3])) scale.Add(w[at + 2]); loadedFrom[w[at + 2]] = w[at + 3]; }
            else if (op == OpExtInst && len == 6 && glsl != 0 && w[at + 3] == glsl && w[at + 4] == GlslFAbs && scale.Contains(w[at + 5])) scale.Add(w[at + 2]);
            else if (op == OpStore && len >= 3 && vars.TryGetValue(w[at + 1], out Var s)) { ++s.Stores; s.Value = w[at + 2]; vars[w[at + 1]] = s; }
            else if (op == OpFOrdEqual && len == 5 && constant.TryGetValue(w[at + 4], out uint c) && c == One) compares.Add(at);
            else if (op == OpExtInst || op > OpFunction)
                for (int k = 1; k < len; ++k) if (vars.TryGetValue(w[at + k], out Var v)) { ++v.OtherUses; vars[w[at + k]] = v; }   // passed on, or a literal: not followed
        }
        FinishFunction();
        if (found.Count == 0) return null;
        var o = (uint[])w.Clone(); foreach (int at in found) o[at + 3] = o[at + 4];
        return o;
    }
}
